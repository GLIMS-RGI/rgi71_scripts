"""Tests of the workflow on small regions: 04 and 06 (T#59, T#41, aspect_sec, 9 names
ending with a comma in 04), and 03, 11, 18 for G and C (T#66 names, T#48, T#44, T#54, T#56).

Run from the repository root, with a temporary folder in the session scratchpad
(not /tmp or the project), e.g.:
    python -m pytest --basetemp=<scratchpad>/pytest
"""
import io
import json
import types
import zipfile

import pandas as pd
import pytest

from rgi71 import config as cfg
from rgi71 import patches as patches_mod
from rgi71 import tables
from rgi71.__main__ import main
from rgi71.build import Build
from rgi71.corrections import CorrectionError, apply_attribute_table, apply_side_table
from rgi71.inputs import InputError, check_inputs
from rgi71.write import region_zip

pytestmark = pytest.mark.skipif(not cfg.INPUT_DIR.exists(), reason='RGI 7.0 input not available')


@pytest.fixture(scope='module')
def build(tmp_path_factory):
    out = tmp_path_factory.mktemp('builds') / 'b'
    assert main(['build', '--out', str(out), '--regions', '04', '06', '--processes', '4']) == 0
    return Build.open(out)


@pytest.fixture(scope='module')
def build2(tmp_path_factory):
    # garbled names in G-03 (1) and G-11 (145), an invalid C outline in C-18
    out = tmp_path_factory.mktemp('builds') / 'b2'
    assert main(['build', '--out', str(out), '--regions', '03', '11', '18', '--products', 'G', 'C',
                 '--processes', '4']) == 0
    return Build.open(out)


def test_check_passes(build):
    check = pd.read_csv(build.report / 'check.csv', dtype=str, keep_default_na=False)
    assert (check['status'] != 'FAIL').all()
    # the value tables that changed in 04 and 06: T#59, T#41 and the names of 04 (T#66)
    files = ['attributes.csv'] + [n for v in cfg.SIDE_FILES.values() for n in v]
    changed = check.loc[(check['status'] == 'CHANGED') & check['item'].isin(files)]
    assert sorted(changed[['product', 'region', 'item']].values.tolist()) == [
        ['C', '04', 'attributes_metadata.json'], ['C', '04', 'hypsometry.csv'],  # T#44, T#54
        ['C', '06', 'attributes_metadata.json'], ['C', '06', 'hypsometry.csv'],
        ['G', '04', 'attributes.csv'], ['G', '04', 'attributes_metadata.json'],  # T#53 (lake_cat)
        ['G', '04', 'rgi6_links.csv'], ['G', '04', 'submission_info.csv'],
        ['G', '06', 'attributes_metadata.json'], ['G', '06', 'rgi6_links.csv']]
    new = check.loc[check['item'] == 'attributes.csv (new columns)']
    assert sorted(new[['product', 'region', 'status']].values.tolist()) == [
        ['C', '04', 'CHANGED'], ['C', '06', 'CHANGED'], ['G', '04', 'CHANGED'], ['G', '06', 'CHANGED']]
    bulk_values = check.loc[check['item'] == 'attributes.csv (bulk values)']  # T#53 term_type
    assert sorted(bulk_values[['product', 'region', 'status']].values.tolist()) == [['G', '04', 'CHANGED'], ['G', '06', 'CHANGED']]
    # aspect_sec written as int: a type change, values unchanged
    types = check.loc[check['item'] == 'attributes.csv (types)']
    assert types[['product', 'region', 'status']].values.tolist() == [['G', '04', 'CHANGED']]


def _shp(build, product, reg):
    stem = cfg.stem(cfg.PREFIX_OUT, product, reg)
    return f'/vsizip/{region_zip(build, product, reg)}/{stem}.shp'


def test_format(build):
    import pyogrio
    for product in cfg.PRODUCTS:
        stem = cfg.stem(cfg.PREFIX_OUT, product, '06')
        info = pyogrio.read_info(_shp(build, product, '06'))
        assert info['geometry_type'] in ('Polygon', 'LineString')  # T#43: no Z
        with zipfile.ZipFile(region_zip(build, product, '06')) as z:
            assert z.read(f'{stem}.cpg') == b'UTF-8'
            readmes = [n for n in z.namelist() if 'README' in n]
            assert readmes == [f'{stem}-README.md']  # T#49


def test_global_files(build):
    from rgi71.write import global_attributes_zip, global_zip, regions_zip
    for product in cfg.PRODUCTS:
        with zipfile.ZipFile(global_zip(build, product)) as z:
            assert sorted(z.namelist()) == sorted(
                [region_zip(build, product, r).name for r in ('04', '06')]
                + [f'{cfg.PREFIX_OUT}-{product}-global-README.md'])
        with zipfile.ZipFile(global_attributes_zip(build, product)) as z:
            df = pd.read_csv(z.open(z.namelist()[0]), dtype=str)
        if 'o1region' in df:  # I and L have no region column
            assert set(df['o1region']) == {'04', '06'}
        assert df['rgi_id'].is_unique
    with zipfile.ZipFile(regions_zip(build)) as z:
        assert all(n.startswith(f'{cfg.PREFIX_OUT}-') for n in z.namelist())
        assert f'{cfg.PREFIX_OUT}-regions-README.md' in z.namelist()
    assert (build.release / 'README.md').exists()


