"""Count health facilities per LGA for every state file in a folder.

Each CSV in INPUT_FOLDER is one state's GRID3 health-facility list (built by
scripts/split_grid3_by_state.py). For each file the script places the points,
checks they really fall inside that state, counts facilities per LGA and per
10,000 people, and saves the LGA polygons with those counts as a GeoPackage.
One broken file is logged and recorded as failed; the batch carries on.

Run from the root of the repository:

    uv run scripts/split_grid3_by_state.py      (once, to build the input folder)
    uv run month-03/week-13/my_batch.py
"""

import logging
import time
from pathlib import Path

import geopandas as gpd
import pandas as pd

INPUT_FOLDER = Path("data/raw/state_facilities")
LGA_FILE = Path("data/processed/nga_snt_analysis_ready.gpkg")
LGA_LAYER = "adm2_lga"
OUTPUT_FOLDER = Path("data/processed/state_facility_counts")
SUMMARY_FILE = Path("month-03/week-13/my_batch_summary.csv")
LOG_FILE = Path("month-03/week-13/my_batch_run.log")
WORKING_CRS = "ESRI:102022"  # Africa Albers Equal Area: the national CRS since Week 3
BORDER_KM = 10  # a point this close to its state is a boundary mismatch, not an error
MAX_FAR_SHARE = 0.05  # more than 5% of points far outside their state = bad file
OVERWRITE = False

# Different teams spell the same thing differently. Standardise in code,
# never by editing the raw file (the Week 13 Egbeda lesson).
COLUMN_ALIASES = {"lat": "latitude", "lon": "longitude", "state": "state_standard"}
STATE_ALIASES = {"FCT, Abuja": "Federal Capital Territory"}
REQUIRED_COLUMNS = {"facility_name", "state_standard", "latitude", "longitude"}

LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler(LOG_FILE), logging.StreamHandler()],
)
logging.getLogger("pyogrio").setLevel(logging.WARNING)


def load_lgas(path=LGA_FILE, layer=LGA_LAYER):
    """Load the 774 LGAs with their population and intervention mix."""
    columns = ["adm2_pcode", "adm2_name", "adm1_name", "net_type",
               "chemoprevention", "pop_total_2020"]
    return gpd.read_file(path, layer=layer, columns=columns).to_crs(WORKING_CRS)


def read_state_file(csv_path):
    """Read one state CSV, standardise its headings and name its state."""
    table = pd.read_csv(csv_path)
    table = table.rename(columns=COLUMN_ALIASES)
    missing = REQUIRED_COLUMNS - set(table.columns)
    if missing:
        raise ValueError(f"missing columns: {sorted(missing)}")
    if table.empty:
        raise ValueError("the file has headings but no facilities")
    states = table["state_standard"].dropna().unique()
    if len(states) != 1:
        raise ValueError(f"expected one state, found {len(states)}: {sorted(states)}")
    state = STATE_ALIASES.get(states[0], states[0])
    return table, state


def count_per_lga(table, state, lgas):
    """Place the facilities and count them in each of the state's LGAs.

    A point outside the state but within BORDER_KM of it is a boundary mismatch
    (GRID3 points against the COD boundaries) and is reported, not fatal. Points
    further out are errors; past MAX_FAR_SHARE the whole file is refused.
    """
    state_lgas = lgas[lgas["adm1_name"] == state]
    if state_lgas.empty:
        raise ValueError(f"state '{state}' is not in the LGA layer")
    located = table.dropna(subset=["latitude", "longitude"])
    points = gpd.GeoDataFrame(
        located,
        geometry=gpd.points_from_xy(located["longitude"], located["latitude"]),
        crs="EPSG:4326",
    ).to_crs(WORKING_CRS)
    joined = points.sjoin(state_lgas[["adm2_pcode", "geometry"]], predicate="within")
    outside = points.loc[~points.index.isin(joined.index)]
    state_shape = state_lgas.union_all()
    far = int((outside.distance(state_shape) > BORDER_KM * 1000).sum())
    near = len(outside) - far
    if far / len(points) > MAX_FAR_SHARE:
        raise ValueError(
            f"{far} of {len(points)} points ({far / len(points):.1%}) lie more than "
            f"{BORDER_KM} km outside {state}; {diagnose(located, state_shape)}"
        )
    counts = joined.groupby("adm2_pcode").size().rename("facilities")
    result = state_lgas.merge(counts, on="adm2_pcode", how="left")
    result["facilities"] = result["facilities"].fillna(0).astype(int)
    result["facilities_per_10k"] = (
        result["facilities"] / result["pop_total_2020"] * 10_000
    ).round(2)
    no_coords = len(table) - len(located)
    return result, no_coords, near, far


def diagnose(located, state_shape):
    """Say whether swapping latitude and longitude would put the points inside."""
    swapped = gpd.GeoSeries(
        gpd.points_from_xy(located["latitude"], located["longitude"]), crs="EPSG:4326"
    ).to_crs(WORKING_CRS)
    share = swapped.within(state_shape).mean()
    if share > 0.5:
        return f"latitude and longitude look swapped (swapping puts {share:.0%} inside)"
    return "the coordinates are wrong, and swapping them does not fix it"


def process_one(csv_path, lgas):
    """Run one state file end to end and return a summary row."""
    out_path = OUTPUT_FOLDER / f"{csv_path.stem}.gpkg"
    if out_path.exists() and not OVERWRITE:
        logging.info("Skipping %s, output already exists", csv_path.name)
        return {"file": csv_path.name, "status": "skipped"}
    table, state = read_state_file(csv_path)
    result, no_coords, near, far = count_per_lga(table, state, lgas)
    result.to_file(out_path, layer="lga_facilities")
    counted = int(result["facilities"].sum())
    zero = int((result["facilities"] == 0).sum())
    if near or far:
        logging.warning("%s: %d points within %d km of %s's border and %d further "
                        "out, not counted", csv_path.name, near, BORDER_KM, state, far)
    if zero:
        logging.warning("%s: %d LGAs have no facility", csv_path.name, zero)
    logging.info("Counted %s: %d facilities in %d LGAs of %s",
                 csv_path.name, counted, len(result), state)
    return {
        "file": csv_path.name,
        "status": "done",
        "state": state,
        "rows": len(table),
        "no_coords": no_coords,
        "near_border": near,
        "far_outside": far,
        "counted": counted,
        "lgas": len(result),
        "lgas_without_facility": zero,
        "per_10k_state": round(counted / result["pop_total_2020"].sum() * 10_000, 2),
    }


def main():
    start = time.perf_counter()
    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
    lgas = load_lgas()
    results = []
    for csv_path in sorted(INPUT_FOLDER.glob("*.csv")):
        try:
            results.append(process_one(csv_path, lgas))
        except Exception as error:
            logging.error("Failed on %s: %s", csv_path.name, error)
            results.append({"file": csv_path.name, "status": "failed",
                             "reason": str(error)})
    summary = pd.DataFrame(results)
    count_columns = ["rows", "no_coords", "near_border", "far_outside", "counted",
                     "lgas", "lgas_without_facility"]
    for column in count_columns:
        if column in summary:
            summary[column] = summary[column].astype("Int64")
    summary.to_csv(SUMMARY_FILE, index=False)
    elapsed = time.perf_counter() - start
    logging.info("Finished %d files in %.1f seconds: %s", len(results), elapsed,
                 summary["status"].value_counts().to_dict())
    print(summary.drop(columns="reason", errors="ignore").to_string(index=False))


if __name__ == "__main__":
    main()
