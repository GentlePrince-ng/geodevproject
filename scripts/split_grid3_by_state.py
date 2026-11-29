"""Split GRID3 NGA Health Facilities v3.0 into one CSV per state.

This builds the input folder for month-03/week-13/my_batch.py. It reads the
national GeoPackage (downloaded and checksum-verified by
scripts/extract_grid3_kano.py) and writes data/raw/state_facilities/<state>.csv,
one file per state that GRID3 covers, the way the data would arrive if each
state team sent its own list. The folder is git-ignored: run this to rebuild it.

It also writes two deliberately broken files, so the batch's error handling
can be shown working on every run, not just once:

- broken_empty.csv: the right headings and no rows.
- broken_swapped_kano.csv: Kano's rows with latitude and longitude swapped,
  the error already found once in this file (Makkha Eye Hospital, Week 10).

    uv run scripts/split_grid3_by_state.py
"""

from pathlib import Path

import geopandas as gpd

RAW = Path("data/raw/grid3_nga_health_facilities_v3_0.gpkg")
OUT_FOLDER = Path("data/raw/state_facilities")
KEEP = [
    "unique_id",
    "facility_name",
    "facility_type",
    "facility_level",
    "functional",
    "state_standard",
    "lga_standard",
    "latitude",
    "longitude",
]


def slug(name):
    """Turn a state name into a file name: 'FCT, Abuja' -> 'fct_abuja'."""
    return "_".join(name.lower().replace(",", " ").split())


def main():
    if not RAW.exists():
        raise SystemExit(f"{RAW} not found: run scripts/extract_grid3_kano.py first")
    OUT_FOLDER.mkdir(parents=True, exist_ok=True)
    facilities = gpd.read_file(RAW, columns=KEEP, read_geometry=False)
    for state, rows in facilities.groupby("state_standard"):
        rows.to_csv(OUT_FOLDER / f"{slug(state)}.csv", index=False)
        print(f"{state}: {len(rows)} facilities")

    kano = facilities[facilities["state_standard"] == "Kano"].copy()
    kano.head(0).to_csv(OUT_FOLDER / "broken_empty.csv", index=False)
    kano[["latitude", "longitude"]] = kano[["longitude", "latitude"]].to_numpy()
    kano.to_csv(OUT_FOLDER / "broken_swapped_kano.csv", index=False)
    print("Wrote 2 deliberately broken test files")


if __name__ == "__main__":
    main()
