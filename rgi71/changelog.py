"""The human-readable change log of the release (RGI2000-v7.1-changes.md)
and the list of changes in the release README.

Each patch module gives its own entry:
    TITLE      the heading (also printed in the build log)
    SECTION    one of SECTIONS
    CHANGELOG  markdown for users of the data: what changed and why

The rest of an entry comes from the change logs of the build (report/), so
it can't drift from what the build did: the products and regions the patch
touched, the number of values it changed, and the name of the patch. A patch
that changed nothing in this build (e.g. its regions were not built) has no
entry. Changes made by the copy step or the writer are in OTHER.
"""
import pandas as pd

from . import config as cfg
from .build import Build
from . import patches as patches_mod

SECTIONS = {
    'ids': 'Identifiers and file names',
    'new': 'New attributes',
    'values': 'Attributes and side tables',
    'geometry': 'Geometry',
    'format': 'File format',
}

# Values changed one by one (report/changes.csv), shipped in the release (D5)
CSV_LINK = f'[{cfg.CHANGES_CSV_NAME}](global_files/{cfg.CHANGES_CSV_NAME})'

ISSUE_URLS = {
    'T': ('', 'https://github.com/GLIMS-RGI/rgi_issue_tracker/issues/'),
    'R': ('rgi71_scripts', 'https://github.com/GLIMS-RGI/rgi71_scripts/issues/'),
}


def _has_checkpoints(b):
    copy = pd.read_csv(b.report / 'copy.csv', dtype=str, keep_default_na=False)
    return bool(copy['skipped'].str.contains('.ipynb_checkpoints/', regex=False).any())


# Changes made outside the patches. `applies(build)` tells whether the build has it.
OTHER = [
    {
        'ISSUE': 'T#42',
        'SECTION': 'format',
        'TITLE': 'No leftover `.ipynb_checkpoints` folders in the zips',
        'CHANGELOG': 'Some RGI 7.0 zips held a leftover `.ipynb_checkpoints` folder with an old copy of a '
                     'file (G-01, G-11, C-01 and the C global zip). The RGI 7.1 zips are built from a fixed '
                     'list of files.',
        'applies': _has_checkpoints,
    },
]


def issue_link(issue):
    """'T#59' -> '[#59](url)'; None for issues without a page ('D1', 'new')."""
    kind, _, num = issue.partition('#')
    if kind not in ISSUE_URLS or not num.isdigit():
        return None
    repo, url = ISSUE_URLS[kind]
    return f'[{repo}#{num}]({url}{num})'


def _and(words):
    words = list(words)
    return words[0] if len(words) == 1 else ', '.join(words[:-1]) + ' and ' + words[-1]


def _products(products):
    products = [p for p in cfg.PRODUCTS if p in set(products)]
    return f'the {_and(products)} product' + ('s' if len(products) > 1 else '')


def _regions(regions, counts=None):
    """'all regions', 'region 04', or 'regions 03 (1), 08 (95)' (counts if given and
    there is more than one region)."""
    regions = sorted(set(regions))
    if set(regions) == set(cfg.REGIONS):
        return 'all regions'
    if len(regions) == 1:
        return f'region {regions[0]}'
    return 'regions ' + ', '.join(f'{r} ({counts[r]:,})' if counts else r for r in regions)


def _value_label(file, columns):
    cols = _and(f'`{c}`' for c in columns)
    return cols if file == 'attributes.csv' else f'{cols} in `{file}`'


def affects(changes, bulk):
    """One sentence: what a patch touched in this build, from its logged changes.

    'Affects: the G product, regions 03 (1), 08 (95): 96 values (`glac_name`).'
    'Affects: the G, C and I products, all regions.' (bulk changes only)
    """
    parts = []
    ch = changes.drop_duplicates(['product', 'region', 'file', 'key', 'column'])
    for is_geom, g in ch.groupby(ch['file'] == 'geometry', sort=False):
        counts = g['region'].value_counts().to_dict()
        where = f'{_products(g["product"])}, {_regions(list(counts), counts)}'
        n = len(g)
        if is_geom:
            parts.append(f'{where}: {n:,} geometr{"y" if n == 1 else "ies"}')
        else:
            labels = [_value_label(f, sorted(set(gf['column']))) for f, gf in g.groupby('file')]
            parts.append(f'{where}: {n:,} value{"" if n == 1 else "s"} ({"; ".join(labels)})')
    vb = bulk.loc[bulk['description'].str.match(Build.VALUE_CHANGE)] if len(bulk) else bulk
    if len(vb):
        cols = sorted({Build.VALUE_CHANGE.match(d).group(1) for d in vb['description']})
        counts = vb.groupby('region')['n'].sum().to_dict()
        n = int(vb['n'].sum())
        parts.append(f'{_products(vb["product"])}, {_regions(list(counts), counts)}: {n:,} '
                     f'value{"" if n == 1 else "s"} ({_and(f"`{c}`" for c in cols)}), not listed one by one')
    if not parts:
        parts.append(f'{_products(bulk["product"])}, {_regions(bulk["region"])}')
    return 'Affects: ' + '; '.join(parts) + '.'


def entries(root):
    """The entries of a build, in the order of SECTIONS then of PATCHES."""
    b = Build.open(root)
    changes, bulk = b.load_changes(), b.load_bulk()
    out = []
    for p in patches_mod.PATCHES:  # read at call time (tests replace the list)
        n = patches_mod.name(p)
        ch, bk = changes.loc[changes['patch'] == n], bulk.loc[bulk['patch'] == n]
        if ch.empty and bk.empty:
            continue
        listed = '' if ch.empty else f' Each value is listed in {CSV_LINK}.'
        out.append({'issue': p.ISSUE, 'section': p.SECTION, 'title': p.TITLE, 'text': p.CHANGELOG,
                    'affects': f'{affects(ch, bk)}{listed} Patch `{n}`.'})
    for o in OTHER:
        if o['applies'](b):
            out.append({'issue': o['ISSUE'], 'section': o['SECTION'], 'title': o['TITLE'],
                        'text': o['CHANGELOG'], 'affects': ''})
    order = list(SECTIONS)
    return sorted(out, key=lambda e: order.index(e['section']))  # stable: PATCHES order within


def _heading(e):
    link = issue_link(e['issue'])
    return e['title'] + (f' ({link})' if link else '')


def render_changes(root):
    """The text of RGI2000-v7.1-changes.md."""
    blocks = []
    es = entries(root)
    for key, title in SECTIONS.items():
        sec = [e for e in es if e['section'] == key]
        if not sec:
            continue
        blocks.append(f'## {title}')
        for e in sec:
            blocks.append(f'### {_heading(e)}')
            blocks.append(' '.join(e['text'].split()))
            if e['affects']:
                blocks.append(e['affects'])
    body = '\n\n'.join(blocks)
    return cfg.CHANGES_TEMPLATE.read_text(encoding='utf-8').replace('{{changes}}', body)


def render_release_readme(root):
    """The text of the README at the top of the release, with the list of changes."""
    summary = '\n'.join(f'- {_heading(e)}' for e in entries(root))
    return cfg.README_RELEASE_TEMPLATE.read_text(encoding='utf-8').replace('{{summary}}', summary)
