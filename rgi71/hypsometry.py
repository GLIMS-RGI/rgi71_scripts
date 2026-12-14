"""Region-wide hypsometry (T#56): area per 50 m elevation band, summed over the
first-order (o1) and second-order (o2) regions.

Format of the files attached to T#56 (2024): one row per elevation band (named
by its centre, as in the hypsometry files of each region), one column per
region, area in km². Unlike the T#56 code, the bands span the whole product (the
code kept only the bands of region 01, which drops the area above 6175 m in
regions 13 to 15), and a band without ice is 0, not empty.
"""
import io

import pandas as pd

from . import tables

LEVELS = {'o1': 'o1region', 'o2': 'o2region'}
PRODUCTS = ('G', 'C')  # the products with a hypsometry file (C since T#54)


def file_name(prefix, product, level):
    return f'{prefix}-{product}-hypsometry_{level}-regions.csv'


def region_hypsometry(parts):
    """{'o1': DataFrame, 'o2': DataFrame} from [(attributes, hypsometry)] of each region.

    attributes: rgi_id, o1region, o2region; hypsometry: the hypsometry.csv of
    the region (rgi_id, area_km2, bins in per mille)."""
    rows = []
    for attrs, hyps in parts:
        h = hyps.set_index('rgi_id')
        area = h.pop('area_km2')
        h.columns = [int(c) for c in h.columns]
        a = h.fillna(0).div(1000).mul(area, axis=0)
        regs = attrs.set_index('rgi_id').loc[a.index, list(LEVELS.values())]
        rows.append(pd.concat([regs, a], axis=1))
    df = pd.concat(rows).fillna(0)
    bins = sorted(c for c in df.columns if isinstance(c, int))
    bins = list(range(bins[0], bins[-1] + 1, 50))
    out = {}
    for level, col in LEVELS.items():
        s = df.groupby(col)[[b for b in bins if b in df.columns]].sum()
        s = s.reindex(columns=bins, fill_value=0.0).astype(float).T
        s.columns.name = None
        out[level] = s
    return out


def to_csv_bytes(df):
    buf = io.StringIO()
    df.to_csv(buf)
    return buf.getvalue().encode()


def read_parts_from_zips(zips_and_stems):
    """[(attributes, hypsometry)] from regional release zips: [(ZipFile, stem)]."""
    parts = []
    for z, stem in zips_and_stems:
        with z.open(f'{stem}-attributes.csv') as f:
            attrs = tables.read_csv_text(f)[['rgi_id', 'o1region', 'o2region']]
        with z.open(f'{stem}-hypsometry.csv') as f:
            hyps = tables.read_side_csv(f, dtype={'rgi_id': str})
        parts.append((attrs, hyps))
    return parts
