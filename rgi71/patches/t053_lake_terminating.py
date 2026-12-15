"""T#53: lake-terminating glaciers, from the global lake-terminating glacier classification
(GLIMS-RGI/lake_terminating, a community effort led by William Armstrong and Tobias Bolch,
submitted to ESSD; cfg.LAKES_DIR, rgi71/lakes.py).

- term_type: where it is 9 (not assigned) in 7.0, set from lake_cat with the dataset's own
  rule: 0 and 1 land-terminating, 2 and 3 lake-terminating, 98 shelf, 99 marine. Glaciers
  already marine-terminating in 7.0 (Kochtitzky et al. 2022) keep 1, also the 10 with a
  lake category of 2 or 3. Region 19 is set by T#52 (runs before) from the same dataset.
  Logged as one bulk entry per region and new value (Fabien, 2026-12-15).
- New G column lake_cat after term_type (Fabien, 2026-12-15), all regions: the lake
  category 0-3 of the dataset, so that the detail lost in term_type (1 becomes land) is
  kept; the dataset's 98 and 99 (shelf, marine) become 0 (no lake).
"""
import json
import logging

from .. import lakes

ISSUE = 'T#53'
TITLE = 'Lake-terminating glaciers'
SECTION = 'values'
CHANGELOG = """
RGI 7.0 had no information on lake-terminating glaciers: the terminus type (`term_type`) of
all glaciers but the marine-terminating ones was "not assigned" (9). It now comes from the
global lake-terminating glacier classification (https://github.com/GLIMS-RGI/lake_terminating),
a community effort led by William Armstrong and Tobias Bolch, which classified every RGI 7.0
glacier for about the year 2000. Glaciers in contact with a lake along more than 10 % of their
terminus are lake-terminating (2), the others land-terminating (0); a few more marine- (1) and
shelf-terminating (3) glaciers were mapped too. Glaciers that were marine-terminating in
RGI 7.0 keep this type. The new attribute `lake_cat` gives the category of the classification:
0 no lake, 1 lakes in contact with less than 10 % of the terminus, 2 less than 50 %, 3 more
than 50 %.
"""

COLUMN = 'lake_cat'
AFTER = 'term_type'
METADATA = {
    'long_name': 'Lake-terminating category',
    'description': 'Contact of the glacier terminus with a lake, about the year 2000: 0 no lake, '
                   '1 lakes in contact with less than 10 % of the terminus, 2 less than 50 %, '
                   '3 more than 50 %. From the global lake-terminating glacier classification '
                   '(GLIMS-RGI/lake_terminating). See user guide.',
    'datatype': 'int', 'units': '', 'source': 'RGI', 'rgi6_name': '',
}

log = logging.getLogger(__name__)


def apply(build):
    for product, reg in build.items():
        if product != 'G':
            continue
        g = build.read('G', reg)
        if COLUMN in g.columns:
            raise ValueError(f'G-{reg}: {COLUMN} exists already')
        cat = lakes.read(reg, g['rgi_id'])
        counts = lakes.set_term_type(build, reg, g, cat, f'lake-terminating classification ({lakes.SOURCE})')

        g.insert(g.columns.get_loc(AFTER) + 1, COLUMN, cat.map(lakes.LAKE_CAT).to_numpy())
        meta = {}
        for k, v in build.metadata('G', reg).items():
            meta[k] = v
            if k == AFTER:
                meta[COLUMN] = METADATA
        build.side('G', reg, 'attributes_metadata.json').write_text(json.dumps(meta, indent=2))
        build.write('G', reg, g)
        n = g[COLUMN].value_counts().sort_index().to_dict()
        build.log_bulk('G', reg, 'attributes.csv', f'new column {COLUMN}: lake category of {lakes.SOURCE} '
                       f'({", ".join(f"{k}: {v}" for k, v in n.items())})', len(g))
        log.info('G-%s: term_type of %d glaciers %s, %s %s', reg, sum(counts.values()), counts, COLUMN, n)