def test_changelog(build):
    md = (build.release / cfg.CHANGES_NAME).read_text(encoding='utf-8')
    readme = (build.release / 'README.md').read_text(encoding='utf-8')
    assert '{{' not in md and '{{' not in readme
    assert f']({cfg.CHANGES_NAME})' in readme
    logged = set(build.load_changes()['patch']) | set(build.load_bulk()['patch'])
    # nothing to repair in 04 and 06 for these (t052: region 19 only, t064: 17 only)
    assert logged == {patches_mod.name(p) for p in patches_mod.PATCHES} - {'t066_names_encoding', 't048_valid_c', 't052_term_type_19', 't064_primeclass_17'}
    for p in patches_mod.PATCHES:
        n = patches_mod.name(p)
        assert (f'### {p.TITLE}' in md) == (n in logged)
        assert (f'Patch `{n}`.' in md) == (n in logged)
        assert (p.TITLE in readme) == (n in logged)
    assert 'region 04: 1 value (`analysts` in `submission_info.csv`). Each value is listed in' in md
    assert '#42' not in md  # no checkpoint files in 04 and 06
    # D5: the values changed one by one are shipped, and only the patches with values link to them
    csv = pd.read_csv(build.release / 'global_files' / cfg.CHANGES_CSV_NAME, dtype=str)
    assert csv.loc[csv['issue'] == 'T#59', ['region', 'key', 'column']].values.tolist() == [['04', '589', 'analysts']]
    names = csv.loc[csv['issue'] == 'T#66']
    assert len(names) == 9 and set(names['region']) == {'04'} and set(names['column']) == {'glac_name'}
    assert len(csv) == 10
    assert md.count(f'(global_files/{cfg.CHANGES_CSV_NAME})') == 2  # the T#59 and T#66 names entries
    assert f'(global_files/{cfg.CHANGES_CSV_NAME})' in readme


def test_every_patch_has_a_changelog_entry():
    from rgi71.changelog import SECTIONS
    titles = [p.TITLE for p in patches_mod.PATCHES]
    assert len(set(titles)) == len(titles)
    for p in patches_mod.PATCHES:
        assert p.SECTION in SECTIONS, patches_mod.name(p)
        assert len(p.CHANGELOG.split()) >= 10, patches_mod.name(p)


def test_affects_sentence():
    from rgi71.build import BULK_COLUMNS, CHANGE_COLUMNS
    from rgi71.changelog import affects
    no_bulk, no_changes = pd.DataFrame(columns=BULK_COLUMNS), pd.DataFrame(columns=CHANGE_COLUMNS)
    ch = pd.DataFrame([['p', 'x', 'G', r, 'attributes.csv', 'rgi_id', f'{r}-{i}', 'glac_name', 'a', 'b']
                       for r, n in (('08', 2), ('12', 1)) for i in range(n)], columns=CHANGE_COLUMNS)
    assert affects(ch, no_bulk) == 'Affects: the G product, regions 08 (2), 12 (1): 3 values (`glac_name`).'
    ch = pd.DataFrame([['p', 'x', 'C', '13', 'geometry', 'rgi_id', 'k', 'geometry', 'a', 'b']], columns=CHANGE_COLUMNS)
    assert affects(ch, no_bulk) == 'Affects: the C product, region 13: 1 geometry.'
    bk = pd.DataFrame([['p', 'x', p, r, 'cpg', 'd', 1] for p in 'GL' for r in cfg.REGIONS], columns=BULK_COLUMNS)
    assert affects(no_changes, bk) == 'Affects: the G and L products, all regions.'


def test_aspect_sec_int(build):
    for reg in ('04', '06'):  # float in 7.0 in 04, int in 06
        stem = cfg.stem(cfg.PREFIX_OUT, 'G', reg)
        with zipfile.ZipFile(region_zip(build, 'G', reg)) as z:
            t = tables.read_csv_text(z.open(f'{stem}-attributes.csv'))
            fields = {f[0]: f[1:] for f in tables.dbf_fields(z.read(f'{stem}.dbf'))}
        assert t['aspect_sec'].str.fullmatch(r'[0-9]+').all()
        assert fields['aspect_sec'] == ('N', 18, 0)


def test_t041_links(build):
    from rgi71.patches.t041_rgi6_links import HEADER
    from rgi71.write import global_links_zip
    n = {}
    for reg in ('04', '06'):
        stem = cfg.stem(cfg.PREFIX_OUT, 'G', reg)
        with zipfile.ZipFile(region_zip(build, 'G', reg)) as z:
            data = z.read(f'{stem}-rgi6_links.csv')
        assert data.split(b'\n', 1)[0] == HEADER  # corrected format: no index, region columns
        df = pd.read_csv(io.BytesIO(data), dtype=str)
        assert df['rgi7_id'].str.startswith(f'{cfg.PREFIX_OUT}-G-{reg}-').all()
        assert (df['rgi7_reg'] == reg).all()
        n[reg] = len(df)
    assert n['06'] == 582  # 10 in 7.0
    with zipfile.ZipFile(global_links_zip(build)) as z:
        g = pd.read_csv(z.open(z.namelist()[0]), dtype=str)
    assert len(g) == n['04'] + n['06']


