"""T#52: terminus type of the glaciers of region 19 (Antarctic and Subantarctic).

In RGI 7.0 every G-19 glacier has term_type 9 (not assigned): the marine-terminating
classification of 7.0 (Kochtitzky et al. 2022, T#26) covered the other regions only.
Will Kochtitzky's team (Miles Sterner, Will Kochtitzky, Kailey Potter, Mike Cloutier;
valid for about 2000, mostly from LIMA) classified all region 19 glaciers. Their table was
merged into the lake-terminating glacier classification (GLIMS-RGI/lake_terminating, 2024,
revised in 2025 during the ESSD review, with Robert McNabb), which RGI 7.1 uses (Fabien,
2026-12-15; the original table sent to the RGI is in cfg.ADDITIONAL_DIR, not used).

term_type from the dataset's lake_cat (rgi71/lakes.py): 0, 1 land; 2, 3 lake; 98 shelf
(code 3 in RGI 7); 99 marine. Logged as one bulk entry per new value; the per-glacier
values are those of the dataset. The new column lake_cat is added by T#53.
"""
import logging

from .. import lakes

ISSUE = 'T#52'
TITLE = 'Terminus type in region 19 (Antarctic and Subantarctic)'
SECTION = 'values'
CHANGELOG = """
In RGI 7.0, the terminus type (`term_type`) of all glaciers in region 19 (Antarctic and
Subantarctic) was "not assigned" (9). It now comes from a classification of all region 19
glaciers by Miles Sterner, Will Kochtitzky, Kailey Potter and Mike Cloutier, valid for about
the year 2000 (mostly based on the Landsat Image Mosaic of Antarctica, LIMA), as published in
the global lake-terminating glacier classification (https://github.com/GLIMS-RGI/lake_terminating):
land-terminating (0), marine-terminating (1), lake-terminating (2) or shelf-terminating (3).
"""

REGION = '19'

log = logging.getLogger(__name__)


def apply(build):
    if ('G', REGION) not in build.items():
        return
    g = build.read('G', REGION)
    if (g['term_type'] != lakes.NOT_ASSIGNED).any():
        raise ValueError(f'G-{REGION}: term_type is not {lakes.NOT_ASSIGNED} everywhere')
    cat = lakes.read(REGION, g['rgi_id'])
    counts = lakes.set_term_type(build, REGION, g, cat, f'region 19 classification ({lakes.SOURCE})')
    build.write('G', REGION, g)
    log.info('G-%s: term_type of %d glaciers: %s', REGION, sum(counts.values()), counts)
