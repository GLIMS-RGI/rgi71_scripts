# rgi71_scripts

Workflow that builds the Randolph Glacier Inventory (RGI) version 7.1 from the published RGI 7.0 files.

RGI 7.1 has the same outlines as RGI 7.0. It fixes attributes, metadata and file format, following the issues of the [RGI issue tracker](https://github.com/GLIMS-RGI/rgi_issue_tracker) (milestone `7.1`) and of this repository.

**Status (December 2026): in development, not a release.** The issues addressed so far, and those planned, are listed in [ISSUES.md](ISSUES.md).

## How it works

One command builds 7.1 from scratch:

1. **Copy**: checks the MD5 of the 76 regional RGI 7.0 zips, then copies each product and region into a working folder without loss (GeoParquet for geometry and attributes, side files as they are).
2. **Patch**: applies the patches in `rgi71/patches/`, one module per issue, in a fixed order. Every changed value is logged. Hand-made fixes come from tables in `corrections/`, which give the old value too: a fix that does not find it fails.
3. **Write**: writes the shapefiles, CSV and JSON files, the regional and global zips, the release README and the change log `RGI2000-v7.1-changes.md` (each patch gives its entry; the products, regions and number of values come from the change log of the build).
4. **Check**: compares 7.1 with 7.0, file by file and value by value. Any difference that is not in the change log is an error.

## Usage

```
python -m rgi71 build --out <new folder> [--regions 04 06] [--products G C] [--processes 4]
python -m rgi71 check <build folder>
python -m pytest --basetemp=<a temporary folder>
```

The RGI 7.0 input folder is set in `rgi71/config.py` (or the environment variable `RGI70_DIR`). It must hold the files as published (layout `RGI2000-v7.0-G-global/RGI2000-v7.0-G-01_alaska.zip`); their MD5 are in `inputs/rgi70_official.md5`.

A build folder holds `work/` (working copy), `files/` and `release/` (the 7.1 files, unzipped and zipped) and `report/` (change log, check results, log).

Requirements: Python ≥ 3.11, geopandas ≥ 1.0, pyogrio, pyarrow, shapely ≥ 2, pandas ≥ 2.
