"""Step 4: compare the 7.1 release with 7.0. Every difference must be in the change log.

The check reads 7.0 from the input zips and 7.1 from the release zips, not
from the working copy. The D1 renaming (7.0 -> 7.1 in ids and metadata) is
applied to 7.0 here, independently of the patch code, before comparing.

Status of a result row:
    OK       same as 7.0
    CHANGED  differs from 7.0, and the change log explains every difference
    FAIL     a difference not in the change log, a logged change not in the
             output, or an inconsistent file
"""
import io
import json
import re
import struct
import zipfile

import numpy as np
import pandas as pd
import pyogrio
import shapely

from . import config as cfg
from . import hypsometry
from . import tables
from .build import Build
from .write import (global_attributes_zip, global_links_zip, global_zip, region_hypsometry_path, region_zip,
                    regions_zip)

# Side CSVs compared value by value when they differ, with their key column
KEYED_SIDE_CSV = {'submission_info.csv': 'subm_id', 'hypsometry.csv': 'rgi_id'}


def normalize_70(name, data):
    """7.0 bytes as they should be after D1."""
    data = data.replace(f'{cfg.PREFIX_IN}-'.encode(), f'{cfg.PREFIX_OUT}-'.encode())
    if name.endswith('metadata.json'):
        data = data.replace(f'RGI {cfg.VERSION_IN}'.encode(), f'RGI {cfg.VERSION_OUT}'.encode())
    return data


# A bulk entry "type of <column>: ..." (file attributes.csv) says that a patch changed how a
# column is written (1.0 -> 1) without changing its values
TYPE_CHANGE = re.compile(r'type of (\w+): ')


def _same_number(a, b):
    try:
        return float(a) == float(b)
    except ValueError:
        return False


def split_type_changes(diffs, bulk):
    """Split cell differences of attributes.csv into those explained by a type change
    (column logged with "type of <column>:", same numeric value) and the rest."""
    entries = bulk.loc[(bulk['file'] == 'attributes.csv') & bulk['description'].str.match(TYPE_CHANGE)]
    cols = {TYPE_CHANGE.match(d).group(1) for d in entries['description']}
    typed, rest = [], []
    for d in diffs:
        (typed if d[1] in cols and _same_number(d[2], d[3]) else rest).append(d)
    return typed, rest, entries


# A bulk entry "values of <column> <old> -> <new>: ..." (file attributes.csv, n = number of
# values) says that a patch changed n values of a column from <old> to <new> without listing
# them (e.g. term_type from a published dataset, T#53). <old> is the 7.0 value and <new> the
# 7.1 value, as the check compares them. The check accepts exactly n such differences per entry.
VALUE_CHANGE = Build.VALUE_CHANGE


def split_value_changes(diffs, bulk):
    """Split cell differences of attributes.csv into those of a "values of" bulk entry and the
    rest. Returns (explained, rest, entries, {(column, old, new): (found, logged)})."""
    entries = bulk.loc[(bulk['file'] == 'attributes.csv') & bulk['description'].str.match(VALUE_CHANGE)]
    logged = {}
    for d, n in zip(entries['description'], entries['n']):
        k = VALUE_CHANGE.match(d).groups()
        logged[k] = logged.get(k, 0) + int(n)
    found = dict.fromkeys(logged, 0)
    explained, rest = [], []
    for d in diffs:
        k = (d[1], str(d[2]), str(d[3]))
        if k in logged:
            found[k] += 1
            explained.append(d)
        else:
            rest.append(d)
    return explained, rest, entries, {k: (found[k], logged[k]) for k in logged}


# A bulk entry "new column <column>: ..." (file attributes.csv, n = number of rows) says that a
# patch added a column. The check then accepts the column in the CSV, its .dbf field and its
# entry in attributes_metadata.json, and compares the other columns with 7.0.
# One entry can name several columns: "new columns zmin_m, zmax_m: ...".
NEW_COLUMN = re.compile(r'new columns? ([\w, ]+): ')


def new_columns(bulk):
    """{column: n} of the columns added by patches, from their bulk entries."""
    e = bulk.loc[(bulk['file'] == 'attributes.csv') & bulk['description'].str.match(NEW_COLUMN)]
    return {c.strip(): int(n) for d, n in zip(e['description'], e['n'])
            for c in NEW_COLUMN.match(d).group(1).split(',')}


def new_files(bulk, product):
    """Side files of cfg.NEW_SIDE_FILES created by patches (bulk entry "new file: ...")."""
    e = bulk.loc[bulk['description'].str.startswith('new file')]
    return [n for n in cfg.NEW_SIDE_FILES[product] if n in set(e['file'])]


