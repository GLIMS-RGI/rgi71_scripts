"""Shapefiles in UTF-8 instead of ISO-8859-1 (no issue yet: part of the
garbled-names issue to open). Needed before repairing the names, some of
which are Cyrillic. The longest text value is 50 bytes in UTF-8, so the
80-byte .dbf fields are wide enough (checked 2026-12-07).
"""
ISSUE = 'new'
TITLE = 'Shapefiles encoded in UTF-8'
SECTION = 'format'
CHANGELOG = """
The RGI 7.0 shapefiles were encoded in ISO-8859-1 (Latin-1), which can't hold all the
characters of the repaired glacier names (some are Cyrillic). The RGI 7.1 shapefiles are encoded
in UTF-8, as stated in their `.cpg` file, which GIS software reads. The CSV files were and stay
UTF-8.
"""


def apply(build):
    old = build.read_format()['shp_encoding']
    build.set_format('shp_encoding', 'UTF-8')
    for product, reg in build.items():
        build.log_bulk(product, reg, 'cpg', f'shapefile encoding {old} -> UTF-8', 1)
