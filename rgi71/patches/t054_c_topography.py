"""Topography of the glacier complex (C) product (T#54).

RGI 7.0 gave topographic attributes and a hypsometry file for the glaciers (G)
only. The complexes get them from their glaciers (decision of 2026-12-15 on
GLIMS-RGI/rgi71_scripts#2), so that C and G agree and the G topography stays as
in 7.0 (D17):

- A complex of one glacier has the values and the hypsometry of its glacier.
- A complex of several glaciers (CtoG links): zmin_m the lowest minimum, zmax_m
  the highest maximum, zmean_m and slope_deg the means weighted by the glacier
  areas (G area_km2); the hypsometry is the area-weighted mean of the glaciers'
  hypsometries, rounded to whole per mille summing to 1000 as OGGM does (rounded
  down, then up for the largest fractions); zmed_m is the median of that
  hypsometry before rounding, linear within the 50 m band, clipped to
  [zmin_m, zmax_m].
- The aspect cannot be combined: OGGM's aspect is the direction of the mean
  surface gradient, and the files do not give its length. A mean of the glacier
  aspects weighted by area (or by area and slope) gives another sector than a
  direct computation for 14 % (7 %) of these complexes. Their aspect_deg and
  aspect_sec therefore come from OGGM's RGITOPO run of December 2026 on the
  complex outlines (cfg.RGITOPO_C_URL, files hypsometry_<region>.csv, MD5 in
  inputs/), made with the 7.0 settings.
- dem_source is DEM_SOURCE for every complex: the values come from the G
  product, whose dem_source names the DEM of each glacier.
- New columns after area_km2, in the order of G, with metadata entries saying
  how each was computed; new side file hypsometry.csv in the format of G:
  rgi_id, area_km2 (of the C attribute table), the bins of the G file of the
  region. Logged as one bulk entry per region for the columns and one for the
  file (D5).

The patch fails if G is not in the build, if the CtoG links and G or the C table
differ, if the RGITOPO files differ from the MD5 list or do not match the C
table, or if a value is missing.
"""
import json
import logging

import numpy as np
import pandas as pd

from .. import config as cfg
from ..inputs import check_inputs

ISSUE = 'T#54'
TITLE = 'Glacier complexes: topographic attributes and hypsometry'
SECTION = 'new'
CHANGELOG = """
The glacier complex (C) product now has the topographic attributes of the glacier (G)
product: minimum, maximum, median and mean elevation (`zmin_m`, `zmax_m`, `zmed_m`,
`zmean_m`), mean slope (`slope_deg`), aspect (`aspect_deg`, `aspect_sec`) and their source
(`dem_source`). Each regional C file also has a hypsometry file (`hypsometry.csv`): the area
of each complex per 50 m elevation band, in per mille, as for G. They are computed from the
glaciers of each complex, so that both products agree: a complex of one glacier has the
values of its glacier; for the others, the minimum and maximum of their glaciers, the means
and the hypsometry weighted by glacier area, and the median elevation from that
hypsometry. Only the aspect of complexes of several glaciers was computed separately, with
OGGM on the outline of the complex and the method and choice of DEM used for the G product
in RGI 7.0. The topography of the G product does not change.
"""

AFTER = 'area_km2'
COLUMNS = ['zmin_m', 'zmax_m', 'zmed_m', 'zmean_m', 'slope_deg', 'aspect_deg', 'aspect_sec', 'dem_source']
ASPECT = ['aspect_deg', 'aspect_sec']
DEM_SOURCE = 'RGI7G'
# Columns of OGGM's file
OGGM_COLUMNS = ['rgi_id', 'area_km2', 'area_grid_km2', 'valid_dem_perc', 'grid_dx', 'zmin_m', 'zmax_m', 'zmed_m',
                'zmean_m', 'terminus_lon', 'terminus_lat', 'slope_deg', 'aspect_deg', 'aspect_sec', 'dem_source']
BAND = 50


def _meta(long_name, description, datatype, units, rgi6_name=''):
    return {'long_name': long_name, 'description': description, 'datatype': datatype,
            'units': units, 'source': 'RGI', 'rgi6_name': rgi6_name}


