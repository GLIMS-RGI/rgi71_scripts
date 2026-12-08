# The Randolph Glacier Inventory (RGI) version 7.1: DRAFT

**This is a draft build of RGI 7.1, not a release. Do not use or cite it.**

Citation: to be added when RGI 7.1 is published.

Documentation: https://rgidata.org/user_guide/

## What is RGI 7.1?

RGI 7.1 is a corrected version of RGI 7.0 (RGI 7.0 Consortium, 2023, doi:10.5067/f6jmovy5navz). The glacier outlines are the same. RGI 7.1 corrects attributes, side tables and the file format, following the issues reported on the RGI issue tracker (https://github.com/GLIMS-RGI/rgi_issue_tracker).

Identifiers change from `RGI2000-v7.0-` to `RGI2000-v7.1-`, but their numbers do not: `RGI2000-v7.0-G-11-00001` and `RGI2000-v7.1-G-11-00001` are the same glacier.

## Changes from RGI 7.0

{{summary}}

Details, with the products, regions and number of values each change affects: [RGI2000-v7.1-changes.md](RGI2000-v7.1-changes.md). Every value changed one by one, with its old and new value: [global_files/RGI2000-v7.1-changes.csv](global_files/RGI2000-v7.1-changes.csv).

## Products

- glacier product: letter G
- glacier complex product: letter C
- glacier intersects product: letter I
- glacier centerlines product: letter L

## Folder tree

```
├── README.md
├── RGI2000-v7.1-changes.md                      (changes from RGI 7.0)
├── RGI2000-v7.1-regions.zip
├── global_files
│   ├── RGI2000-v7.1-{G,C,I,L}-global.zip       (the 19 regional zips of a product)
│   ├── RGI2000-v7.1-changes.csv                 (every value changed from RGI 7.0)
│   └── attributes
│       ├── RGI2000-v7.1-{G,C,I,L}-global-attributes.csv.zip
│       └── RGI2000-v7.1-G-global-rgi6_links.csv.zip  (links to RGI 6.0, all regions)
└── regional_files
    └── RGI2000-v7.1-{G,C,I,L}
        ├── README.md
        └── RGI2000-v7.1-<product>-<region>.zip  (19 regions)
```
