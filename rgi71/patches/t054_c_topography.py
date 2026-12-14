"""Topography of the glacier complex (C) product (T#54).

RGI 7.0 gave topographic attributes and a hypsometry file for the glaciers (G)
only. The complexes get them from OGGM's RGITOPO run of December 2026
(cfg.RGITOPO_C_URL; files hypsometry_<region>.csv written by OGGM, MD5 in
inputs/), made with the settings of the 7.0 G topography: grid spacing
rint(14 * sqrt(area_km2) + 10) m clipped to 10-100 m, border 10, the 7.0 DEM
rule (COPDEM30 if the grid spacing is at most 60 m, then COPDEM90, NASADEM...).
The G topography stays as in 7.0 (D17, Fabien 2026-12-14): the same run
reproduces it for 98.9 % of the glaciers.

- New columns after area_km2, in the order of G: zmin_m, zmax_m, zmed_m,
  zmean_m, slope_deg, aspect_deg, aspect_sec, dem_source, with metadata
  entries worded as in G. Values as OGGM wrote them.
- New side file hypsometry.csv, in the format of the G file: rgi_id,
  area_km2 (of the attribute table), then the 50 m elevation bins named by
  their centre, area per mille as integers (empty bins 0, OGGM writes NaN),
  bins spanning the elevations of the region's complexes.
- Logged as one bulk entry per region for the columns and one for the file,
  not value by value (D5).

The patch fails if the files differ from the MD5 list, if a complex is
missing or the order or areas differ from the C attribute table, if a value
is missing, or if a row of the hypsometry does not sum to 1000.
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
`zmean_m`), mean slope (`slope_deg`), aspect (`aspect_deg`, `aspect_sec`) and the DEM they
come from (`dem_source`). Each regional C file also has a hypsometry file
(`hypsometry.csv`): the area of each complex per 50 m elevation band, in per mille, as for G.
They were computed with OGGM in December 2026, with the method and the choice of DEM used for
the G product in RGI 7.0. The topography of the G product does not change.
"""

AFTER = 'area_km2'
COLUMNS = ['zmin_m', 'zmax_m', 'zmed_m', 'zmean_m', 'slope_deg', 'aspect_deg', 'aspect_sec', 'dem_source']
# Columns of OGGM's file that RGI does not ship
DROPPED = ['area_grid_km2', 'valid_dem_perc', 'grid_dx', 'terminus_lon', 'terminus_lat']


def _meta(long_name, description, datatype, units, rgi6_name=''):
    return {'long_name': long_name, 'description': description, 'datatype': datatype,
            'units': units, 'source': 'RGI', 'rgi6_name': rgi6_name}


METADATA = {
    'zmin_m': _meta('Minimum elevation', 'Minimum elevation (m above sea level) of the glacier complex.',
                    'float', 'm', 'Zmin'),
    'zmax_m': _meta('Maximum elevation', 'Maximum elevation (m above sea level) of the glacier complex.',
                    'float', 'm', 'Zmax'),
    'zmed_m': _meta('Median elevation', 'Median elevation (m above sea level) of the glacier complex.',
                    'float', 'm', 'Zmed'),
    'zmean_m': _meta('Mean elevation', 'Mean elevation (m above sea level) of the glacier complex.',
                     'float', 'm'),
    'slope_deg': _meta('Mean slope', 'Mean slope of the glacier complex surface.', 'float', 'degrees', 'Slope'),
    'aspect_deg': _meta('Aspect', 'The aspect (orientation) of the glacier complex surface presented as an '
                                  'azimuth relative to 0° at due north.', 'float', 'degrees', 'Aspect'),
    'aspect_sec': _meta('Aspect sector', 'The aspect (orientation) of the glacier complex surface presented as '
                                         'a category. For a categories description, see user guide.', 'int', ''),
    'dem_source': _meta('DEM data source', 'The name of the dataset that was used to compute the topography '
                                           'attributes.', 'str', ''),
}

