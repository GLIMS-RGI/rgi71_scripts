"""T#66: 328 garbled glacier names (glac_name, G product).

Both errors come from the GLIMS export used for 7.0 (May 2023), which mixes
encodings in glac_name, sometimes within one submission, and declares Latin-1:
- UTF-8 bytes read as Latin-1 (regions 03, 08, 10, 12), e.g. 'BessedÃ¸rbreen'.
  Repaired by s.encode('latin-1').decode('utf-8').
- DOS code page bytes read as Latin-1 (region 11, submission 731): they show
  as C1 control characters, e.g. 'Mont V\\x82lan-W'. Repaired by
  s.encode('latin-1').decode('cp437'). Only bytes 0x80-0x9A occur, for which
  CP437 and CP850 agree; the patch fails on any other byte in such a name.

Letters are kept as submitted, including Cyrillic ones (D11). The patch fails
if the number of repaired names per region is not the expected one, or if any
text column of any product, or submission_info.csv, still holds either error.
"""
import re

import pandas as pd

ISSUE = 'T#66'
TITLE = 'Garbled glacier names repaired'
SECTION = 'values'
CHANGELOG = r"""
Some glacier names (`glac_name`) were garbled: their characters had been decoded with the
wrong character encoding in the GLIMS export used to build RGI 7.0. Names written in UTF-8
had been read as Latin-1, e.g. `BessedÃ¸rbreen` for `Bessedørbreen`, or `14Ð°` for `14а`
(with a Cyrillic а). Swiss names written in a DOS code page (CP437) had been read as Latin-1:
they showed invisible control characters, e.g. `Mont V\x82lan-W` for `Mont Vélan-W`. Both
errors are repaired without loss, in the attribute tables and in the shapefiles. Letters are
kept as submitted, including Cyrillic ones. Names in which GLIMS had replaced a character by
`?` (e.g. `Gl. Casta?o Overa`) are not an encoding error: they have their own entry in this
change log.
"""

# Repaired names per kind and region (2026-12-07, all 19 regions)
EXPECTED = {'utf8': {'03': 1, '08': 95, '10': 22, '12': 65}, 'cp437': {'11': 145}}

C1 = re.compile('[\x80-\x9f]')
CP437_BYTES = range(0x80, 0x9B)  # where CP437 and CP850 agree


def repair(s):
    """(repaired name, 'utf8' | 'cp437') or (s, None) if s is not garbled."""
    if not isinstance(s, str):
        return s, None
    try:
        raw = s.encode('latin-1')
    except UnicodeEncodeError:
        return s, None  # holds characters beyond Latin-1: not read as Latin-1
    if raw.isascii():
        return s, None
    try:
        return raw.decode('utf-8'), 'utf8'  # non-ASCII valid UTF-8: always differs from s
    except UnicodeDecodeError:
        pass
    if C1.search(s):
        other = sorted({hex(b) for b in raw if b >= 0x80 and b not in CP437_BYTES})
        if other:
            raise ValueError(f'{s!r}: C1 characters together with bytes {other}, '
                             'the DOS code page is ambiguous')
        return raw.decode('cp437'), 'cp437'
    return s, None


def garbled(s):
    """True if s still holds one of the two errors."""
    return isinstance(s, str) and (bool(C1.search(s)) or repair(s)[1] is not None)


def apply(build):
    found = {kind: {} for kind in EXPECTED}
    for product, reg in build.items():
        if product != 'G':
            continue
        gdf = build.read(product, reg)
        changed = False
        for i, (rgi_id, name) in enumerate(zip(gdf['rgi_id'], gdf['glac_name'])):
            new, kind = repair(name)
            if kind is None:
                continue
            gdf.iloc[i, gdf.columns.get_loc('glac_name')] = new
            found[kind][reg] = found[kind].get(reg, 0) + 1
            build.log_change(product, reg, 'attributes.csv', 'rgi_id', rgi_id, 'glac_name', name, new)
            changed = True
        if changed:
            build.write(product, reg, gdf)

    regions = {r for p, r in build.items() if p == 'G'}
    for kind, counts in EXPECTED.items():
        expected = {r: n for r, n in counts.items() if r in regions}
        if found[kind] != expected:
            raise ValueError(f'repaired names ({kind}) per region: {found[kind]}, expected {expected}')

    # Nothing garbled may be left, in any text column
    left = []
    for product, reg in build.items():
        tables = [('attributes.csv', build.read(product, reg).drop(columns='geometry'))]
        if product == 'G':
            tables.append(('submission_info.csv', build.read_side_csv(product, reg, 'submission_info.csv')))
        for file, df in tables:
            for c in df.columns:
                if pd.api.types.is_numeric_dtype(df[c]):
                    continue
                n = int(df[c].map(garbled).sum())
                if n:
                    left.append(f'{product}-{reg} {file} {c}: {n}')
    if left:
        raise ValueError(f'garbled text left after the repair: {left}')