def test_repair_names():
    from rgi71.patches.t066_names_encoding import repair
    assert repair('Mont V\x82lan-W') == ('Mont Vélan-W', 'cp437')
    assert repair('L\x99TSCHENGLETSCHER') == ('LÖTSCHENGLETSCHER', 'cp437')
    assert repair('BessedÃ¸rbreen') == ('Bessedørbreen', 'utf8')
    assert repair('14Ð°') == ('14а', 'utf8')
    for name in ['Mont Vélan', 'Gl. R?o Blanco', '14а', 'Plain', '']:
        assert repair(name) == (name, None)
    with pytest.raises(ValueError, match='ambiguous'):
        repair('V\x82lan \xe9')  # a C1 character and a Latin-1 letter


def test_check_passes_2(build2):
    check = pd.read_csv(build2.report / 'check.csv', dtype=str, keep_default_na=False)
    assert (check['status'] != 'FAIL').all()


def test_t066_names(build2):
    import pyogrio
    ch = build2.load_changes()
    names = ch.loc[ch['patch'] == 't066_names_encoding']
    assert names.groupby('region').size().to_dict() == {'03': 1, '11': 145}
    assert set(names['column']) == {'glac_name'}
    shp = pyogrio.read_dataframe(_shp(build2, 'G', '11'), columns=['glac_name'], read_geometry=False)
    assert 'Mont Vélan-W' in set(shp['glac_name'])
    assert not shp['glac_name'].str.contains('[\x80-\x9f]', na=False).any()
    md = (build2.release / cfg.CHANGES_NAME).read_text(encoding='utf-8')
    assert 'regions 03 (1), 11 (145): 146 values (`glac_name`)' in md


def test_clean_names():
    from rgi71.patches.t066_names_cleanup import clean
    assert clean('Alexander Island,') == ('Alexander Island', 'ending')
    assert clean('Austfonna, -') == ('Austfonna', 'ending')
    assert clean('NN,') == ('NN', 'ending')
    assert clean('<Null>') == ('', 'null')
    for name in ['du Col de Sirac?', 'Cima Vertana Sud Ovest / -', 'None', 'Plain', '', 'A, B']:
        assert clean(name) == (name, None)


def test_t066_names_cleanup(build2):
    import pyogrio
    ch = build2.load_changes()
    names = ch.loc[ch['patch'] == 't066_names_cleanup']
    assert names.groupby('region').size().to_dict() == {'03': 4, '11': 90}
    assert set(names['column']) == {'glac_name'}
    # the table (corrections/t066_names_cleanup.csv) and the rules
    ferpecle = names.loc[names['old'] == 'FERP?CLE GLACIER DE']
    assert ferpecle['new'].tolist() == ['FERPÈCLE GLACIER DE']
    shp = pyogrio.read_dataframe(_shp(build2, 'G', '11'), columns=['glac_name'], read_geometry=False)
    assert 'FERPÈCLE GLACIER DE' in set(shp['glac_name'])
    for reg in ('03', '11'):
        shp = pyogrio.read_dataframe(_shp(build2, 'G', reg), columns=['glac_name'], read_geometry=False)
        assert not shp['glac_name'].str.contains(r',$|, -$', na=False).any()
    md = (build2.release / cfg.CHANGES_NAME).read_text(encoding='utf-8')
    assert 'regions 03 (4), 11 (90): 94 values (`glac_name`)' in md
    assert "can't be repaired" not in md


def test_t048_valid_c(build2):
    import pyogrio
    import shapely
    ch = build2.load_changes()
    fixed = ch.loc[ch['patch'] == 't048_valid_c']
    assert fixed[['product', 'region', 'key']].values.tolist() == [['C', '18', f'{cfg.PREFIX_OUT}-C-18-01642']]
    for product in ('G', 'C'):
        for reg in ('03', '11', '18'):
            gdf = pyogrio.read_dataframe(_shp(build2, product, reg))
            assert shapely.is_valid(gdf.geometry.to_numpy()).all()


def test_area_weighted_mode():
    from rgi71.patches.t044_c_src_date import area_weighted_mode
    links = {'c1': ['g1', 'g2', 'g3'], 'c2': ['g4']}
    g = pd.DataFrame({'rgi_id': ['g1', 'g2', 'g3', 'g4'], 'src_date': ['2000', '2001', '2001', '2005'],
                      'area_km2': [3., 2., 2., 1.]})
    assert area_weighted_mode(links, g) == ({'c1': '2001', 'c2': '2005'}, 1)  # 4 km2 in 2001 > 3 in 2000
    g.loc[0, 'area_km2'] = 4.
    with pytest.raises(ValueError, match='same largest area'):
        area_weighted_mode(links, g)
    with pytest.raises(ValueError, match='same glaciers'):
        area_weighted_mode({'c1': ['g1', 'g2', 'g3']}, g)


