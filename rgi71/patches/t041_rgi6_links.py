"""T#41: the RGI6 link files of 7.0 are wrong.

A bug dropped every overlap smaller than 200 km² (instead of 200 m²), and the
links were computed region by region instead of globally. The corrected files
were published on 2023-11-14 (cfg.RGI6_LINKS_URL, built by
rgi7_scripts/workflow/postprocessing/recompute_links_after_release/). They
replace the 7.0 files as they are, in their own format (D13): no unnamed index
column, and two more columns, rgi7_reg and rgi6_reg (the format the 7.0 user
guide describes). The global file is shipped too (D14): the writer rebuilds it
from the regional files, which is exact, since the published global file is
the 19 regional files one after the other (checked here).

Runs before d01_ids_v71, which renames the 7.0 ids of these files.
"""
import io

from .. import config as cfg
from .. import tables
from ..inputs import check_inputs

ISSUE = 'T#41'
TITLE = 'Corrected links to RGI 6.0'
SECTION = 'values'
CHANGELOG = """
The files `rgi6_links.csv` list the overlaps between RGI 7 and RGI 6.0 glacier outlines. In
RGI 7.0 they were incomplete: a bug dropped every overlap smaller than 200 km² (instead of
those smaller than 200 m²), and overlaps across region boundaries were missed because they
were computed region by region. RGI 7.1 ships the corrected links, which were published
separately in November 2023. Their format is the one described in the RGI 7.0 user guide:
they give the region of both outlines (`rgi7_reg`, `rgi6_reg`) and no longer start with an
unnamed index column. The links of all regions are also in one file,
`global_files/attributes/RGI2000-v7.1-G-global-rgi6_links.csv.zip`.
"""

HEADER = (b'"rgi7_id","rgi6_id","rgi7_reg","rgi6_reg","overlap_area_km2","rgi7_area_fraction",'
          b'"rgi6_area_fraction","cluster_id","n_rgi7","n_rgi6"')


def source(reg):
    return cfg.RGI6_LINKS_DIR / f'{cfg.stem(cfg.PREFIX_IN, "G", reg)}-rgi6_links.csv'


def global_source():
    return cfg.RGI6_LINKS_DIR / f'{cfg.PREFIX_IN}-G-global-rgi6_links.csv'


def concat_csv(parts):
    """CSV files (bytes) one after the other, header once."""
    return parts[0] + b''.join(p.split(b'\n', 1)[1] for p in parts[1:])


def apply(build):
    regions = [r for p, r in build.items() if p == 'G']
    if not regions:
        return
    every = [source(r) for r in cfg.REGIONS]
    check_inputs(every + [global_source()], cfg.RGI6_LINKS_DIR, manifest=cfg.RGI6_LINKS_MD5)
    if concat_csv([p.read_bytes() for p in every]) != global_source().read_bytes():
        raise ValueError('the global links file is not the regional files one after the other')

    for reg in regions:
        data = source(reg).read_bytes()
        if data.split(b'\n', 1)[0] != HEADER:
            raise ValueError(f'{source(reg).name}: unexpected header')
        links = tables.read_side_csv(io.BytesIO(data), dtype={'rgi7_reg': str, 'rgi6_reg': str})
        if not (links['rgi7_reg'] == reg).all():
            raise ValueError(f'{source(reg).name}: rows of another region')
        ids = set(build.read('G', reg)['rgi_id'])
        unknown = set(links['rgi7_id']) - ids
        if unknown:
            raise ValueError(f'{source(reg).name}: {len(unknown)} rgi7_id not in G-{reg}, e.g. {sorted(unknown)[:3]}')
        n_old = len(build.read_side_csv('G', reg, 'rgi6_links.csv'))
        build.side('G', reg, 'rgi6_links.csv').write_bytes(data)
        build.log_bulk('G', reg, 'rgi6_links.csv',
                       f'replaced by the corrected links of 2023-11-14: {len(links)} links (7.0: {n_old})',
                       len(links))
    build.set_format('global_rgi6_links', True)