def cell_diffs(a, b, key):
    """[(key, column, old, new)] between two tables read as text (tables.read_csv_text).

    Comparing text, not numbers, means that a change in how a value is
    written (1.0 -> 1) is a difference too, and must be logged.
    """
    if list(a[key]) != list(b[key]):
        raise ValueError(f'the {key} values differ or are in another order')
    out = []
    for c in a.columns:
        x, y = a[c].to_numpy(), b[c].to_numpy()
        for i in np.flatnonzero(x != y):
            out.append((a[key].iloc[i], c, x[i], y[i]))
    return out


def explain(diffs, changes, file):
    """Match differences with logged changes of one file.

    Returns (n explained, unexplained differences, logged changes not found)."""
    logged = {}
    for r in changes.loc[changes['file'] == file].itertuples():
        k = (r.key, r.column)
        if k in logged:
            logged[k][1] = r.new  # chained changes: first old, last new
        else:
            logged[k] = [r.old, r.new]
    seen, unexplained = set(), []
    for key, col, old, new in diffs:
        k = (key, col)
        if k in logged and str(old) == logged[k][0] and str(new) == logged[k][1]:
            seen.add(k)
        else:
            unexplained.append((key, col, old, new))
    return len(seen), unexplained, [k for k in logged if k not in seen]


