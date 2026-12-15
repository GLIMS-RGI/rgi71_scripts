"""Paths, version strings, products, regions and file names."""
import os
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = REPO_DIR.parent

# RGI 7.0 as published. Identical to rgi7_data/rgi7_final (MD5, 2026-12-07).
INPUT_DIR = Path(os.environ.get('RGI70_DIR', PROJECT_DIR / 'rgi7_data' / 'rgi70_official'))
INPUT_MD5 = REPO_DIR / 'inputs' / 'rgi70_official.md5'

# Corrected RGI6 links (T#41), published 2023-11-14 at this URL. Set RGI6_LINKS_DIR to a
# folder holding a copy of these files to run elsewhere. MD5 of the files in inputs/.
RGI6_LINKS_URL = 'https://cluster.klima.uni-bremen.de/~fmaussion/rgi7/rgi7_data/rgi7_rgi6_links/'
RGI6_LINKS_DIR = Path(os.environ.get('RGI6_LINKS_DIR', PROJECT_DIR / 'rgi7_data' / 'rgi7_rgi6_links'))
RGI6_LINKS_MD5 = REPO_DIR / 'inputs' / 'rgi7_rgi6_links.md5'

# Data received for 7.1 (phase 4), gathered by Fabien in one folder at this URL. Set
# ADDITIONAL_DIR to a folder holding a copy of these files to run elsewhere. MD5 in inputs/.
# - lake_terminating/: clone of GLIMS-RGI/lake_terminating (global lake-terminating glacier
#   classification, submitted to ESSD), commit 8f0b3b6 (2026-02-11). Its dataset/csv/ files
#   give lake_cat for every 7.0 glacier (T#52 region 19, T#53).
# - Antarctica_term_type_attributes.csv: the region 19 table sent by Will Kochtitzky (2024),
#   not used: the lake_terminating dataset holds a later, revised version of it (Fabien, 2026-12-15).
ADDITIONAL_URL = 'https://cluster.klima.uni-bremen.de/~fmaussion/rgi7/rgi7_data/rgi71_additional_data/'
ADDITIONAL_DIR = Path(os.environ.get('ADDITIONAL_DIR', PROJECT_DIR / 'rgi7_data' / 'rgi71_additional_data'))
ADDITIONAL_MD5 = REPO_DIR / 'inputs' / 'rgi71_additional_data.md5'
LAKES_DIR = ADDITIONAL_DIR / 'lake_terminating' / 'dataset' / 'csv'

# Data of the 7.0 build (rgi7_data/, frozen, web-served at this URL). Set RGI70_DATA_DIR to a
# folder holding a copy of the files to run elsewhere. MD5 of the files used in inputs/.
# - l0_support_data/Shape_Inventario_de_Glaciares.zip: Chilean national glacier inventory
#   (DGA, the source of GLIMS submission 730), with the class CLAS_WGI (T#64)
# - l2_sel_reg/RGI17/RGI17.*: the GLIMS outlines of region 17 used for 7.0, with the
#   Argentinian inventory (submissions 700 and 708) and its primeclass (T#64)
RGI70_DATA_URL = 'https://cluster.klima.uni-bremen.de/~fmaussion/rgi7/rgi7_data/'
RGI70_DATA_DIR = Path(os.environ.get('RGI70_DATA_DIR', PROJECT_DIR / 'rgi7_data'))
RGI70_DATA_R17_MD5 = REPO_DIR / 'inputs' / 'rgi7_data_r17_inventories.md5'

# Aspect of the complexes of more than one glacier (T#54): OGGM's RGITOPO run of December
# 2026 (OGGM master 373aa6c2, 2026-12-10; full log in the README.md at the top of the run),
# one DEM per complex, files written by OGGM. On the Bremen cluster this URL is the folder below
# /home/www/oggm; set RGITOPO_C_DIR to a copy of the files to run elsewhere. MD5 in inputs/.
OGGM_URL = 'https://cluster.klima.uni-bremen.de/~oggm/'
OGGM_WWW = Path('/home/www/oggm')
RGITOPO_C_URL = OGGM_URL + 'gdirs/oggm_v1.7/2026.11/rgitopo/selected_dem/RGI70C/b_010/L1/summary/'
RGITOPO_C_DIR = Path(os.environ.get('RGITOPO_C_DIR', OGGM_WWW / RGITOPO_C_URL.removeprefix(OGGM_URL)))
RGITOPO_C_MD5 = REPO_DIR / 'inputs' / 'rgitopo_2026.11_RGI70C.md5'