def test_t044_c_src_date(build2):
    import pyogrio
    for reg in ('03', '11', '18'):
        stem = cfg.stem(cfg.PREFIX_OUT, 'C', reg)
        with zipfile.ZipFile(region_zip(build2, 'C', reg)) as z:
            c = tables.read_csv_text(io.BytesIO(z.read(f'{stem}-attributes.csv')))
            meta = json.loads(z.read(f'{stem}-attributes_metadata.json'))
        assert list(c.columns[:5]) == ['rgi_id', 'o1region', 'o2region', 'src_date', 'cenlon']
        assert list(meta)[:5] == list(c.columns[:5]) and meta['src_date']['datatype'] == 'str'
        assert c['src_date'].str.fullmatch(r'\d{4}-\d\d-\d\dT00:00:00').all()
        shp = pyogrio.read_dataframe(_shp(build2, 'C', reg), columns=['src_date'], read_geometry=False)
        assert shp['src_date'].tolist() == c['src_date'].tolist()
    # region 18: 4 complexes with members of two dates (checked by hand, 2026-12-14)
    src = c.set_index('rgi_id')['src_date']
    assert src[f'{cfg.PREFIX_OUT}-C-18-00288'] == '2000-04-13T00:00:00'  # 1.50 km2 vs 1.23 km2 of 2002
    assert src[f'{cfg.PREFIX_OUT}-C-18-00415'] == '2002-01-20T00:00:00'  # 38.45 km2 vs 0.63 km2 of 2000
    md = (build2.release / cfg.CHANGES_NAME).read_text(encoding='utf-8')
    assert '## New attributes' in md and 'Affects: the C product, regions 03, 11, 18. Patch `t044_c_src_date`.' in md


def test_t054_c_topography(build):
    import pyogrio
    from rgi71.patches.t054_c_topography import COLUMNS
    c_stem, g_stem = cfg.stem(cfg.PREFIX_OUT, 'C', '06'), cfg.stem(cfg.PREFIX_OUT, 'G', '06')
    with zipfile.ZipFile(region_zip(build, 'C', '06')) as z:
        c = tables.read_csv_text(io.BytesIO(z.read(f'{c_stem}-attributes.csv'))).set_index('rgi_id')
        ch = tables.read_csv_text(io.BytesIO(z.read(f'{c_stem}-hypsometry.csv'))).set_index('rgi_id')
        meta = json.loads(z.read(f'{c_stem}-attributes_metadata.json'))
    with zipfile.ZipFile(region_zip(build, 'G', '06')) as z:
        g = tables.read_csv_text(io.BytesIO(z.read(f'{g_stem}-attributes.csv'))).set_index('rgi_id')
        gh = tables.read_csv_text(io.BytesIO(z.read(f'{g_stem}-hypsometry.csv'))).set_index('rgi_id')
    assert list(c.columns) == ['o1region', 'o2region', 'src_date', 'cenlon', 'cenlat', 'utm_zone', 'area_km2'] + COLUMNS
    assert list(meta)[:-1] == ['rgi_id'] + list(c.columns) and meta['aspect_sec']['datatype'] == 'int'
    assert list(ch.columns) == list(gh.columns)  # area_km2 and the same bins as G in region 06
    assert (ch.drop(columns='area_km2').astype(int).sum(axis=1) == 1000).all()
    # C-06-00001 is one glacier, G-06-00001: the values of the glacier
    cid, gid = f'{cfg.PREFIX_OUT}-C-06-00001', f'{cfg.PREFIX_OUT}-G-06-00001'
    assert c.loc[cid, COLUMNS[:-1]].tolist() == g.loc[gid, COLUMNS[:-1]].tolist()
    assert ch.loc[cid].iloc[1:].tolist() == gh.loc[gid].iloc[1:].tolist()
    # C-06-00002 has seven glaciers: min, max and area-weighted means of its glaciers
    links = json.loads((build.wdir('C', '06') / 'CtoG_links.json').read_text())
    cid = f'{cfg.PREFIX_OUT}-C-06-00002'
    members = g.loc[links[cid], ['area_km2', 'zmin_m', 'zmax_m', 'zmean_m', 'slope_deg']].astype(float)
    assert len(members) > 1
    w = members['area_km2'] / members['area_km2'].sum()
    assert float(c.loc[cid, 'zmin_m']) == members['zmin_m'].min()
    assert float(c.loc[cid, 'zmax_m']) == members['zmax_m'].max()
    assert abs(float(c.loc[cid, 'zmean_m']) - (w * members['zmean_m']).sum()) < 1e-9
    assert abs(float(c.loc[cid, 'slope_deg']) - (w * members['slope_deg']).sum()) < 1e-9
    hyps = (gh.loc[links[cid]].iloc[:, 1:].astype(float).mul(w, axis=0)).sum()
    assert (ch.loc[cid].iloc[1:].astype(int) - hyps).abs().max() < 1
    shp = pyogrio.read_dataframe(_shp(build, 'C', '06'), columns=['dem_source'], read_geometry=False)
    assert shp['dem_source'].value_counts().to_dict() == {'RGI7G': 290}
    md = (build.release / cfg.CHANGES_NAME).read_text(encoding='utf-8')
    assert 'Affects: the C product, regions 04, 06. Patch `t054_c_topography`.' in md