def check_region(root, product, reg):
    b = Build.open(root)
    changes = b.load_changes()
    changes = changes.loc[(changes['product'] == product) & (changes['region'] == reg)]
    bulk = b.load_bulk()
    bulk = bulk.loc[(bulk['product'] == product) & (bulk['region'] == reg)]

    zp70, zp71 = cfg.input_zip(product, reg, b.input_dir), region_zip(b, product, reg)
    s70, s71 = cfg.stem(cfg.PREFIX_IN, product, reg), cfg.stem(cfg.PREFIX_OUT, product, reg)
    z70, z71 = zipfile.ZipFile(zp70), zipfile.ZipFile(zp71)
    rows, n_explained = [], 0

    def add(item, status, detail=''):
        rows.append({'product': product, 'region': reg, 'item': item, 'status': status, 'detail': detail})

    def add_explained(item, diffs, file):
        nonlocal n_explained
        n, unexplained, missing = explain(diffs, changes, file)
        n_explained += n
        if unexplained or missing:
            add(item, 'FAIL', f'{len(unexplained)} differences not in the log, e.g. {unexplained[:3]}; '
                              f'{len(missing)} logged changes not found, e.g. {missing[:3]}')
        elif n:
            patches = sorted(set(changes.loc[changes['file'] == file, 'patch']))
            add(item, 'CHANGED', f'{n} values, by {", ".join(patches)}')
        else:
            add(item, 'OK')

    def bulk_note(file):
        d = bulk.loc[bulk['file'] == file]
        return '; '.join(f'{r.patch}: {r.description} ({r.n})' for r in d.itertuples())

    new = new_columns(bulk)

    # 1. Members of the zip
    junk = [n for n in z70.namelist() if n.startswith(cfg.SKIP_PREFIXES) and not n.endswith('/')]
    readme_note = bulk_note('README')
    readme = cfg.readme_name(s71, prefixed=bool(readme_note))
    new_side = new_files(bulk, product)
    expected = ({n.replace(s70, s71) for n in z70.namelist() if not cfg.skip_member(n)} | {readme}
                | {f'{s71}-{n}' for n in new_side})
    got = set(z71.namelist())
    notes = ([f'not copied: {junk} (T#42)'] if junk else []) + ([readme_note] if readme_note else [])
    if expected != got:
        add('zip members', 'FAIL', f'missing {sorted(expected - got)}, extra {sorted(got - expected)}')
    else:
        add('zip members', 'CHANGED' if notes else 'OK', '; '.join(notes + [f'{readme} rewritten']))

    # 2. Shapefile
    sh70 = pyogrio.read_dataframe(f'/vsizip/{zp70}/{s70}.shp')
    sh71 = pyogrio.read_dataframe(f'/vsizip/{zp71}/{s71}.shp')
    g70, g71 = sh70.geometry.to_numpy(), sh71.geometry.to_numpy()
    z_70, z_71 = bool(shapely.has_z(g70).any()), bool(shapely.has_z(g71).any())
    geom_note = bulk_note('geometry')
    if len(g70) != len(g71):
        add('geometry', 'FAIL', f'{len(g70)} features in 7.0, {len(g71)} in 7.1')
    else:
        # Dropping z needs a bulk entry; any 2D change needs one logged change per feature
        dim = 3 if (z_70 and z_71) else 2
        differ = shapely.to_wkb(g70, output_dimension=dim) != shapely.to_wkb(g71, output_dimension=dim)
        keys = set(sh71['rgi_id'].to_numpy()[differ])
        logged = set(changes.loc[changes['file'] == 'geometry', 'key'])
        n_explained += len(keys & logged)
        problems = []
        if z_70 != z_71 and not (z_70 and 'z dropped' in geom_note):
            problems.append(f'z: {z_70} -> {z_71}, not in the log')
        if keys != logged:
            problems.append(f'{len(keys - logged)} geometries differ without a logged change, '
                            f'{len(logged - keys)} logged changes not found')
        if problems:
            add('geometry', 'FAIL', '; '.join(problems))
        elif keys or z_70 != z_71:
            add('geometry', 'CHANGED', '; '.join(x for x in [geom_note, f'{len(keys)} features changed' if keys else ''] if x))
        else:
            add('geometry', 'OK')
    for ext in ('prj', 'cpg'):
        same = z70.read(f'{s70}.{ext}') == z71.read(f'{s71}.{ext}')
        note = bulk_note(ext)
        add(f'.{ext}', 'OK' if same else ('CHANGED' if note else 'FAIL'), '' if same else note)
    f70, f71 = tables.dbf_fields(z70.read(f'{s70}.dbf')), tables.dbf_fields(z71.read(f'{s71}.dbf'))
    note = bulk_note('dbf')
    added = [f for f in f71 if f[0] in new]
    if f70 == f71:
        add('.dbf fields', 'OK')
    elif [f for f in f71 if f[0] not in new] == f70 and len(added) == len(new):
        add('.dbf fields', 'CHANGED', f'new fields {added}')
    else:
        add('.dbf fields', 'CHANGED' if note else 'FAIL', f'{note} {sorted(set(f70) ^ set(f71))}')

    # 3. Attribute table: 7.1 CSV vs 7.1 shapefile, then 7.1 CSV vs 7.0 CSV
    meta71 = json.loads(z71.read(f'{s71}-attributes_metadata.json'))
    try:
        with z71.open(f'{s71}-attributes.csv') as f:
            a71 = tables.read_attributes_csv(f, tables.dbf_kinds(z71.read(f'{s71}.dbf')))
        if list(a71.columns) != list(tables.schema(meta71)):
            raise ValueError('columns differ from attributes_metadata.json')
        d = tables.compare_columns(sh71.drop(columns='geometry'), a71)
        add('shapefile = CSV (7.1)', 'FAIL' if d else 'OK', str(d) if d else '')
    except ValueError as e:
        add('shapefile = CSV (7.1)', 'FAIL', str(e))
    t70 = tables.read_csv_text(io.BytesIO(normalize_70('attributes.csv', z70.read(f'{s70}-attributes.csv'))))
    with z71.open(f'{s71}-attributes.csv') as f:
        t71 = tables.read_csv_text(f)
    if [c for c in t71.columns if c not in new] != list(t70.columns) or not set(new) <= set(t71.columns):
        add('attributes.csv', 'FAIL', f'columns differ: {list(t70.columns)} vs {list(t71.columns)}'
                                      + (f' (new: {list(new)})' if new else ''))
    else:
        if new:
            bad = {c: n for c, n in new.items() if n != len(t71)}
            empty = {c: int((t71[c] == '').sum()) for c in new}
            add('attributes.csv (new columns)', 'FAIL' if bad else 'CHANGED',
                (f'logged rows {bad} differ from the {len(t71)} rows; ' if bad else '')
                + '; '.join(f'{r.patch}: {r.description} ({r.n})' for r in bulk.itertuples()
                            if r.file == 'attributes.csv' and NEW_COLUMN.match(r.description))
                + f'; empty values: {empty}')
            t71 = t71[list(t70.columns)]
        typed, diffs, entries = split_type_changes(cell_diffs(t70, t71, 'rgi_id'), bulk)
        if len(entries):
            n_logged = int(entries['n'].sum())
            ok = len(typed) == n_logged
            add('attributes.csv (types)', 'CHANGED' if ok else 'FAIL',
                f'{len(typed)} values written with another type, same value; logged: '
                + '; '.join(f'{r.patch}: {r.description} ({r.n})' for r in entries.itertuples()))
        valued, diffs, ventries, counts = split_value_changes(diffs, bulk)
        if len(ventries):
            bad = {f'{c} {a} -> {b}': v for (c, a, b), v in counts.items() if v[0] != v[1]}
            add('attributes.csv (bulk values)', 'FAIL' if bad else 'CHANGED',
                (f'found/logged differ: {bad}; ' if bad else '') + f'{len(valued)} values; '
                + '; '.join(f'{r.patch}: {r.description} ({r.n})' for r in ventries.itertuples()))
        add_explained('attributes.csv', diffs, 'attributes.csv')

    # 4. Side files
    for name in cfg.SIDE_FILES[product]:
        d70 = normalize_70(name, z70.read(f'{s70}-{name}'))
        d71 = z71.read(f'{s71}-{name}')
        note = bulk_note(name)
        if d70 == d71:
            add(name, 'OK', note)
        elif name in KEYED_SIDE_CSV:
            key = KEYED_SIDE_CSV[name]
            t70, t71 = tables.read_csv_text(io.BytesIO(d70)), tables.read_csv_text(io.BytesIO(d71))
            if list(t70.columns) != list(t71.columns):
                add(name, 'FAIL', f'columns differ: {list(t70.columns)} vs {list(t71.columns)}')
            else:
                add_explained(name, cell_diffs(t70, t71, key), name)
        elif name == 'attributes_metadata.json' and new:
            m70, m71 = json.loads(d70), json.loads(d71)
            rest = [(k, v) for k, v in m71.items() if k not in new]
            ok = rest == list(m70.items()) and set(new) <= set(m71)
            add(name, 'CHANGED' if ok else 'FAIL',
                f'new entries {list(new)}' if ok else f'differs from 7.0 beyond the new entries {list(new)}')
        elif any(bulk.loc[bulk['file'] == name, 'description'].str.startswith('replaced')):
            add(name, 'CHANGED', note)
        else:
            add(name, 'FAIL', 'bytes differ and the log does not say the file was replaced')
    for name in new_side:  # in the zip (checked with the zip members), nothing to compare with
        add(name, 'CHANGED', bulk_note(name))

    return rows, n_explained


