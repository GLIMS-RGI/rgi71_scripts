"""T#48: invalid geometries.

All G outlines of 7.0 are valid; 7 C outlines are not (checked 2026-12-07 with
shapely 2.1 / GEOS 3.14.1). Each is a MultiPolygon whose second part, smaller
than 2e-18 deg², lies inside the first ("nested shells").
shapely.make_valid(method='structure', keep_collapsed=False) drops it and
gives one valid Polygon; the area changes by less than 1e-15 deg², so
area_km2 stays as it is.

The patch fails if the invalid outlines of a region are not exactly the
expected ones (C), or if any G outline is invalid.
"""
import numpy as np
import shapely

ISSUE = 'T#48'
TITLE = 'Invalid glacier complex outlines repaired'
SECTION = 'geometry'
CHANGELOG = """
Some outlines of the glacier complex product (C) were invalid geometries: each was a
MultiPolygon whose second part, a sliver smaller than 2e-18 square degrees, lay inside the
first ("nested shells"). The sliver is removed: each of these outlines is now a single valid
Polygon, with the same area. All other outlines of the C product, and all outlines of the G
product, were already valid.
"""

INVALID = {
    '01': ['C-01-06260'],
    '13': ['C-13-29773', 'C-13-39954', 'C-13-53377'],
    '14': ['C-14-16384'],
    '15': ['C-15-05787'],
    '18': ['C-18-01642'],
}
MAX_AREA_CHANGE = 1e-15  # deg²


def _short(rgi_id):
    """'RGI2000-v7.1-C-01-06260' -> 'C-01-06260' (any version)."""
    return rgi_id.split('-', 2)[2]


def apply(build):
    for product, reg in build.items():
        if product not in ('G', 'C'):
            continue
        gdf = build.read(product, reg)
        geoms = gdf.geometry.to_numpy()
        bad = np.flatnonzero(~shapely.is_valid(geoms))
        ids = sorted(_short(i) for i in gdf['rgi_id'].iloc[bad])
        expected = INVALID.get(reg, []) if product == 'C' else []
        if ids != expected:
            raise ValueError(f'{product}-{reg}: invalid outlines {ids}, expected {expected}')
        if not len(bad):
            continue
        for i in bad:
            old = geoms[i]
            new = shapely.make_valid(old, method='structure', keep_collapsed=False)
            if new.geom_type != 'Polygon' or not new.is_valid:
                raise ValueError(f'{gdf["rgi_id"].iloc[i]}: make_valid gave a {new.geom_type}')
            if abs(new.area - old.area) > MAX_AREA_CHANGE:
                raise ValueError(f'{gdf["rgi_id"].iloc[i]}: area changes by {new.area - old.area} deg²')
            geoms[i] = new
            build.log_change(product, reg, 'geometry', 'rgi_id', gdf['rgi_id'].iloc[i], 'geometry',
                             f'invalid {old.geom_type} ({shapely.get_num_geometries(old)} parts)',
                             'valid Polygon')
        gdf['geometry'] = geoms
        build.write(product, reg, gdf)