def test_t054_read_aspect(tmp_path):
    from rgi71.patches.t054_c_topography import read_aspect
    head = ('rgi_id,area_km2,area_grid_km2,valid_dem_perc,grid_dx,zmin_m,zmax_m,zmed_m,zmean_m,terminus_lon,'
            'terminus_lat,slope_deg,aspect_deg,aspect_sec,dem_source,-25,25,75\n')
    f = tmp_path / 'h.csv'
    f.write_text(head + 'C-1,1.0,1.0,1.0,10.0,0.5,90.1,40.2,41.3,0,0,10.5,100.25,3.0,COPDEM30,,600.0,400.0\n')
    assert read_aspect(f).values.tolist() == [['C-1', 100.25, 3]]
    f.write_text(head + 'C-1,1.0,1.0,1.0,10.0,0.5,90.1,40.2,41.3,0,0,10.5,,3.0,COPDEM30,,600.0,400.0\n')
    with pytest.raises(ValueError, match='missing aspect'):
        read_aspect(f)


def test_t054_from_glaciers():
    import numpy as np
    from rgi71.patches.t054_c_topography import from_glaciers, round_permille
    g = pd.DataFrame({'rgi_id': ['g1', 'g2', 'g3'], 'area_km2': [1.0, 3.0, 2.0], 'zmin_m': [10.0, 60.0, 5.0],
                      'zmax_m': [90.0, 140.0, 95.0], 'zmed_m': [40.0, 110.0, 50.0], 'zmean_m': [45.0, 100.0, 48.0],
                      'slope_deg': [10.0, 20.0, 12.0], 'aspect_deg': [90.0, 180.0, 10.0], 'aspect_sec': [3.0, 5.0, 1.0],
                      'dem_source': ['COPDEM30', 'COPDEM90', 'COPDEM30']})
    gh = pd.DataFrame({'rgi_id': ['g1', 'g2', 'g3'], 'area_km2': [1.0, 3.0, 2.0], '25': [500, 0, 300],
                       '75': [500, 400, 700], '125': [0, 600, 0]})
    a, h, multi = from_glaciers({'c1': ['g1', 'g2'], 'c2': ['g3']}, g, gh)
    assert multi == ['c1'] and list(a.index) == ['c1', 'c2']
    assert a.loc['c1', ['zmin_m', 'zmax_m', 'zmean_m', 'slope_deg']].tolist() == [10.0, 140.0, 86.25, 17.5]
    assert np.isnan(a.loc['c1', 'aspect_deg']) and a['dem_source'].tolist() == ['RGI7G', 'RGI7G']
    assert h.tolist() == [[125, 425, 450], [300, 700, 0]]  # c1: (1 * g1 + 3 * g2) / 4
    assert a.loc['c1', 'zmed_m'] == 50 + 50 * (500 - 125) / 425
    assert a.loc['c2'].tolist()[:-1] == g.iloc[2, 2:-1].tolist()
    with pytest.raises(ValueError, match='same glaciers'):
        from_glaciers({'c1': ['g1', 'g2']}, g, gh)
    # the rounding of OGGM (gis.compute_hypsometry_attributes)
    rng = np.random.default_rng(0)
    x = rng.random((200, 30)) ** 4
    x = x / x.sum(axis=1, keepdims=True) * 1000
    for row, r in zip(x, round_permille(x)):
        hi, hup = np.floor(row).astype(int), np.ceil(row).astype(int)
        for i in np.argsort(hup - row):
            hi[i] = hup[i]
            if hi.sum() == 1000:
                break
        assert r.tolist() == hi.tolist()


def test_region_hypsometry():
    from rgi71.hypsometry import region_hypsometry
    # two regions with different bands: every band of the product is kept (the T#56 code
    # kept only the bands of the first region)
    a1 = pd.DataFrame({'rgi_id': ['a', 'b'], 'o1region': ['01', '01'], 'o2region': ['01-01', '01-02']})
    h1 = pd.DataFrame({'rgi_id': ['a', 'b'], 'area_km2': [2., 1.], '25': [500, 1000], '75': [500, 0]})
    a2 = pd.DataFrame({'rgi_id': ['c'], 'o1region': ['02'], 'o2region': ['02-01']})
    h2 = pd.DataFrame({'rgi_id': ['c'], 'area_km2': [4.], '175': [250], '225': [750]})
    out = region_hypsometry([(a1, h1), (a2, h2)])
    assert out['o1'].index.tolist() == [25, 75, 125, 175, 225]
    assert out['o1']['01'].tolist() == [2., 1., 0., 0., 0.] and out['o1']['02'].tolist() == [0., 0., 0., 1., 3.]
    assert list(out['o2'].columns) == ['01-01', '01-02', '02-01'] and out['o2']['01-02'].tolist() == [1., 0., 0., 0., 0.]


