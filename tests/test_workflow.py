"""Tests of the workflow on small regions (04 for T#59, 06 Iceland).

Run from the repository root, with a temporary folder in the session scratchpad
(not /tmp or the project), e.g.:
    python -m pytest --basetemp=<scratchpad>/pytest
"""
import types
import zipfile

import pandas as pd
import pytest

from rgi71 import config as cfg
from rgi71 import patches as patches_mod
from rgi71.__main__ import main
from rgi71.build import Build
from rgi71.corrections import CorrectionError, apply_side_table
from rgi71.inputs import InputError, check_inputs
from rgi71.write import region_zip

pytestmark = pytest.mark.skipif(not cfg.INPUT_DIR.exists(), reason='RGI 7.0 input not available')


@pytest.fixture(scope='module')
def build(tmp_path_factory):
    out = tmp_path_factory.mktemp('builds') / 'b'
    assert main(['build', '--out', str(out), '--regions', '04', '06', '--processes', '4']) == 0
    return Build.open(out)


def test_check_passes(build):
    check = pd.read_csv(build.report / 'check.csv', dtype=str, keep_default_na=False)
    assert (check['status'] != 'FAIL').all()
    # the only values that changed: T#59
    tables = ['attributes.csv'] + [n for v in cfg.SIDE_FILES.values() for n in v]
    changed = check.loc[(check['status'] == 'CHANGED') & check['item'].isin(tables)]
    assert changed[['product', 'region', 'item']].values.tolist() == [['G', '04', 'submission_info.csv']]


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
    for p in patches_mod.PATCHES:  # all patches change something in 04 and 06
        assert f'### {p.TITLE}' in md
        assert f'Patch `{patches_mod.name(p)}`.' in md
        assert p.TITLE in readme
    assert 'region 04: 1 value (`analysts` in `submission_info.csv`). Each value is listed in' in md
    assert '#42' not in md  # no checkpoint files in 04 and 06
    # D5: the values changed one by one are shipped, and only the patches with values link to them
    csv = pd.read_csv(build.release / 'global_files' / cfg.CHANGES_CSV_NAME, dtype=str)
    assert csv[['issue', 'region', 'key', 'column']].values.tolist() == [['T#59', '04', '589', 'analysts']]
    assert md.count(f'(global_files/{cfg.CHANGES_CSV_NAME})') == 1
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


def test_t059(build):
    changes = build.load_changes()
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