log = logging.getLogger(__name__)


def source(reg):
    return cfg.RGITOPO_C_DIR / f'hypsometry_{reg}.csv'


def read_source(path):
    """(attributes, hypsometry) from an OGGM hypsometry file, ids as in the file.

    attributes: rgi_id, area_km2 and COLUMNS; hypsometry: rgi_id and the bins
    (int column names, int values)."""
    t = pd.read_csv(path, dtype={'rgi_id': str, 'dem_source': str}, keep_default_na=False,
                    na_values={c: [''] for c in COLUMNS if c != 'dem_source'}, float_precision='round_trip')
    head = ['rgi_id', 'area_km2'] + DROPPED + COLUMNS
    if sorted(t.columns[:len(head)]) != sorted(head):
        raise ValueError(f'{path.name}: unexpected columns {list(t.columns[:len(head)])}')
    bins = [int(c) for c in t.columns[len(head):]]
    if not bins or any(b % 50 != 25 for b in bins) or bins != list(range(bins[0], bins[-1] + 1, 50)):
        raise ValueError(f'{path.name}: the bins are not consecutive 50 m bands named by their centre')
    attrs = t[['rgi_id', 'area_km2'] + COLUMNS].copy()
    if attrs.isna().any().any() or (attrs['dem_source'] == '').any():
        raise ValueError(f'{path.name}: missing values in {attrs.columns[attrs.isna().any()].tolist()}')
    v = attrs['aspect_sec'].to_numpy()
    if (v != np.round(v)).any():
        raise ValueError(f'{path.name}: aspect_sec is not a whole number')
    attrs['aspect_sec'] = v.astype('int64')

    h = t.iloc[:, len(head):].apply(pd.to_numeric).fillna(0).to_numpy()
    if (h != np.round(h)).any() or (h.sum(axis=1) != 1000).any():
        raise ValueError(f'{path.name}: hypsometry values are not whole per mille summing to 1000')
    hyps = pd.DataFrame(h.astype('int64'), columns=bins)
    hyps.insert(0, 'rgi_id', t['rgi_id'])
    return attrs, hyps


def apply(build):
    regions = [r for p, r in build.items() if p == 'C']
    if not regions:
        return
    check_inputs([source(r) for r in cfg.REGIONS], cfg.RGITOPO_C_DIR, manifest=cfg.RGITOPO_C_MD5)
    for reg in regions:
        attrs, hyps = read_source(source(reg))
        ids = attrs['rgi_id'].str.replace(f'{cfg.PREFIX_IN}-', f'{cfg.PREFIX_OUT}-', regex=False)  # D1

        c = build.read('C', reg)
        if list(ids) != list(c['rgi_id']):
            raise ValueError(f'C-{reg}: the complexes of {source(reg).name} differ from the attribute table')
        if not np.allclose(attrs['area_km2'], c['area_km2'], rtol=0, atol=1e-9):
            raise ValueError(f'C-{reg}: area_km2 differs from the attribute table')
        if set(COLUMNS) & set(c.columns):
            raise ValueError(f'C-{reg}: topography columns exist already')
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

        hyps['rgi_id'] = c['rgi_id'].to_numpy()
        hyps.insert(1, 'area_km2', c['area_km2'].to_numpy())  # as in G: the area of the attribute table
        build.write_side_csv('C', reg, 'hypsometry.csv', hyps)

        dems = ', '.join(f'{k} {n}' for k, n in attrs['dem_source'].value_counts().items())
        build.log_bulk('C', reg, 'attributes.csv',
                       f'new columns {", ".join(COLUMNS)}: RGITOPO December 2026 ({dems})', len(c))
        build.log_bulk('C', reg, 'hypsometry.csv', f'new file: hypsometry of each complex, bins '
                       f'{hyps.columns[2]} to {hyps.columns[-1]} m', len(hyps))
        log.info('C-%s: topography for %d complexes (%s)', reg, len(c), dems)