def test_t056_region_hypsometry(build):
    from rgi71.write import region_hypsometry_path
    for product in ('G', 'C'):
        area = pd.concat([build.read(product, r)[['o1region', 'o2region', 'area_km2']] for r in ('04', '06')])
        for level, col in (('o1', 'o1region'), ('o2', 'o2region')):
            df = pd.read_csv(region_hypsometry_path(build, product, level), index_col=0)
            total = area.groupby(col)['area_km2'].sum()
            assert list(df.columns) == list(total.index)
            assert (abs(df.sum().to_numpy() - total.to_numpy()) < 1e-6).all()
            assert (df.index.to_numpy()[1:] - df.index.to_numpy()[:-1] == 50).all() and not df.isna().any().any()
    check = pd.read_csv(build.report / 'check.csv', dtype=str)
    rows = check.loc[check['item'].str.startswith('region-wide hypsometry')]
    assert len(rows) == 4 and (rows['status'] == 'CHANGED').all()


def test_t052_term_type_19(tmp_path_factory):
    import pyogrio
    out = tmp_path_factory.mktemp('builds') / 'b19'
    assert main(['build', '--out', str(out), '--regions', '19', '--products', 'G', '--processes', '4']) == 0
    b = Build.open(out)
    check = pd.read_csv(b.report / 'check.csv', dtype=str, keep_default_na=False)
    assert (check['status'] != 'FAIL').all()
    shp = pyogrio.read_dataframe(_shp(b, 'G', '19'), columns=['term_type', 'lake_cat'], read_geometry=False)
    # lake_cat 0, 1 -> land; 2, 3 -> lake; 98 -> shelf (3); 99 -> marine (1)
    assert shp['term_type'].value_counts().to_dict() == {0: 1472, 1: 1062, 3: 186, 2: 22}
    assert shp['lake_cat'].value_counts().to_dict() == {0: 2710, 1: 10, 2: 11, 3: 11}
    assert 'term_type' not in set(pd.read_csv(b.report / 'changes.csv', dtype=str)['column'])
    md = (b.release / cfg.CHANGES_NAME).read_text(encoding='utf-8')
    assert 'Affects: the G product, region 19: 2,742 values (`term_type`), not listed one by one.' in md


def test_t053_lake_terminating(build):
    import pyogrio
    from rgi71 import lakes
    shp = pyogrio.read_dataframe(_shp(build, 'G', '06'), columns=['term_type', 'lake_cat'], read_geometry=False)
    assert shp['term_type'].value_counts().to_dict() == {0: 554, 2: 13, 1: 1}
    assert shp['lake_cat'].value_counts().to_dict() == {0: 540, 1: 14, 2: 9, 3: 5}
    # G-06-00227 is marine-terminating in 7.0 and keeps it, whatever its lake category
    with zipfile.ZipFile(region_zip(build, 'G', '06')) as z:
        stem = cfg.stem(cfg.PREFIX_OUT, 'G', '06')
        g = tables.read_csv_text(io.BytesIO(z.read(f'{stem}-attributes.csv'))).set_index('rgi_id')
        meta = json.loads(z.read(f'{stem}-attributes_metadata.json'))
    assert list(g.columns).index('lake_cat') == list(g.columns).index('term_type') + 1
    assert list(meta).index('lake_cat') == list(meta).index('term_type') + 1
    marine = g.loc[g['term_type'] == '1']
    assert len(marine) == 1
    cat = lakes.read('06', g.index)
    assert lakes.TERM_TYPE[int(cat[marine.index[0]])] == 2  # lake-terminating in the dataset
    md = (build.release / cfg.CHANGES_NAME).read_text(encoding='utf-8')
    assert 'Affects: the G product, regions 04 (' in md and '(`term_type`), not listed one by one. Patch `t053' in md


def test_unlogged_bulk_values_fail_the_check(tmp_path, monkeypatch):
    def apply(build):  # logs one more 9 -> 0 change of term_type than the data has
        build.log_bulk('G', '06', 'attributes.csv', 'values of term_type 9 -> 0: test', 1)

    rogue = types.SimpleNamespace(__name__='rogue', ISSUE='test', TITLE='rogue', SECTION='values', CHANGELOG='',
                                  apply=apply)
    monkeypatch.setattr(patches_mod, 'PATCHES', patches_mod.PATCHES + [rogue])
    out = tmp_path / 'b'
    assert main(['build', '--out', str(out), '--regions', '06', '--products', 'G']) == 1
    check = pd.read_csv(out / 'report' / 'check.csv', dtype=str)
    assert check.loc[check['status'] == 'FAIL', 'item'].tolist() == ['attributes.csv (bulk values)']


