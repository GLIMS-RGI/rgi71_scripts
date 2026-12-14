"""Region-wide hypsometry files (T#56), for the G and C products (Fabien, 2026-12-14).

A user asked for the area per elevation band of whole regions. The writer sums
the hypsometry files of the regions (rgi71/hypsometry.py) into
global_files/attributes/RGI2000-v7.1-<P>-hypsometry_o1-regions.csv and
..._o2-regions.csv, in the format of the files attached to T#56: one row per
50 m elevation band, one column per region, area in km². Unlike the T#56 code,
the bands span the whole product and a band without ice is 0. The check
recomputes the files from the regional zips and compares each region's total
with the area of its glaciers.

This patch only turns the files on (work/format.json). It runs after
t054_c_topography, which gives C its hypsometry, and logs one bulk entry per
product-region whose hypsometry is summed.
"""
from ..hypsometry import PRODUCTS

ISSUE = 'T#56'
TITLE = 'Region-wide hypsometry'
SECTION = 'new'
CHANGELOG = """
New files give the hypsometry of whole regions: the glacier area in each 50 m elevation band,
in km², summed over each first-order region
(`global_files/attributes/RGI2000-v7.1-G-hypsometry_o1-regions.csv`) and each second-order
region (`..._o2-regions.csv`), for the glacier (G) and the glacier complex (C) products. They
are the sums of the hypsometry files of the regional zips.
"""


def apply(build):
    items = [(p, r) for p, r in build.items() if p in PRODUCTS]
    for product, reg in items:
        if not build.side(product, reg, 'hypsometry.csv').exists():
            raise ValueError(f'{product}-{reg}: no hypsometry.csv (for C, t054_c_topography must run first)')
    if not items:
        return
    for product, reg in items:
        n = len(build.read_side_csv(product, reg, 'hypsometry.csv', usecols=['rgi_id']))
        build.log_bulk(product, reg, 'region_hypsometry',
                       'hypsometry summed into the region-wide hypsometry files', n)
    build.set_format('region_hypsometry', True)
