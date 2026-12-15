# RGI 7.1: issues and their status

What RGI 7.1 fixes, how, and what is left. Update this file with every patch (a test checks that each patch in `rgi71/patches/` is listed).

Issue links: T#n = [rgi_issue_tracker](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues), R#n = [rgi71_scripts](https://github.com/GLIMS-RGI/rgi71_scripts/issues). D*n* = a decision of the RGI 7.1 team, without an issue (numbered for reference).

Status: **to review** = implemented and checked, waiting for review; **planned** = not started, with the phase of the plan (2: small fixes, 3: topography, 4: new attribute data, 5: centerlines, 6: release and documentation); **on hold** = waiting for something else.

## Addressed in 7.1

| Issue | Problem in 7.0 | Fix in 7.1 | Patch | Status |
| --- | --- | --- | --- | --- |
| D1 | (no issue) | Ids and file names `RGI2000-v7.0-…` → `RGI2000-v7.1-…`, numbers unchanged | `d01_ids_v71` | to review |
| [T#59](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/59) | Robert Way missing from the analysts of submission 589 | Added to `analysts` in the G-04 `submission_info.csv` | `t059_analysts` | to review |
| [T#42](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/42) | `.ipynb_checkpoints` in the zips (G-01, G-11, C-01, C global) | Zips are built from a list of files | copy step, writer | to review |
| [T#43](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/43) | 3D geometries (G, C, I) | z coordinate dropped; 2D coordinates unchanged (checked) | `t043_2d` | to review |
| [T#66](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/66) | Shapefiles in ISO-8859-1, can't hold the repaired names | Shapefiles in UTF-8 | `t066_shp_utf8` | to review |
| [T#49](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/49) | Every zip has a `README.md`: unzipping several into one folder overwrites it | README named after its zip (D3) | `t049_readme_names` | to review |
| D6 | (no issue) | Regions zip renamed `RGI2000-v7.1-regions.zip`, content unchanged | writer | to review |
| [T#66](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/66) | 328 garbled glacier names: 183 UTF-8 read as Latin-1 (regions 03, 08, 10, 12), 145 DOS code page read as Latin-1 (region 11) | Encoding repaired, letters kept as submitted (Cyrillic too) | `t066_names_encoding` | to review |
| [T#66](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/66) (follow-up) | 42 names in which GLIMS replaced a character by `?` (regions 10, 11, 17, 19), 315 names ending with `,` or `, -`, one `<Null>` | Names restored from Ethan Welty's corrections ([glims_issue_tracker#15](https://github.com/GLIMS-RGI/glims_issue_tracker/issues/15)) and the Soviet glacier catalogue (`№21 (Kolosova)`), table `corrections/t066_names_cleanup.csv`; endings removed; `<Null>` → empty (D12) | `t066_names_cleanup` | to review |
| D16 | `aspect_sec` stored as float in G-04, G-12, G-19 | Stored as int, as elsewhere (values unchanged) | `new_aspect_sec_int` | to review |
| [T#41](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/41) | RGI6 link files wrong | Corrected links of November 2023, in their own format (no index column, adds `rgi7_reg`, `rgi6_reg`; D13), plus the global links file in `global_files/attributes/` (D14) | `t041_rgi6_links` | to review |
| [T#48](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/48) | Invalid geometries: 7 C outlines (01, 13 ×3, 14, 15, 18) with a tiny nested second part; all G outlines are valid | Drop the nested part (`make_valid`), one valid Polygon each, same area | `t048_valid_c` | to review |
| [T#54](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/54) | No topography for the C product | New columns `zmin_m … dem_source` after `area_km2` (as in G) and a new side file `hypsometry.csv` (format of G), computed from the glaciers of each complex (decision on [R#2](https://github.com/GLIMS-RGI/rgi71_scripts/issues/2), 2026-12-15): a complex of one glacier has the values of its glacier; otherwise min and max of the glaciers, area-weighted means and hypsometry, median from that hypsometry; `dem_source` = `RGI7G`. Only the aspect of complexes of several glaciers comes from OGGM's RGITOPO run of December 2026 on the complex outlines (`https://cluster.klima.uni-bremen.de/~oggm/gdirs/oggm_v1.7/2026.11/rgitopo/`, input pinned by MD5 in `inputs/`): the glaciers' aspects cannot be combined. Logged as new columns and a new file (one entry per region) | `t054_c_topography` | to review |
| [T#44](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/44) | No `src_date` for the C product | New column `src_date` after `o2region`: the date of the member glaciers (CtoG links) that cover the largest part of the complex (area-weighted mode, D9). 583 of 192,869 complexes have members of more than one date. The check accepts new columns logged as `new column <name>: ...` | `t044_c_src_date` | to review |
| [R#1](https://github.com/GLIMS-RGI/rgi71_scripts/issues/1) | C metadata | Metadata entries for the new C columns, worded as in G | `t044_c_src_date`, `t054_c_topography` | to review |
| [T#56](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/56) | No region-wide hypsometry | `global_files/attributes/RGI2000-v7.1-{G,C}-hypsometry_{o1,o2}-regions.csv`: area (km²) per 50 m band and region, format of the files attached to the issue, but with the bands of the whole product (the issue's code kept only region 01's bands, dropping 2,077 km² above 6175 m in region 13) and 0 for empty bands | `t056_region_hypsometry` | to review |
| [T#52](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/52), [T#26](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/26) | No terminus type in region 19 (all 9 in 7.0) | `term_type` of G-19 from the classification by Miles Sterner, Will Kochtitzky, Kailey Potter and Mike Cloutier (about 2000, from LIMA), as published in GLIMS-RGI/lake_terminating (their 2024 table merged and revised there in 2025; Fabien 2026-12-15: use the published dataset, not the table sent to the RGI nor GLIMS): lake_cat 0, 1 land; 2, 3 lake; 98 shelf (3); 99 marine (1). Input pinned by MD5 in `inputs/`. Logged as one bulk entry per new value | `t052_term_type_19` | to review |
| [T#53](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/53) | No lake-terminating glaciers | `term_type` from GLIMS-RGI/lake_terminating (commit 8f0b3b6) where it is 9 in 7.0, with the dataset's rule (lake_cat 0, 1 land; 2, 3 lake; 98 shelf; 99 marine); marine-terminating glaciers of 7.0 keep 1. New G column `lake_cat` (0-3) after `term_type`, all regions. Logged as one bulk entry per region and new value (new check rule `values of <column> <old> -> <new>: ...`) and one for the new column | `t053_lake_terminating` | to review |
| [T#64](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/64) | Rock glaciers and glacierets not flagged in region 17 (`primeclass` 0 for all, lost in the merge of the two national inventories, GLIMS submission 764) | `primeclass` of G-17 from the Chilean inventory (DGA, `CLAS_WGI`) and the Argentinian one (GLIMS submissions 700, 708), for the glaciers whose outline is unchanged (intersection over union >= 0.9) or that are the union of inventory outlines of one class (decision 2026-12-15). Others keep 0. Sources from the 7.0 build data, pinned by MD5 in `inputs/`. Logged value by value | `t064_primeclass_17` | to review |
| [R#2](https://github.com/GLIMS-RGI/rgi71_scripts/issues/2) | Centerlines from the 2023 topography | New centerlines, `lmax_m`, `termlon`, `termlat` (OGGM run) | - | planned (phase 5) |
| [R#3](https://github.com/GLIMS-RGI/rgi71_scripts/issues/3) | Shapefiles only | GeoParquet (and/or GeoPackage) as well | - | planned (phase 6) |
| [T#62](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/62) | No region-wide dates in the user guide | Area-weighted dates per region | - | planned (phase 6, guide) |
| [T#59](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/59) (follow-up) | Contributors list of the user guide | Regenerate from the 7.1 submission info | - | postponed (user guide) |

## Not addressed in 7.1

| Issue | Why |
| --- | --- |
| [R#1](https://github.com/GLIMS-RGI/rgi71_scripts/issues/1): new topography for G | Decided against (D17): a new run with the 7.0 settings reproduces the 7.0 topography for 98.9 % of the glaciers, the rest differs by rounding or by a few metres. G attributes and hypsometry stay as in 7.0 |
| T#58, T#63 (missing glaciers), T#46, T#47, T#51, T#55, T#22, T#23, T#24, T#28–T#40 (mapping), T#3 | Outline changes: they go through GLIMS, for a future version |
| [T#21](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/21) | Artifacts at divides in C: fixing them changes C outlines |
| [T#60](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/60) | The links table lists all overlaps ≥ 200 m² by design (documentation only) |
| Names that lost a letter without a `?` (e.g. `Hallsttter Gletscher`: can't be found by a rule), inventory codes used as names, "no name" markers (incl. `None`), Swiss names in index order; `2?2.5` in one `proc_desc` of region 01 | Names need a separate project (D12): 7.1 repairs only what software broke (encoding, characters replaced by `?`, stray endings, `<Null>`) |
| [T#57](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/57) | `anlys_id` not found in GLIMS (123: 120 in region 19, missing from the 2025 GLIMS dumps only; 3 in region 10, missing since 2023): GLIMS side, known issue (D15) |
| [T#27](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/27) | `anlys_id` not unique (353 glaciers share 148 values): GLIMS side |
| [T#7](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/7) | Names from RGI6: RGI7 names come from GLIMS; to check and fix in GLIMS |
| [T#25](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/25), [T#17](https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/17) | Region boundaries, subregion files: not planned |
| T#1, T#2, T#4, T#5, T#8, T#10–T#14, T#20, T#31, T#50 | RGI 6 only |
| T#9, T#15, T#18 | Fixed in 7.0 already (could be closed) |