def test_t064_match():
    import geopandas as gpd
    from shapely.geometry import box
    from rgi71.patches.t064_primeclass_17 import CRS, match

    def gdf(**cols):
        return gpd.GeoDataFrame(cols, crs=CRS)
    km = 1000
    g = gdf(rgi_id=['same', 'merged', 'mixed', 'piece', 'none'],
            geometry=[box(0, 0, km, km), box(2 * km, 0, 4 * km, km), box(5 * km, 0, 7 * km, km),
                      box(8 * km, 0, 9 * km, km), box(20 * km, 0, 21 * km, km)])
    src = gdf(sid=range(7), src='CL', cls=[7.0, 6.0, 6.0, 5.0, 6.0, 5.0, None],
              geometry=[box(0, 0, km, 0.95 * km),  # same outline (IoU 0.95)
                        box(2 * km, 0, 3 * km, km), box(3 * km, 0, 4 * km, km),  # two parts, one class
                        box(5 * km, 0, 6 * km, km), box(6 * km, 0, 7 * km, km),  # two parts, two classes
                        box(8 * km, 0, 12 * km, km),  # 'piece' is a quarter of it
                        box(30 * km, 0, 31 * km, km)])
    classes, n_same, n_parts = match(g, src)
    assert classes == {'same': 7, 'merged': 6} and (n_same, n_parts) == (1, 1)
    src.loc[6, 'geometry'] = box(0, 0, km, km)  # a second outline of 'same' with another class
    with pytest.raises(ValueError, match='different classes'):
        match(g, src)


def test_t059(build):
    changes = build.load_changes()
    changes = changes.loc[changes['patch'] == 't059_analysts']
    assert len(changes) == 1
    assert changes.iloc[0]['issue'] == 'T#59'
    zp = region_zip(build, 'G', '04')
    with zipfile.ZipFile(zp) as z:
        si = pd.read_csv(z.open(f'{cfg.stem(cfg.PREFIX_OUT, "G", "04")}-submission_info.csv'))
    analysts = si.set_index('subm_id').loc[589, 'analysts'].split('; ')
    assert 'Way, Robert' in analysts
    assert analysts == sorted(analysts, key=str.lower)


def test_ids_v71(build):
    for product in cfg.PRODUCTS:
        with zipfile.ZipFile(region_zip(build, product, '06')) as z:
            stem = cfg.stem(cfg.PREFIX_OUT, product, '06')
            assert all(n.startswith(stem) or n == 'README.md' for n in z.namelist())
            df = pd.read_csv(z.open(f'{stem}-attributes.csv'), dtype=str)
            for c in ('rgi_id', 'rgi_g_id', 'rgi_g_id_1', 'rgi_g_id_2'):
                if c in df:
                    assert df[c].str.startswith('RGI2000-v7.1-').all()
            # the README says that 7.1 patches 7.0: not checked
            text = b''.join(z.read(n) for n in z.namelist() if not n.endswith('README.md'))
            assert b'v7.0' not in text and b'RGI 7.0' not in text


def test_no_checkpoints(tmp_path):
    # G-11 has an .ipynb_checkpoints folder in 7.0 (T#42)
    out = tmp_path / 'b'
    assert main(['build', '--out', str(out), '--regions', '11', '--products', 'G', '--until', 'd01_ids_v71']) == 0
    b = Build.open(out)
    with zipfile.ZipFile(region_zip(b, 'G', '11')) as z:
        assert not [n for n in z.namelist() if 'checkpoint' in n]
    md = (b.release / cfg.CHANGES_NAME).read_text(encoding='utf-8')
    assert '[#42](' in md and 'Patch `d01_ids_v71`.' in md
    assert 'Patch `t059_analysts`.' not in md  # stopped before it (--until)


def test_every_patch_is_in_issues_md():
    text = (cfg.REPO_DIR / 'ISSUES.md').read_text()
    for p in patches_mod.PATCHES:
        assert f'`{patches_mod.name(p)}`' in text, f'{patches_mod.name(p)} is not listed in ISSUES.md'


def test_refuses_existing_folder(tmp_path):
    with pytest.raises(FileExistsError):
        main(['build', '--out', str(tmp_path), '--regions', '06'])


def test_md5_mismatch(tmp_path):
    zp = cfg.input_zip('G', '06')
    rel = zp.relative_to(cfg.INPUT_DIR).as_posix()
    manifest = tmp_path / 'bad.md5'
    manifest.write_text(f'{"0" * 32}  {rel}\n')
    with pytest.raises(InputError):
        check_inputs([zp], manifest=manifest)
    check_inputs([zp])  # the real list is fine


def test_correction_old_value_must_match(tmp_path):
    out = tmp_path / 'b'
    assert main(['build', '--out', str(out), '--regions', '04', '--products', 'G', '--until', 'd01_ids_v71']) == 0
    b = Build.open(out)
    bad = tmp_path / 'bad.csv'
    pd.DataFrame([{'product': 'G', 'region': '04', 'subm_id': '589', 'column': 'analysts',
                   'old': 'Somebody, Else', 'new': 'x', 'source': 'test'}]).to_csv(bad, index=False)
    b.current_patch = types.SimpleNamespace(__name__='test', ISSUE='test')
    with pytest.raises(CorrectionError, match='expects'):
        apply_side_table(b, bad, 'submission_info.csv', key='subm_id')


def test_attribute_correction_old_value_must_match(tmp_path):
    out = tmp_path / 'b'
    assert main(['build', '--out', str(out), '--regions', '06', '--products', 'G', '--until', 'd01_ids_v71']) == 0
    b = Build.open(out)
    rgi_id = b.read('G', '06')['rgi_id'].iloc[0]
    bad = tmp_path / 'bad.csv'
    pd.DataFrame([{'product': 'G', 'region': '06', 'rgi_id': rgi_id, 'column': 'glac_name',
                   'old': 'Not its name', 'new': 'x', 'source': 'test'}]).to_csv(bad, index=False)
    b.current_patch = types.SimpleNamespace(__name__='test', ISSUE='test')
    with pytest.raises(CorrectionError, match='expects'):
        apply_attribute_table(b, bad)