def check_globals(root):
    """Global files against the regional zips of the build, regions zip against 7.0."""
    b = Build.open(root)
    prefixed = bool((b.load_bulk()['file'] == 'README').any())
    rows = []

    def add(product, item, status, detail=''):
        rows.append({'product': product, 'region': 'global', 'item': item, 'status': status, 'detail': detail})

    for product in b.products:
        gstem = f'{cfg.PREFIX_OUT}-{product}-global'
        regional = {region_zip(b, product, r).name: region_zip(b, product, r) for r in b.regions}
        with zipfile.ZipFile(global_zip(b, product)) as z:
            expected = set(regional) | {cfg.readme_name(gstem, prefixed)}
            if set(z.namelist()) != expected:
                add(product, 'global zip', 'FAIL', f'members {sorted(z.namelist())}, expected {sorted(expected)}')
            else:
                bad = [n for n, p in regional.items() if z.read(n) != p.read_bytes()]
                add(product, 'global zip', 'FAIL' if bad else 'OK',
                    f'differ from regional_files: {bad}' if bad else '')

        # global CSVs = regional CSVs one after the other, header once
        def global_csv_ok(suffix, zip_path):
            parts = []
            for r in b.regions:
                stem = cfg.stem(cfg.PREFIX_OUT, product, r)
                with zipfile.ZipFile(region_zip(b, product, r)) as z:
                    parts.append(z.read(f'{stem}-{suffix}'))
            expected = parts[0] + b''.join(p.split(b'\n', 1)[1] for p in parts[1:])
            name = zip_path.name.removesuffix('.zip')
            with zipfile.ZipFile(zip_path) as z:
                return z.namelist() == [name] and z.read(name) == expected

        ok = global_csv_ok('attributes.csv', global_attributes_zip(b, product))
        add(product, 'global attributes CSV', 'OK' if ok else 'FAIL',
            '' if ok else 'not the concatenation of the regional CSVs')
        if product == 'G':
            # the global RGI6 links file (T#41) exists if and only if the format says so
            want, has = b.read_format().get('global_rgi6_links', False), global_links_zip(b).exists()
            if want != has:
                add(product, 'global RGI6 links CSV', 'FAIL', f'expected: {want}, found: {has}')
            elif has:
                ok = global_csv_ok('rgi6_links.csv', global_links_zip(b))
                add(product, 'global RGI6 links CSV', 'CHANGED' if ok else 'FAIL',
                    'new file' if ok else 'not the concatenation of the regional files')

        # region-wide hypsometry (T#56): recomputed from the regional zips; each region's
        # total must be the area of its glaciers
        paths = {lv: region_hypsometry_path(b, product, lv) for lv in hypsometry.LEVELS}
        want = b.read_format().get('region_hypsometry', False) and product in hypsometry.PRODUCTS
        has = [p.exists() for p in paths.values()]
        if any(has) != want or all(has) != want:
            add(product, 'region-wide hypsometry', 'FAIL', f'expected: {want}, found: {has}')
        elif want:
            zips = [zipfile.ZipFile(region_zip(b, product, r)) for r in b.regions]
            parts = hypsometry.read_parts_from_zips(
                [(z, cfg.stem(cfg.PREFIX_OUT, product, r)) for z, r in zip(zips, b.regions)])
            expected = hypsometry.region_hypsometry(parts)
            area = pd.concat([a.assign(area_km2=h['area_km2'].to_numpy()) for a, h in parts])
            for lv, p in paths.items():
                df = pd.read_csv(p, index_col=0, dtype=float)
                total = area.groupby(hypsometry.LEVELS[lv])['area_km2'].sum()
                ok = (p.read_bytes() == hypsometry.to_csv_bytes(expected[lv])
                      and list(df.columns) == list(total.index)
                      and np.allclose(df.sum().to_numpy(), total.to_numpy(), rtol=1e-9, atol=1e-6))
                add(product, f'region-wide hypsometry {lv}', 'CHANGED' if ok else 'FAIL',
                    f'new file, {df.shape[1]} regions, {df.shape[0]} bands' if ok
                    else 'differs from the regional files, or a region total is not its area')

        readme = region_zip(b, product, b.regions[0]).parent / 'README.md'
        add(product, 'product folder README', 'OK' if readme.exists() else 'FAIL')

    # regions zip: 7.0 content, 7.1 names
    with zipfile.ZipFile(cfg.regions_zip(b.input_dir)) as z70, zipfile.ZipFile(regions_zip(b)) as z71:
        rstem = f'{cfg.PREFIX_OUT}-regions'
        mapping = {}
        for n in z70.namelist():
            if n.startswith(cfg.SKIP_PREFIXES):
                continue
            mapping[n] = (cfg.readme_name(rstem, prefixed) if n == 'README.md'
                          else n.replace(f'{cfg.PREFIX_IN}-', f'{cfg.PREFIX_OUT}-'))
        if set(z71.namelist()) != set(mapping.values()):
            add('-', 'regions zip', 'FAIL', f'members {sorted(z71.namelist())}, expected {sorted(mapping.values())}')
        else:
            bad = [n for n, m in mapping.items() if z70.read(n) != z71.read(m)]
            add('-', 'regions zip', 'FAIL' if bad else ('CHANGED' if prefixed else 'OK'),
                f'content differs: {bad}' if bad else 'content as 7.0, file names 7.1')

    # release README and change log: every patch that changed something has an entry
    # (found by its patch name, which the entry ends with)
    readme, md = b.release / 'README.md', b.release / cfg.CHANGES_NAME
    ok = readme.exists() and cfg.CHANGES_NAME in readme.read_text(encoding='utf-8')
    add('-', 'release README', 'OK' if ok else 'FAIL', '' if ok else f'missing, or no link to {cfg.CHANGES_NAME}')
    logged = sorted(set(b.load_changes()['patch']) | set(b.load_bulk()['patch']))
    missing = [p for p in logged if f'`{p}`' not in md.read_text(encoding='utf-8')] if md.exists() else logged
    add('-', 'release change log', 'FAIL' if missing or not md.exists() else 'OK',
        f'no entry for {missing}' if missing else f'{len(logged)} patches')
    # the shipped CSV is the change log that explained the differences above (D5)
    csv = b.release / 'global_files' / cfg.CHANGES_CSV_NAME
    ok = csv.exists() and csv.read_bytes() == (b.report / 'changes.csv').read_bytes()
    add('-', 'release changes CSV', 'OK' if ok else 'FAIL', '' if ok else 'missing or not report/changes.csv')
    return rows


def summarize(rows, n_explained, n_logged):
    df = pd.DataFrame(rows)
    if n_explained != n_logged:
        extra = {'product': '*', 'region': '*', 'item': 'change log', 'status': 'FAIL',
                 'detail': f'{n_logged} changes logged, {n_explained} found in the output'}
        df = pd.concat([df, pd.DataFrame([extra])], ignore_index=True)
    return df