_ONE = ' A complex of one glacier has the value of its glacier.'
METADATA = {
    'zmin_m': _meta('Minimum elevation', 'Minimum elevation (m above sea level) of the glacier complex: the '
                    'lowest minimum elevation of its glaciers (G product).', 'float', 'm', 'Zmin'),
    'zmax_m': _meta('Maximum elevation', 'Maximum elevation (m above sea level) of the glacier complex: the '
                    'highest maximum elevation of its glaciers (G product).', 'float', 'm', 'Zmax'),
    'zmed_m': _meta('Median elevation', 'Median elevation (m above sea level) of the glacier complex, from its '
                    'hypsometry (linear within the 50 m band).' + _ONE, 'float', 'm', 'Zmed'),
    'zmean_m': _meta('Mean elevation', 'Mean elevation (m above sea level) of the glacier complex: the mean '
                     'elevation of its glaciers (G product) weighted by their area.', 'float', 'm'),
    'slope_deg': _meta('Mean slope', 'Mean slope of the glacier complex surface: the mean slope of its glaciers '
                       '(G product) weighted by their area.', 'float', 'degrees', 'Slope'),
    'aspect_deg': _meta('Aspect', 'The aspect (orientation) of the glacier complex surface presented as an '
                        'azimuth relative to 0° at due north, computed with OGGM on the outline of the complex '
                        'with the method and the choice of DEM of the G product (RGITOPO, December 2026).'
                        + _ONE, 'float', 'degrees', 'Aspect'),
    'aspect_sec': _meta('Aspect sector', 'The aspect (orientation) of the glacier complex surface presented as '
                        'a category. For a categories description, see user guide.', 'int', ''),
    'dem_source': _meta('DEM data source', f'{DEM_SOURCE}: the topography attributes are computed from those of '
                        'the glaciers of the complex (G product), whose dem_source gives their DEM.', 'str', ''),
}

log = logging.getLogger(__name__)


def source(reg):
    return cfg.RGITOPO_C_DIR / f'hypsometry_{reg}.csv'


def read_aspect(path):
    """rgi_id, aspect_deg, aspect_sec (int) of an OGGM hypsometry file, ids as in the file."""
    head = pd.read_csv(path, nrows=0).columns[:len(OGGM_COLUMNS)]
    if list(head) != OGGM_COLUMNS:
        raise ValueError(f'{path.name}: unexpected columns {list(head)}')
    t = pd.read_csv(path, usecols=['rgi_id'] + ASPECT, dtype={'rgi_id': str}, float_precision='round_trip')
    if t.isna().any().any():
        raise ValueError(f'{path.name}: missing aspect values')
    v = t['aspect_sec'].to_numpy()
    if (v != np.round(v)).any():
        raise ValueError(f'{path.name}: aspect_sec is not a whole number')
    t['aspect_sec'] = v.astype('int64')
    return t


def round_permille(h):
    """Whole per mille summing to 1000 in each row of h (rows summing to 1000): rounded down,
    then up for the largest fractions, as OGGM (equal fractions: the lower band first)."""
    h = np.round(h, 9)
    lo = np.floor(h)
    k = np.rint(1000 - lo.sum(axis=1)).astype('int64')
    order = np.argsort(-(h - lo), axis=1, kind='stable')
    rank = np.empty_like(order)
    np.put_along_axis(rank, order, np.broadcast_to(np.arange(h.shape[1]), h.shape).copy(), axis=1)
    return (lo + (rank < k[:, None])).astype('int64')


def median_from_hypsometry(h, centres):
    """Median elevation of each row of h (per mille per band), linear within the band."""
    c = np.cumsum(h, axis=1)
    k = (c < 500).sum(axis=1)
    rows = np.arange(len(h))
    below = np.where(k > 0, c[rows, np.maximum(k - 1, 0)], 0)
    return centres[k] - BAND / 2 + BAND * (500 - below) / h[rows, k]