def test_unlogged_change_fails_the_check(tmp_path, monkeypatch):
    def apply(build):  # changes a value without logging it
        gdf = build.read('G', '06')
        gdf.loc[0, 'glac_name'] = 'Not logged'
        build.write('G', '06', gdf)

    rogue = types.SimpleNamespace(__name__='rogue', ISSUE='test', TITLE='rogue', apply=apply)
    monkeypatch.setattr(patches_mod, 'PATCHES', patches_mod.PATCHES + [rogue])
    out = tmp_path / 'b'
    assert main(['build', '--out', str(out), '--regions', '06', '--products', 'G']) == 1
    check = pd.read_csv(out / 'report' / 'check.csv', dtype=str)
    fail = check.loc[check['status'] == 'FAIL']
    assert fail['item'].tolist() == ['attributes.csv']


def test_unlogged_geometry_change_fails_the_check(tmp_path, monkeypatch):
    import shapely

    def apply(build):  # moves one glacier by 1 m (~1e-5 deg) without logging it
        gdf = build.read('G', '06')
        gdf.loc[0, 'geometry'] = shapely.affinity.translate(gdf.geometry.iloc[0], xoff=1e-5)
        build.write('G', '06', gdf)

    rogue = types.SimpleNamespace(__name__='rogue', ISSUE='test', TITLE='rogue', apply=apply)
    monkeypatch.setattr(patches_mod, 'PATCHES', patches_mod.PATCHES + [rogue])
    out = tmp_path / 'b'
    assert main(['build', '--out', str(out), '--regions', '06', '--products', 'G']) == 1
    check = pd.read_csv(out / 'report' / 'check.csv', dtype=str)
    fail = check.loc[check['status'] == 'FAIL']
    assert fail['item'].tolist() == ['geometry']
    assert '1 geometries differ without a logged change' in fail['detail'].iloc[0]


def test_unlogged_new_column_fails_the_check(tmp_path, monkeypatch):
    def apply(build):  # adds a column (and its metadata entry) without the bulk entry
        gdf = build.read('C', '06')
        gdf.insert(3, 'extra', 'x')  # after o2region
        items = list(build.metadata('C', '06').items())
        meta = dict(items[:3] + [('extra', dict(items[0][1]))] + items[3:])
        build.side('C', '06', 'attributes_metadata.json').write_text(json.dumps(meta, indent=2))
        build.write('C', '06', gdf)

    rogue = types.SimpleNamespace(__name__='rogue', ISSUE='test', TITLE='rogue', apply=apply)
    monkeypatch.setattr(patches_mod, 'PATCHES', patches_mod.PATCHES + [rogue])
    out = tmp_path / 'b'
    assert main(['build', '--out', str(out), '--regions', '06', '--products', 'G', 'C']) == 1
    check = pd.read_csv(out / 'report' / 'check.csv', dtype=str)
    fail = check.loc[check['status'] == 'FAIL']
    assert sorted(fail['item']) == ['.dbf fields', 'attributes.csv', 'attributes_metadata.json']


def test_unlogged_new_file_fails_the_check(tmp_path, monkeypatch):
    def apply(build):  # ships a new side file without the bulk entry
        build.side('C', '06', 'hypsometry.csv').write_text('"rgi_id"\n')

    rogue = types.SimpleNamespace(__name__='rogue', ISSUE='test', TITLE='rogue', apply=apply)
    monkeypatch.setattr(patches_mod, 'PATCHES', [p for p in patches_mod.PATCHES if patches_mod.name(p) not in
                                                 ('t054_c_topography', 't056_region_hypsometry')] + [rogue])
    out = tmp_path / 'b'
    assert main(['build', '--out', str(out), '--regions', '06', '--products', 'G', 'C']) == 1
    check = pd.read_csv(out / 'report' / 'check.csv', dtype=str)
    assert check.loc[check['status'] == 'FAIL', 'item'].tolist() == ['zip members']


def test_type_change_does_not_hide_a_value_change(tmp_path, monkeypatch):
    def apply(build):  # changes one aspect_sec value (written as int now) without logging it
        gdf = build.read('G', '04')
        gdf.loc[0, 'aspect_sec'] = gdf.loc[0, 'aspect_sec'] % 8 + 1
        build.write('G', '04', gdf)

    rogue = types.SimpleNamespace(__name__='rogue', ISSUE='test', TITLE='rogue', apply=apply)
    monkeypatch.setattr(patches_mod, 'PATCHES', patches_mod.PATCHES + [rogue])
    out = tmp_path / 'b'
    assert main(['build', '--out', str(out), '--regions', '04', '--products', 'G']) == 1
    check = pd.read_csv(out / 'report' / 'check.csv', dtype=str)
    fail = check.loc[check['status'] == 'FAIL']
    # the changed cell is not explained, and the type change no longer covers every row
    assert sorted(fail['item']) == ['attributes.csv', 'attributes.csv (types)']
