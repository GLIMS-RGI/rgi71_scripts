"""The patches, in the order they are applied.

A patch is a module with:
    ISSUE: 'T#59' (rgi_issue_tracker), 'R#2' (rgi71_scripts), 'D1' (decision of the RGI 7.1 team, no issue)
    TITLE: one line, for users: the heading of its entry in the change log
    SECTION: section of the change log (rgi71/changelog.py, SECTIONS)
    CHANGELOG: markdown for users of the data, what changed and why; the
               writer adds products, regions and counts from the logs
    apply(build): changes the working copy through the Build helpers and logs
                  every change (build.log_change / build.log_bulk)

Module names: t059_... (tracker), r002_... (rgi71_scripts), d01_... (decision),
new_... (problem without an issue yet).
"""
import logging

from . import (d01_ids_v71, new_aspect_sec_int, t041_rgi6_links, t043_2d, t044_c_src_date,
               t048_valid_c, t052_term_type_19, t053_lake_terminating, t054_c_topography, t056_region_hypsometry, t049_readme_names, t059_analysts, t064_primeclass_17, t066_names_cleanup,
               t066_names_encoding, t066_shp_utf8)

PATCHES = [
    t041_rgi6_links,  # before d01: the corrected files have 7.0 ids, which d01 renames
    d01_ids_v71,
    t059_analysts,
    t066_names_encoding,
    t066_names_cleanup,  # after d01 (its table has 7.1 ids)
    t044_c_src_date,  # after the G and C ids are 7.1 (d01), like the CtoG links
    t054_c_topography,  # after d01: renames the 7.0 ids of its input
    t056_region_hypsometry,  # after t054 (C hypsometry)
    t052_term_type_19,  # after d01: renames the 7.0 ids of its input
    t053_lake_terminating,  # after t052 (region 19 term_type), adds lake_cat
    t064_primeclass_17,
    new_aspect_sec_int,
    t043_2d,
    t048_valid_c,  # after t043: works on 2D geometries
    t066_shp_utf8,
    t049_readme_names,
]

log = logging.getLogger(__name__)


def name(patch):
    return patch.__name__.split('.')[-1]


def run_patches(build, until=None):
    names = [name(p) for p in PATCHES]
    if until is not None and until not in names:
        raise ValueError(f'unknown patch {until}, known: {names}')
    for p in PATCHES:
        log.info('patch %s (%s): %s', name(p), p.ISSUE, p.TITLE)
        build.current_patch = p
        try:
            p.apply(build)
        finally:
            build.current_patch = None
        if name(p) == until:
            log.info('stopping after %s (--until)', until)
            break
