# Week 13: batch processing and automation

## What this folder contains

Guided scripts, run on the Month 3 teaching data (six Ibadan LGA facility
files). Every output matches the learning pack:

- `paths_demo.py`: pathlib. Lists the six CSVs with their stem and suffix and creates `data/processed/lga_points`
- `batch_convert.py`: converts every CSV in `data/raw/lga_facilities/` to a GeoPackage of points in EPSG:32631, with the Egbeda fix from Step 4
- `batch_summary.csv`: the summary of the latest run. Egbeda `done`, 15 points; the other five `skipped`
- `batch_run.log`: all three runs. Run 1: five converted (29, 28, 21, 17, 10 points), Egbeda failed with `missing columns: ['latitude', 'longitude']`. Run 2: five skipped, Egbeda failed again. Run 3, after the fix: Egbeda converted, 15 points

My independent challenge, on my own data:

- `my_batch.py`: for every state's health-facility file in a folder, places the facilities, checks they are really in that state, and counts them per LGA and per 10,000 people
- `my_batch_summary.csv`: one row per file, 26 rows (24 states and 2 deliberately broken files)
- `my_batch_run.log`: all three runs of the challenge, including the one where a real file failed (see below)

## How to run it

From the repository root:

```
uv run month-03/week-13/paths_demo.py
uv run month-03/week-13/batch_convert.py

uv run scripts/split_grid3_by_state.py
uv run month-03/week-13/my_batch.py
```

`my_batch.py` reads `data/raw/state_facilities/`, which is not in the
repository. `scripts/split_grid3_by_state.py` builds it from the GRID3
national file. That file is downloaded and checksum-checked by
`scripts/extract_grid3_kano.py` (Week 10). The outputs, one GeoPackage per
state in `data/processed/state_facility_counts/`, are not committed either.
They are 4 MB together and the script rebuilds them in about 2 seconds.

## The task I automated

Counting health facilities per LGA, state by state. I did this by hand for
Kano in Week 11. Doing it again for each state means the same steps every
time: read the list, place the points, check they are in the state, join
them to the LGAs, count, and divide by population. That is the kind of job
the pack says to script once you have done it three times.

**My data:** GRID3 NGA Health Facilities v3.0 (HDX, 27 August 2026), split
into one CSV per state, the way the lists would arrive if each state team
sent its own. The LGA polygons, populations and intervention mixes come from
my analysis-ready GeoPackage (Week 3). Points are counted in Africa Albers
(ESRI:102022), the national CRS I chose in Week 3, because this run covers
many states and no single UTM zone fits them.

**The structure follows the guided script.** Settings in capitals at the
top. Four functions, each with one job: `load_lgas`, `read_state_file`,
`count_per_lga`, `diagnose`. Then `process_one` and `main`, a sorted `glob`,
a `try` around each file, a skip when the output already exists, and
`if __name__ == "__main__":` at the bottom. It also standardises names in
code, the Egbeda lesson. GRID3 calls the capital "FCT, Abuja" and my LGA
layer calls it "Federal Capital Territory", so `STATE_ALIASES` maps one to
the other. The raw file stays as supplied.

**The script raises on purpose in four cases:**

1. a required column is missing
2. the file has headings but no rows
3. the file holds more than one state, or a state my LGA layer does not have
4. more than 5% of the points lie more than 10 km outside the state

## What I found

**GRID3 v3.0 covers only 24 of Nigeria's 37 states.** My batch found 24
state files, not 37. The 13 missing are Akwa Ibom, Anambra, Benue, Cross
River, Ebonyi, Edo, Ekiti, Imo, Lagos, Ondo, Plateau, Rivers and Taraba. So
this dataset cannot give a national facility map. Nothing on the download
page said so. I only found out because the script made one file per state
and I counted them.

**41,778 facilities, 35,099 counted.** 6,004 (14%) have no coordinates. 521
fall just over their state's border and 154 are far outside it. Neither
group is counted. My Week 11 count for Kano was 1,842, and this run gives
the same number, which is a check that the batch does the same job as the
hand-built version.

**Facilities per 10,000 people range from 1.34 to 5.17.** The lowest are the
FCT (1.34), Kano (1.35) and Borno (1.36). The highest are Nasarawa (5.17)
and Niger (4.59). The FCT figure needs a warning: 35% of the FCT's
facilities (362 of 1,047) have no coordinates, the highest share of any
state, so its low rate is mostly missing locations, not missing facilities.
With all 1,047 counted it would be about 2.2. Every LGA in all 24 states has
at least one located facility.

## What broke, and what the log said

**1. The two files I broke on purpose.** `split_grid3_by_state.py` writes
them into the input folder every time it runs, so the failures happen on
every run:

- `broken_empty.csv` has the right headings and no rows. The log said:
  `ERROR Failed on broken_empty.csv: the file has headings but no facilities`
- `broken_swapped_kano.csv` is Kano with latitude and longitude swapped.
  This is the same mistake I found on one record (Makkha Eye Hospital) in
  Week 10. The log said:
  `ERROR Failed on broken_swapped_kano.csv: 1858 of 1858 points (100.0%) lie more than 10 km outside Kano; latitude and longitude look swapped (swapping puts 99% inside)`

Both show as `failed` in `my_batch_summary.csv`, with the reason in the
`reason` column. The other 24 files ran.

**2. A real file failed, and the bug was in my rule, not the file.** On the
first run my rule was "fail if more than 5% of points are outside the
state". The FCT failed:

`ERROR Failed on fct_abuja.csv: 37 of 685 points (5%) fall outside Federal Capital Territory: check whether latitude and longitude are swapped`

That message was wrong in two ways. It said 5% when the share was 5.4%,
because I rounded to whole numbers. And it blamed swapped coordinates
without checking. I mapped the 37 points. 35 were less than 7 km over the
FCT border, in the neighbouring LGAs of Niger, Nasarawa and Kogi states
(mostly Gurara and Toto). These
are facilities on or near the line, where GRID3's points and the COD
boundaries disagree slightly. Only two were really misplaced: Ledi PHC,
43 km out, and Rafindaji PHC, 131 km away in Ajaokuta, Kogi.

So I changed the rule. A point within 10 km of its state now counts as a
boundary mismatch: it is logged as a warning and not counted. Only points
further out count towards the 5% limit. The error message now tests whether
swapping latitude and longitude would put the points inside the state, and
says so only if it would. On the second run the FCT converted, and the log
said:

`WARNING fct_abuja.csv: 35 points within 10 km of Federal Capital Territory's border and 2 further out, not counted`

**3. Then every other state said "skipped".** The 23 outputs from the first
run still existed, so the second run skipped them. That is the
"Everything says skipped after you fixed a bug" row in the pack. Their
outputs had been made with the old rule, so I deleted
`data/processed/state_facility_counts/` and ran the batch a third time. The
summary CSV is from that third run (24 done, 2 failed). The log keeps all
three runs, which is how you can see the rule change.

**Design decision:** a boundary tolerance of 10 km and a failure threshold
of 5% are judgements, and both sit in the settings block (`BORDER_KM`,
`MAX_FAR_SHARE`) so they can be changed in one place. 10 km covers all 35
FCT border points, the furthest at 6.9 km. Points between the two limits
are reported in `near_border` and `far_outside` in the summary, so nothing
is dropped silently.