CORRECTIONS_DIR = REPO_DIR / 'corrections'
TEMPLATES_DIR = REPO_DIR / 'templates'

VERSION_IN = '7.0'
VERSION_OUT = '7.1'
PREFIX_IN = f'RGI2000-v{VERSION_IN}'
PREFIX_OUT = f'RGI2000-v{VERSION_OUT}'

PRODUCTS = ('G', 'C', 'I', 'L')

REGIONS = {
    '01': 'alaska',
    '02': 'western_canada_usa',
    '03': 'arctic_canada_north',
    '04': 'arctic_canada_south',
    '05': 'greenland_periphery',
    '06': 'iceland',
    '07': 'svalbard_jan_mayen',
    '08': 'scandinavia',
    '09': 'russian_arctic',
    '10': 'north_asia',
    '11': 'central_europe',
    '12': 'caucasus_middle_east',
    '13': 'central_asia',
    '14': 'south_asia_west',
    '15': 'south_asia_east',
    '16': 'low_latitudes',
    '17': 'southern_andes',
    '18': 'new_zealand',
    '19': 'subantarctic_antarctic_islands',
}

# Files of a regional zip besides the shapefile and the attributes CSV.
# In the working copy they keep this name; in the release they get the
# prefix "<stem>-".
SIDE_FILES = {
    'G': ('hypsometry.csv', 'submission_info.csv', 'rgi6_links.csv',
          'attributes_metadata.json', 'submission_info_metadata.json'),
    'C': ('CtoG_links.json', 'attributes_metadata.json'),
    'I': ('attributes_metadata.json',),
    'L': ('attributes_metadata.json',),
}
# Side files that RGI 7.0 does not have and that a patch creates. The writer ships them if
# the working copy has them; the check needs a bulk entry "new file: ..." for each.
NEW_SIDE_FILES = {
    'G': (),
    'C': ('hypsometry.csv',),  # T#54
    'I': (),
    'L': (),
}
SHP_EXTS = ('shp', 'shx', 'dbf', 'prj', 'cpg')

# Members of the 7.0 zips that are not copied: README.md is rewritten,
# .ipynb_checkpoints are junk (T#42).
SKIP_MEMBERS = ('README.md',)
SKIP_PREFIXES = ('.ipynb_checkpoints/',)

# Format of 7.0. The copy step writes this into work/format.json; patches
# change it there (e.g. t066_shp_utf8, t049_readme_names), the writer reads it.
FORMAT_70 = {
    'shp_encoding': 'ISO-8859-1',
    'readme_prefixed': False,  # README.md in every zip (T#49)
    'global_rgi6_links': False,  # global RGI6 links file in global_files/attributes (T#41)
    'region_hypsometry': False,  # region-wide hypsometry files in global_files/attributes (T#56)
}

# README of the zips and of the product folders, and README at the top of the release
README_TEMPLATE = TEMPLATES_DIR / 'README.md'
README_RELEASE_TEMPLATE = TEMPLATES_DIR / 'README_release.md'  # {{summary}}: list of changes

# Human-readable change log at the top of the release (rgi71/changelog.py)
CHANGES_NAME = f'{PREFIX_OUT}-changes.md'
CHANGES_TEMPLATE = TEMPLATES_DIR / 'changes.md'  # {{changes}}: the entries
# Every value changed one by one (report/changes.csv), in release/global_files/ (D5)
CHANGES_CSV_NAME = f'{PREFIX_OUT}-changes.csv'

# Regions zip: copied as it is, only the file names change (D6)
REGIONS_MEMBERS = tuple(f'{o}regions.{e}' for o in ('o1', 'o2') for e in SHP_EXTS) + (
    'o1regions-summary.csv', 'o2regions-summary.csv', 'README.md')


def stem(prefix, product, reg):
    """E.g. RGI2000-v7.0-G-11_central_europe."""
    return f'{prefix}-{product}-{reg}_{REGIONS[reg]}'


def input_zip(product, reg, input_dir=None):
    input_dir = Path(input_dir or INPUT_DIR)
    return input_dir / f'{PREFIX_IN}-{product}-global' / f'{stem(PREFIX_IN, product, reg)}.zip'


def regions_zip(input_dir=None):
    return Path(input_dir or INPUT_DIR) / f'{PREFIX_IN}-regions.zip'


def readme_name(stem, prefixed):
    """README name inside a zip: '<stem>-README.md' (T#49) or 'README.md' (7.0)."""
    return f'{stem}-README.md' if prefixed else 'README.md'


def skip_member(name):
    return name in SKIP_MEMBERS or name.startswith(SKIP_PREFIXES)
