"""New column src_date in the glacier complex (C) product (T#44).

Rule (D9, decided by Fabien 2026-12-14): the src_date of a complex is the
src_date of its member glaciers (CtoG links) that covers the largest part of
its area, i.e. the area-weighted mode of the full dates, with the area_km2 of
the G product. This is the rule OGGM uses for the year of a complex, without
OGGM's cap at 2019. In 7.0, 583 of the 192,869 complexes have members of more
than one date (503 of more than one year); the others take the date of their
members.

The column goes after o2region, where src_date sits in G (before cenlon), with
a metadata entry like the one of G. A new column is not a change of values:
the patch logs one bulk entry "new column src_date: ..." per region, which the
check uses to accept the new column, field and metadata entry.

The patch fails if a complex has two dates with the same largest area (none
in 7.0), if a member date is empty, or if the CtoG links and the G product
don't hold the same glaciers. It needs the G product of each C region.
"""
import json
import logging

import pandas as pd

ISSUE = 'T#44'
TITLE = 'Glacier complexes: new attribute `src_date`'
SECTION = 'new'
CHANGELOG = """
The glacier complex (C) product now has an outline source date, `src_date`, as the glacier
(G) product. A complex is made of glaciers whose outlines may come from different dates: its
`src_date` is the date of the member glaciers that cover the largest part of its area. Most
complexes have only one date.
"""

COLUMN = 'src_date'
AFTER = 'o2region'
METADATA = {
    'long_name': 'Outline source date',
    'description': ('The as-of date for the outline of the glacier complex, in the format ISO 8601: '
                    'the source date (src_date) of the member glaciers that cover the largest part '
                    'of its area. Most glacier complexes have only one date.'),
    'datatype': 'str',
    'units': 'date',
    'source': 'RGI',
    'rgi6_name': '',
}

log = logging.getLogger(__name__)


def area_weighted_mode(links, g):
    """{complex id: date} from the CtoG links ({complex id: [glacier ids]}) and the G
    attributes (rgi_id, src_date, area_km2). Also returns the number of complexes
    with more than one date."""
    m = pd.DataFrame([(c, x) for c, members in links.items() for x in members], columns=['c', 'rgi_id'])
    if not m['rgi_id'].is_unique or set(m['rgi_id']) != set(g['rgi_id']):
        raise ValueError('the CtoG links and the G product do not hold the same glaciers')
    m = m.merge(g[['rgi_id', COLUMN, 'area_km2']], on='rgi_id', validate='1:1')
    if (m[COLUMN] == '').any() or m[COLUMN].isna().any():
        raise ValueError(f'empty {COLUMN} in G')
    s = m.groupby(['c', COLUMN], sort=False)['area_km2'].sum().reset_index()
    top = s.loc[s['area_km2'] == s.groupby('c')['area_km2'].transform('max')]
    ties = top.loc[top['c'].duplicated(keep=False)]
    if len(ties):
        raise ValueError(f'{ties["c"].nunique()} complexes have two dates with the same largest area, '
                         f'e.g. {ties.head(4).values.tolist()}: D9 has no rule for ties')
    dates = top.set_index('c')[COLUMN]
    return {c: dates[c] for c in links}, int((s.groupby('c').size() > 1).sum())


def apply(build):
    for product, reg in build.items():
        if product != 'C':
            continue
        if 'G' not in build.products:
            raise ValueError(f'C-{reg}: {COLUMN} of C (T#44) is computed from G: build G too')
        links = json.loads(build.side('C', reg, 'CtoG_links.json').read_text())
        dates, n_multi = area_weighted_mode(links, build.read('G', reg))

        c = build.read('C', reg)
        if list(c['rgi_id']) != list(links):
            raise ValueError(f'C-{reg}: the CtoG links are not in the order of the attribute table')
        if COLUMN in c.columns:
            raise ValueError(f'C-{reg}: {COLUMN} exists already')
        c.insert(c.columns.get_loc(AFTER) + 1, COLUMN, c['rgi_id'].map(dates))

        meta = build.metadata('C', reg)
        new = {}
        for k, v in meta.items():
            new[k] = v
            if k == AFTER:
                new[COLUMN] = METADATA
        build.side('C', reg, 'attributes_metadata.json').write_text(json.dumps(new, indent=2))
        build.write('C', reg, c)

        build.log_bulk('C', reg, 'attributes.csv',
                       f'new column {COLUMN}: area-weighted mode of the member glaciers ({n_multi} '
                       f'complexes with more than one date)', len(c))
        log.info('C-%s: %s for %d complexes, %d with more than one date', reg, COLUMN, len(c), n_multi)
