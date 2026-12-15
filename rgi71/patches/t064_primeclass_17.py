"""T#64: primary class (primeclass) of the glaciers of region 17 (Southern Andes).

RGI 7.0 region 17 is GLIMS submission 764, a merge of the Chilean and Argentinian national
inventories by Frank Paul and Philipp Rastner. The merge lost the class of each glacier:
all G-17 glaciers have primeclass 0 in 7.0. Rock glaciers were removed in the merge, but
about 19,000 glacierets and snowfields remain (Frank, on T#64), which bias for example
regional elevation change. Action on T#64 (Fabien): add the primeclass of the two
national inventories.

Sources (cfg.RGI70_DATA_URL, MD5 in inputs/):
- Chile: the DGA inventory (source of GLIMS submission 730, whose primeclass is empty),
  column CLAS_WGI, which uses the codes of primeclass.
- Argentina: GLIMS submissions 700 and 708 (708 updates 75 outlines of 700), column
  primeclass, from the region 17 GLIMS extract of the 7.0 build.

A G-17 glacier gets a class (decision of Fabien, 2026-12-15) when
- same outline: an inventory outline overlaps it with intersection over union >= MIN_IOU
  (27,874 glaciers); or
- merged parts: inventory outlines lying at least MIN_SHARE inside the glacier cover at
  least MIN_SHARE of it and all have the same class (328 glaciers, mostly Argentinian
  glaciers mapped as separate clean and debris-covered parts).
Other glaciers keep 0, among them the pieces of inventory outlines split in the merge
(their class may not hold for the piece). Overlaps are computed in UTM 19S (EPSG:32719),
on 2D outlines made valid. Each changed value is logged.

The patch fails if a source file differs from the MD5 list, if a glacier of G-17 is not 0
in the build, or if two outlines with IoU >= MIN_IOU give different classes.
"""
import logging

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely

from .. import config as cfg
from ..inputs import check_inputs

ISSUE = 'T#64'
TITLE = 'Primary class in region 17 (Southern Andes)'
SECTION = 'values'
CHANGELOG = """
Region 17 (Southern Andes) was built from a merge of the Chilean and Argentinian national
glacier inventories, which lost the class of each glacier: all had `primeclass` 0 in RGI 7.0.
The class now comes from the national inventories (Chile: Dirección General de Aguas;
Argentina: Inventario Nacional de Glaciares, GLIMS submissions 700 and 708) for the glaciers
whose outline did not change in the merge, or that are the union of inventory outlines of the
same class. Most of them are glacierets and snowfields (7), small ice masses that users may want to
exclude, e.g. when computing regional elevation changes. The other glaciers keep 0.
"""

REGION = '17'
COLUMN = 'primeclass'
OLD = 0
MIN_IOU = 0.9
MIN_SHARE = 0.9
CRS = 32719
CHILE = 'l0_support_data/Shape_Inventario_de_Glaciares.zip'
CHILE_SHP = 'Shape_Inventario_de_Glaciares/Inventario_de_Glaciares.shp'
GLIMS = 'l2_sel_reg/RGI17/RGI17'
ARGENTINA = (700, 708)

log = logging.getLogger(__name__)


def _prepare(gdf):
    gdf = gdf.to_crs(CRS)
    return gdf.set_geometry(shapely.make_valid(shapely.force_2d(gdf.geometry.values)))


def read_sources():
    """Inventory outlines with their class (int, NaN if none): columns sid, src, cls, geometry."""
    d = cfg.RGI70_DATA_DIR
    files = [d / CHILE] + [d / f'{GLIMS}.{e}' for e in ('cpg', 'dbf', 'prj', 'shp', 'shx')]
    check_inputs(files, d, manifest=cfg.RGI70_DATA_R17_MD5)
    cl = pyogrio.read_dataframe(f'/vsizip/{d / CHILE}/{CHILE_SHP}', columns=['CLAS_WGI'])
    cl['src'], cl['cls'] = 'CL', pd.to_numeric(cl['CLAS_WGI'])
    ar = pyogrio.read_dataframe(d / f'{GLIMS}.shp', columns=['subm_id', 'primeclass'],
                                where=f'subm_id IN {ARGENTINA}')
    ar['src'], ar['cls'] = 'AR' + ar['subm_id'].astype(int).astype(str), ar['primeclass']
    src = pd.concat([_prepare(x[['src', 'cls', 'geometry']]) for x in (cl, ar)], ignore_index=True)
    src['sid'] = np.arange(len(src))
    return src


def match(g, src):
    """{rgi_id: class} for the glaciers of g (rgi_id, geometry) matched by the two rules."""
    g = _prepare(g[['rgi_id', 'geometry']]).reset_index(drop=True)
    j = gpd.sjoin(g, src[['sid', 'geometry']], predicate='intersects')[['rgi_id', 'sid']]
    ga = g.set_index('rgi_id').geometry
    sa = src.set_index('sid').geometry
    a, b = ga.loc[j['rgi_id']].values, sa.loc[j['sid']].values
    j['inter'] = shapely.area(shapely.intersection(a, b))
    j['garea'], j['sarea'] = shapely.area(a), shapely.area(b)
    j = j[j['inter'] > 0].merge(src[['sid', 'src', 'cls']], on='sid')
    j['iou'] = j['inter'] / (j['garea'] + j['sarea'] - j['inter'])

    same = j[j['iou'] >= MIN_IOU]
    n = same.groupby('rgi_id')['cls'].nunique(dropna=False)
    if (n > 1).any():
        raise ValueError(f'{(n > 1).sum()} glaciers match outlines of different classes, e.g. {n[n > 1].index[0]}')
    out = same.drop_duplicates('rgi_id').set_index('rgi_id')['cls']

    rest = j[~j['rgi_id'].isin(out.index) & (j['inter'] / j['sarea'] >= MIN_SHARE)]
    parts = rest.groupby('rgi_id').agg(share=('inter', 'sum'), garea=('garea', 'first'),
                                       ncls=('cls', lambda s: s.nunique(dropna=False)), cls=('cls', 'first'))
    parts = parts[(parts['share'] / parts['garea'] >= MIN_SHARE) & (parts['ncls'] == 1)]
    out = pd.concat([out, parts['cls']]).dropna()
    return {k: int(v) for k, v in out.items()}, len(same['rgi_id'].unique()), len(parts)


def apply(build):
    if ('G', REGION) not in build.items():
        return
    g = build.read('G', REGION)
    if (g[COLUMN] != OLD).any():
        raise ValueError(f'G-{REGION}: {COLUMN} is not {OLD} everywhere')
    classes, n_same, n_parts = match(g, read_sources())
    new = g['rgi_id'].map(classes).fillna(OLD).astype(g[COLUMN].dtype)
    changed = new != g[COLUMN]
    for rid, value in zip(g.loc[changed, 'rgi_id'], new[changed]):
        build.log_change('G', REGION, 'attributes.csv', 'rgi_id', rid, COLUMN, str(OLD), str(value))
    g[COLUMN] = new
    build.write('G', REGION, g)
    log.info('G-%s: %s of %d glaciers (%d same outline, %d merged parts): %s', REGION, COLUMN,
             int(changed.sum()), n_same, n_parts, new.value_counts().sort_index().to_dict())
