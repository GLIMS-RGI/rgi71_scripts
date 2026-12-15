"""The global lake-terminating glacier classification (GLIMS-RGI/lake_terminating), used by
T#52 (term_type of region 19) and T#53 (term_type of the other regions, new column lake_cat).

The dataset (cfg.LAKES_DIR, one CSV per region, MD5 in inputs/) gives a category lake_cat to
every RGI 7.0 glacier: 0 no lake, 1 lakes in contact with less than 10 % of the terminus,
2 less than 50 %, 3 more than 50 %; 98 shelf-terminating and 99 marine-terminating where the
contributors also mapped those (regions 03, 07, 17, 19). The mapping to term_type is the
dataset's own (scripts/assign_term_type.py): 0 and 1 land-terminating, 2 and 3
lake-terminating, 98 shelf, 99 marine, set only where term_type is 9 (not assigned).
"""
import numpy as np
import pandas as pd

from . import config as cfg
from .inputs import check_inputs

CATS = (0, 1, 2, 3, 98, 99)
TERM_TYPE = {0: 0, 1: 0, 2: 2, 3: 2, 98: 3, 99: 1}
LAKE_CAT = {0: 0, 1: 1, 2: 2, 3: 3, 98: 0, 99: 0}  # marine and shelf: no lake
NOT_ASSIGNED = 9
SOURCE = 'GLIMS-RGI/lake_terminating'


def source(reg):
    files = sorted(cfg.LAKES_DIR.glob(f'{cfg.PREFIX_IN}-G-{reg}_*_lakeflag.csv'))
    if len(files) != 1:
        raise ValueError(f'expected one lake file for region {reg} in {cfg.LAKES_DIR}, found {len(files)}')
    return files[0]


def read(reg, ids):
    """lake_cat as in the dataset (int Series indexed by the ids of the working copy, in the
    order of `ids`, which must be the ids of G-<reg>)."""
    path = source(reg)
    check_inputs([path], cfg.ADDITIONAL_DIR, manifest=cfg.ADDITIONAL_MD5)
    t = pd.read_csv(path, usecols=['rgi_id', 'lake_cat'], dtype={'rgi_id': str})
    if t['lake_cat'].isna().any() or not t['lake_cat'].isin(CATS).all():
        raise ValueError(f'{path.name}: lake_cat empty or not in {CATS}')
    if t['rgi_id'].duplicated().any():
        raise ValueError(f'{path.name}: duplicated ids')
    t['rgi_id'] = t['rgi_id'].str.replace(f'{cfg.PREFIX_IN}-', f'{cfg.PREFIX_OUT}-', regex=False)  # D1
    s = t.set_index('rgi_id')['lake_cat'].astype('int64')
    if set(s.index) != set(ids):
        raise ValueError(f'{path.name}: the ids differ from G-{reg}')
    return s.loc[list(ids)]


def set_term_type(build, reg, g, lake_cat, description):
    """Set term_type of g from lake_cat where it is NOT_ASSIGNED, and log one bulk entry per
    new value ("values of term_type 9 -> <v>: <description>"). Returns {new value: n}."""
    old = g['term_type'].to_numpy()
    new = np.where(old == NOT_ASSIGNED, lake_cat.map(TERM_TYPE).to_numpy(), old)
    counts = pd.Series(new[old != new]).value_counts().sort_index()
    g['term_type'] = new.astype(g['term_type'].dtype)
    for v, n in counts.items():
        build.log_bulk('G', reg, 'attributes.csv', f'values of term_type {NOT_ASSIGNED} -> {v}: {description}', int(n))
    return {int(v): int(n) for v, n in counts.items()}
