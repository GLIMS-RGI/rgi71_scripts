"""T#43: the 7.0 shapefile geometries are 3D (Polygon Z, LineString Z).

Drop the z coordinate in G, C and I (L is already 2D). z is 0 in every
vertex of 7.0 (checked 2026-12-07); the patch fails if not, since dropping
it would then lose data. The 2D coordinates do not change; the check
verifies it.
"""
import numpy as np
import shapely

ISSUE = 'T#43'
TITLE = 'Geometries in 2D, without z coordinate'
SECTION = 'geometry'
CHANGELOG = """
The RGI 7.0 shapefiles of the G, C and I products were 3D (`Polygon Z`, `LineString Z`), with
z = 0 at every vertex. The RGI 7.1 shapefiles are 2D. The horizontal coordinates do not change.
"""


def apply(build):
    for product, reg in build.items():
        gdf = build.read(product, reg)
        geoms = gdf.geometry.to_numpy()
        has_z = shapely.has_z(geoms)
        if not has_z.any():
            continue
        z = shapely.get_coordinates(geoms, include_z=True)[:, 2]
        if np.any(np.nan_to_num(z) != 0):
            raise ValueError(f'{product}-{reg}: {int(np.sum(np.nan_to_num(z) != 0))} vertices have z != 0')
        gdf['geometry'] = shapely.force_2d(geoms)
        build.write(product, reg, gdf)
        build.log_bulk(product, reg, 'geometry', 'z dropped, 2D coordinates unchanged', int(has_z.sum()))
