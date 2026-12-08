# RGI 7.1: changes from RGI 7.0

**This is a draft build of RGI 7.1, not a release. Do not use or cite it.**

RGI 7.1 has the same glacier outlines as RGI 7.0 (doi:10.5067/f6jmovy5navz). It corrects attributes, side tables and the file format. This file lists all the changes. Issue numbers such as #59 refer to the RGI issue tracker, https://github.com/GLIMS-RGI/rgi_issue_tracker.

RGI 7.1 was built from the published RGI 7.0 files by the scripts of https://github.com/GLIMS-RGI/rgi71_scripts. Each change below is made by one script (a "patch"). The build then compares RGI 7.1 with RGI 7.0, file by file and value by value, and checks that every difference is one of the changes listed here. "Affects" gives the products and regions concerned and the number of values changed. Values changed one by one are listed in `global_files/RGI2000-v7.1-changes.csv`, one row per value: the product, region and file, the identifier of the row (`key_column`, `key`), the column, the old and the new value, the issue and the patch. Systematic changes (all identifiers, all geometries, file format) are described here and not listed there.

{{changes}}
