"""D1 (decision 2026-12-07): ids and version strings go from 7.0 to 7.1.

RGI2000-v7.0-G-11-00001 -> RGI2000-v7.1-G-11-00001: the numbers stay the same.
Also "RGI 7.0" -> "RGI 7.1" in the metadata descriptions.
File names are set by the writer, not here.
"""
from .. import config as cfg

ISSUE = 'D1'
TITLE = 'Version 7.1 in identifiers and file names'
SECTION = 'ids'
CHANGELOG = """
All identifiers and all file names change from `RGI2000-v7.0-` to `RGI2000-v7.1-`: `rgi_id` in
every product, the glacier identifiers of the I and L products (`rgi_g_id_1`, `rgi_g_id_2`,
`rgi_g_id`), and the identifiers in `hypsometry.csv`, `rgi6_links.csv` and `CtoG_links.json`.
The numbers do not change: `RGI2000-v7.0-G-11-00001` and `RGI2000-v7.1-G-11-00001` are the
same glacier, so a text replacement maps RGI 7.0 identifiers to RGI 7.1. The descriptions in
the metadata files say "RGI 7.1". The regions file is now `RGI2000-v7.1-regions.zip`, with the
same content as in RGI 7.0.
"""

ID_COLUMNS = ('rgi_id', 'rgi_g_id', 'rgi_g_id_1', 'rgi_g_id_2')
OLD_ID, NEW_ID = f'{cfg.PREFIX_IN}-', f'{cfg.PREFIX_OUT}-'
OLD_TXT, NEW_TXT = f'RGI {cfg.VERSION_IN}', f'RGI {cfg.VERSION_OUT}'


def apply(build):
    for product, reg in build.items():
        gdf = build.read(product, reg)
        for c in ID_COLUMNS:
            if c not in gdf:
                continue
            ok = gdf[c].str.startswith(OLD_ID)
            if not ok.all():
                raise ValueError(f'{product}-{reg}: {(~ok).sum()} values of {c} do not start with {OLD_ID}')
            gdf[c] = NEW_ID + gdf[c].str[len(OLD_ID):]
            build.log_bulk(product, reg, 'attributes.csv', f'{c}: {OLD_ID} -> {NEW_ID}', len(gdf))
        build.write(product, reg, gdf)

        # Side files: plain byte replacement keeps everything else identical
        for name in cfg.SIDE_FILES[product]:
            path = build.side(product, reg, name)
            data = path.read_bytes()
            pairs = [(OLD_ID, NEW_ID)]
            if name.endswith('metadata.json'):
                pairs.append((OLD_TXT, NEW_TXT))
            for old, new in pairs:
                n = data.count(old.encode())
                if n:
                    data = data.replace(old.encode(), new.encode())
                    build.log_bulk(product, reg, name, f'{old} -> {new}', n)
            path.write_bytes(data)
