"""T#52: terminus type of the glaciers of region 19 (Antarctic and Subantarctic).

In RGI 7.0 every G-19 glacier has term_type 9 (not assigned): the marine-terminating
classification of 7.0 (Kochtitzky et al. 2022, T#26) covered the other regions only.
Will Kochtitzky sent a classification of all region 19 glaciers (Miles Sterner, Will
Kochtitzky, Kailey Potter, Mike Cloutier; valid for about 2000, mostly from LIMA):
cfg.ADDITIONAL_DIR / SOURCE, one row per 7.0 id, MD5 in inputs/. T#52: use the table as
it is, not GLIMS.

The table uses the codes of RGI 6 (Will: "the traditional RGI classification"): 0 land,
1 marine, 2 lake, 5 shelf-terminating, 9 not assigned. RGI 7 codes shelf-terminating as 3
(user guide), so 5 becomes 3. Checked against RGI 6 region 19 (largest overlap, RGI6
links): 165 of the 182 glaciers whose RGI 6 glacier has TermType 5 have 5 here
[verified 2026-12-15]. Rows marked DEL (123 small outlines, median 0.03 km², flagged
for removal) keep 9: 7.1 does not change outlines. 22 ids appear twice, always with the
same value.

Every changed value is logged (product G, region 19, column term_type). The patch fails
if the file differs from the MD5 list, if its ids or GLIMS ids differ from G-19, if an id
has two different values, if a code is unknown, or if a glacier is not 9 in the build.
"""
import logging

import pandas as pd

from .. import config as cfg
from ..inputs import check_inputs

ISSUE = 'T#52'
TITLE = 'Terminus type in region 19 (Antarctic and Subantarctic)'
SECTION = 'values'
CHANGELOG = """
In RGI 7.0, the terminus type (`term_type`) of all glaciers in region 19 (Antarctic and
Subantarctic) was "not assigned" (9). It now comes from a classification of all region 19
glaciers by Miles Sterner, Will Kochtitzky, Kailey Potter and Mike Cloutier, valid for about
the year 2000 (mostly based on the Landsat Image Mosaic of Antarctica, LIMA): land-terminating
(0), marine-terminating (1), lake-terminating (2) or shelf-terminating (3). Small outlines that
the classification flags for removal keep "not assigned": RGI 7.1 does not change outlines.
"""

SOURCE = 'Antarctica_term_type_attributes.csv'
REGION = '19'
COLUMN = 'term_type'
# code in the table -> RGI 7 code (None: keep the 7.0 value)
CODES = {'0': 0, '1': 1, '2': 2, '5': 3, '9': 9, 'DEL': None}
OLD = 9

log = logging.getLogger(__name__)


def read_source(path):
    """{7.0 rgi_id: (glims_id, RGI 7 code or None)} from the table."""
    t = pd.read_csv(path, dtype=str, keep_default_na=False)
    if list(t.columns) != ['rgi_id', 'glims_id', 'updated_term_type']:
        raise ValueError(f'{path.name}: unexpected columns {list(t.columns)}')
    unknown = set(t['updated_term_type']) - set(CODES)
    if unknown:
        raise ValueError(f'{path.name}: unknown codes {sorted(unknown)}')
    t = t.drop_duplicates()
    if t['rgi_id'].duplicated().any():
        raise ValueError(f'{path.name}: ids with two values, e.g. {t.loc[t["rgi_id"].duplicated(), "rgi_id"].iloc[0]}')
    return {r.rgi_id: (r.glims_id, CODES[r.updated_term_type]) for r in t.itertuples()}


def apply(build):
    if ('G', REGION) not in build.items():
        return
    path = cfg.ADDITIONAL_DIR / SOURCE
    check_inputs([path], cfg.ADDITIONAL_DIR, manifest=cfg.ADDITIONAL_MD5)
    table = read_source(path)
    table = {k.replace(f'{cfg.PREFIX_IN}-', f'{cfg.PREFIX_OUT}-'): v for k, v in table.items()}  # D1

    g = build.read('G', REGION)
    if set(table) != set(g['rgi_id']):
        raise ValueError(f'G-{REGION}: the ids of {SOURCE} differ from the attribute table')
    glims = g.set_index('rgi_id')['glims_id']
    bad = [k for k, (gid, _) in table.items() if glims[k] != gid]
    if bad:
        raise ValueError(f'G-{REGION}: {len(bad)} GLIMS ids differ from {SOURCE}, e.g. {bad[0]}')
    if (g[COLUMN] != OLD).any():
        raise ValueError(f'G-{REGION}: {COLUMN} is not {OLD} everywhere: the table replaces 7.0 values only')

    new = g['rgi_id'].map(lambda k: table[k][1]).fillna(OLD).astype(g[COLUMN].dtype)
    changed = new != g[COLUMN]
    for rid, value in zip(g.loc[changed, 'rgi_id'], new[changed]):
        build.log_change('G', REGION, 'attributes.csv', 'rgi_id', rid, COLUMN, str(OLD), str(value))
    g[COLUMN] = new
    build.write('G', REGION, g)
    log.info('G-%s: %s of %d glaciers from %s (%s)', REGION, COLUMN, int(changed.sum()), SOURCE,
             new.value_counts().sort_index().to_dict())
