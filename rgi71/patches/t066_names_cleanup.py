"""T#66 (follow-up): glacier names with a lost character, stray endings, `<Null>`.

Like the garbled names of t066_names_encoding, these come from GLIMS, but they
can't be undone by decoding:
- 42 names in which GLIMS had replaced a character by `?` (regions 10, 11, 17,
  19). Restored by hand: corrections/t066_names_cleanup.csv, with the source of
  each row: Ethan Welty's renames (glims_issue_tracker#15), and the Soviet glacier
  catalogue for `№21 (Kolosova)` (Ethan Welty on rgi_issue_tracker#66). The
  table runs first: one of its names also ends with a comma.
- Names ending with `,` or `, -` (e.g. `Alexander Island,`): the ending is
  removed, with the two rules of Ethan Welty's clean-up, in his order.
- `<Null>` (a GIS placeholder for an empty value): replaced by an empty name.

Kept as they are (decision D12 of the RGI 7.1 team: 7.1 repairs what software
broke, it doesn't rename glaciers): the `?` of the French glacier inventory,
which marks an uncertain name or code (region 11, e.g. `du Col de Sirac?`),
`None` (region 16), inventory codes and "no name" markers.

The patch fails if the number of names changed by a rule, per region, is not
the expected one, or if a `?` is left in a name other than the French ones.
"""
import re

from .. import config as cfg
from ..corrections import apply_attribute_table

ISSUE = 'T#66'
TITLE = 'Glacier names: lost characters restored, stray endings removed'
SECTION = 'values'
CHANGELOG = r"""
In some glacier names (`glac_name`), GLIMS had replaced an accented or non-Latin character by
`?`, e.g. `Gl. Casta?o Overa` or `?21 (Kolosova)`. These names are restored
(`Gl. Castaño Overa`, `№21 (Kolosova)`), from the corrections published by Ethan Welty in the
[GLIMS issue tracker](https://github.com/GLIMS-RGI/glims_issue_tracker/issues/15) and, for
`№21 (Kolosova)`, from the Soviet glacier catalogue. Two of these names also get a spelling fix
(`Gl. Güssfeldt`, `Gl. Nordenskjöld`), and one a fix of case (`Gl. Bahía del Toro`). Some names
ended with a stray `,` or `, -` (e.g. `Alexander Island,`): the ending is removed. One name was
the placeholder `<Null>`: it is now empty, as for other glaciers without a name. The `?` in
names of the French glacier inventory is kept: it marks an uncertain name or code
(e.g. `du Col de Sirac?`).
"""

TABLE = cfg.CORRECTIONS_DIR / 't066_names_cleanup.csv'

ENDINGS = [re.compile(r',$'), re.compile(r', -$')]  # applied in this order
NULLS = {'<Null>'}

# Names changed by each rule, per region (2026-12-10, all 19 regions; the table
# runs first, so the name with both a `?` and a comma counts in the table only)
EXPECTED = {'ending': {'03': 4, '04': 9, '07': 26, '11': 89, '16': 48, '19': 139},
            'null': {'12': 1}}
# Names with a `?` after the patch: the French inventory's marks, all in region 11
QUESTION_MARKS_LEFT = {'11': 28}


def clean(s):
    """(new name, 'ending' | 'null') or (s, None) if the rules don't change s."""
    if not isinstance(s, str):
        return s, None
    if s in NULLS:
        return '', 'null'
    new = s
    for p in ENDINGS:
        new = p.sub('', new)
    return (new, 'ending') if new != s else (s, None)


def apply(build):
    apply_attribute_table(build, TABLE)

    found = {kind: {} for kind in EXPECTED}
    left = {}
    for product, reg in build.items():
        if product != 'G':
            continue
        gdf = build.read(product, reg)
        col = gdf.columns.get_loc('glac_name')
        changed = False
        for i, (rgi_id, name) in enumerate(zip(gdf['rgi_id'], gdf['glac_name'])):
            new, kind = clean(name)
            if kind is not None:
                gdf.iloc[i, col] = new
                found[kind][reg] = found[kind].get(reg, 0) + 1
                build.log_change(product, reg, 'attributes.csv', 'rgi_id', rgi_id, 'glac_name', name, new)
                changed = True
            if isinstance(new, str) and '?' in new:
                left[reg] = left.get(reg, 0) + 1
        if changed:
            build.write(product, reg, gdf)

    regions = {r for p, r in build.items() if p == 'G'}
    for kind, counts in EXPECTED.items():
        expected = {r: n for r, n in counts.items() if r in regions}
        if found[kind] != expected:
            raise ValueError(f'names changed ({kind}) per region: {found[kind]}, expected {expected}')
    expected = {r: n for r, n in QUESTION_MARKS_LEFT.items() if r in regions}
    if left != expected:
        raise ValueError(f'names with a `?` left per region: {left}, expected {expected}')