def from_glaciers(links, g, gh):
    """Topography of the complexes from their glaciers.

    links: {complex id: [glacier ids]}; g: G attribute table; gh: G hypsometry (rgi_id,
    area_km2, bins). Returns (attributes with COLUMNS indexed by complex id in the order of
    links, the aspect of the complexes of several glaciers left empty; hypsometry as int
    array with the bins of gh; ids of the complexes of several glaciers)."""
    m = pd.DataFrame([(c, x) for c, members in links.items() for x in members], columns=['c', 'rgi_id'])
    if m['rgi_id'].duplicated().any() or set(m['rgi_id']) != set(g['rgi_id']):
        raise ValueError('the CtoG links and the G product do not hold the same glaciers')
    if list(gh['rgi_id']) != list(g['rgi_id']):
        raise ValueError('the G hypsometry is not in the order of the G attribute table')
    gi = g.set_index('rgi_id')
    if gi[COLUMNS[:-1]].isna().any().any():
        raise ValueError('missing topography in G')
    mg = gi.loc[m['rgi_id'], ['area_km2', 'zmin_m', 'zmax_m', 'zmean_m', 'slope_deg']].reset_index(drop=True)
    mg['c'] = m['c']
    for col in ['zmean_m', 'slope_deg']:
        mg[col] = mg[col] * mg['area_km2']
    out = mg.groupby('c', sort=False).agg(n=('area_km2', 'size'), area=('area_km2', 'sum'), zmin_m=('zmin_m', 'min'),
                                          zmax_m=('zmax_m', 'max'), zmean_m=('zmean_m', 'sum'),
                                          slope_deg=('slope_deg', 'sum')).loc[list(links)]
    for col in ['zmean_m', 'slope_deg']:
        out[col] = out[col] / out['area']

    bins = gh.columns[2:]
    hg = gh[bins].to_numpy()
    row = pd.Series(np.arange(len(gh)), index=gh['rgi_id'])
    hw = hg[row[m['rgi_id']].to_numpy()].astype('float64') * mg['area_km2'].to_numpy()[:, None]
    hc = pd.DataFrame(hw).groupby(m['c'].to_numpy(), sort=False).sum().loc[list(links)].to_numpy()
    hc = hc / out['area'].to_numpy()[:, None]
    out['zmed_m'] = np.clip(median_from_hypsometry(hc, np.array([int(b) for b in bins])),
                            out['zmin_m'], out['zmax_m'])
    hyps = round_permille(hc)
    for col in ASPECT:
        out[col] = np.nan

    # complexes of one glacier: the values of the glacier
    single = (out['n'] == 1).to_numpy()
    first = [links[c][0] for c in out.index[single]]
    out.loc[single, COLUMNS[:-1]] = gi.loc[first, COLUMNS[:-1]].to_numpy()
    hyps[single] = hg[row[first].to_numpy()]
    out['dem_source'] = DEM_SOURCE
    return out[COLUMNS], hyps, list(out.index[~single])


def apply(build):
    regions = [r for p, r in build.items() if p == 'C']
    if not regions:
        return
    if 'G' not in build.products:
        raise ValueError('the topography of C (T#54) is computed from G: build G too')
    check_inputs([source(r) for r in cfg.REGIONS], cfg.RGITOPO_C_DIR, manifest=cfg.RGITOPO_C_MD5)
    for reg in regions:
        c = build.read('C', reg)
        links = json.loads(build.side('C', reg, 'CtoG_links.json').read_text())
        if list(c['rgi_id']) != list(links):
            raise ValueError(f'C-{reg}: the CtoG links are not in the order of the attribute table')
        if set(COLUMNS) & set(c.columns):
            raise ValueError(f'C-{reg}: topography columns exist already')
        gh = build.read_side_csv('G', reg, 'hypsometry.csv')
        attrs, hyps, multi = from_glaciers(links, build.read('G', reg), gh)

        asp = read_aspect(source(reg))
        asp['rgi_id'] = asp['rgi_id'].str.replace(f'{cfg.PREFIX_IN}-', f'{cfg.PREFIX_OUT}-', regex=False)  # D1
        if list(asp['rgi_id']) != list(c['rgi_id']):
            raise ValueError(f'C-{reg}: the complexes of {source(reg).name} differ from the attribute table')
        attrs.loc[multi, ASPECT] = asp.set_index('rgi_id').loc[multi, ASPECT].to_numpy()
        attrs['aspect_sec'] = attrs['aspect_sec'].astype('int64')
        if attrs.isna().any().any():
            raise ValueError(f'C-{reg}: missing topography values')

        pos = c.columns.get_loc(AFTER) + 1
        for i, col in enumerate(COLUMNS):
            c.insert(pos + i, col, attrs[col].to_numpy())
        meta = {}
        for k, v in build.metadata('C', reg).items():
            meta[k] = v
            if k == AFTER:
                meta.update(METADATA)
        build.side('C', reg, 'attributes_metadata.json').write_text(json.dumps(meta, indent=2))
        build.write('C', reg, c)

        h = pd.DataFrame(hyps, columns=[int(b) for b in gh.columns[2:]])
        h.insert(0, 'rgi_id', c['rgi_id'].to_numpy())
        h.insert(1, 'area_km2', c['area_km2'].to_numpy())  # as in G: the area of the attribute table
        build.write_side_csv('C', reg, 'hypsometry.csv', h)

        build.log_bulk('C', reg, 'attributes.csv',
                       f'new columns {", ".join(COLUMNS)}: from the glaciers of each complex ({len(multi)} '
                       f'complexes of several glaciers, their aspect from RGITOPO December 2026)', len(c))
        build.log_bulk('C', reg, 'hypsometry.csv', f'new file: hypsometry of each complex from its glaciers, '
                       f'bins {h.columns[2]} to {h.columns[-1]} m', len(h))
        log.info('C-%s: topography for %d complexes, %d of several glaciers', reg, len(c), len(multi))
