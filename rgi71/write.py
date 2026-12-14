"""Step 3: working copy -> release files and zips.

The format settings (shapefile encoding, README names) come from
work/format.json: the copy step sets them as in 7.0, patches change them.
Without any patch the writer reproduces the 7.0 files byte for byte
(except the date in the .dbf header).

Release layout (as rgi7_data/rgi7_final, the NSIDC layout):

    release/README.md                                           (with the list of changes)
    release/RGI2000-v7.1-changes.md                             (rgi71/changelog.py)
    release/RGI2000-v7.1-regions.zip
    release/global_files/RGI2000-v7.1-<P>-global.zip            (regional zips + README)
    release/global_files/attributes/RGI2000-v7.1-<P>-global-attributes.csv.zip
    release/global_files/attributes/RGI2000-v7.1-G-global-rgi6_links.csv.zip  (T#41)
    release/global_files/RGI2000-v7.1-changes.csv               (every value changed, D5)
    release/regional_files/RGI2000-v7.1-<P>/README.md and <stem>.zip
"""
import shutil
import zipfile

from . import changelog
from . import config as cfg
from . import hypsometry
from . import tables
from .build import Build
from .inputs import md5


def region_zip(build, product, reg):
    stem = cfg.stem(cfg.PREFIX_OUT, product, reg)
    return build.release / 'regional_files' / f'{cfg.PREFIX_OUT}-{product}' / f'{stem}.zip'


def global_zip(build, product):
    return build.release / 'global_files' / f'{cfg.PREFIX_OUT}-{product}-global.zip'


def global_attributes_zip(build, product):
    return build.release / 'global_files' / 'attributes' / f'{cfg.PREFIX_OUT}-{product}-global-attributes.csv.zip'


def global_links_zip(build):
    return build.release / 'global_files' / 'attributes' / f'{cfg.PREFIX_OUT}-G-global-rgi6_links.csv.zip'


def region_hypsometry_path(build, product, level):
    return build.release / 'global_files' / 'attributes' / hypsometry.file_name(cfg.PREFIX_OUT, product, level)


def regions_zip(build):
    return build.release / f'{cfg.PREFIX_OUT}-regions.zip'


def _zip(path, folder, names, compression=zipfile.ZIP_DEFLATED):
    """Zip exactly `names` (a whitelist) from `folder`, in sorted order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, 'w', compression) as z:
        for n in sorted(names):
            z.write(folder / n, arcname=n)


def _check_folder(d, written):
    on_disk = {p.name for p in d.iterdir()}
    if on_disk != set(written):
        raise RuntimeError(f'{d}: expected files {sorted(written)}, found {sorted(on_disk)}')


def _global_csv(b, product, suffix, zip_path):
    """The regional files <stem>-<suffix> one after the other (header once), zipped."""
    name = zip_path.name.removesuffix('.zip')
    d = b.files / name.removesuffix('.csv')
    d.mkdir()
    header = None
    with open(d / name, 'wb') as out:
        for reg in b.regions:
            stem = cfg.stem(cfg.PREFIX_OUT, product, reg)
            h, body = (b.files / f'{cfg.PREFIX_OUT}-{product}' / stem / f'{stem}-{suffix}').read_bytes().split(b'\n', 1)
            if header is None:
                header = h
                out.write(h + b'\n')
            elif h != header:
                raise RuntimeError(f'{stem}-{suffix}: the CSV header differs from the other regions')
            out.write(body)
    _zip(zip_path, d, [name])


def write_region(root, product, reg):
    b = Build.open(root)
    fmt = b.read_format()
    gdf = b.read(product, reg)
    stem = cfg.stem(cfg.PREFIX_OUT, product, reg)
    d = b.files / f'{cfg.PREFIX_OUT}-{product}' / stem
    d.mkdir(parents=True)

    written = [f'{stem}.{e}' for e in cfg.SHP_EXTS]
    gdf.to_file(d / f'{stem}.shp', engine='pyogrio', encoding=fmt['shp_encoding'])

    written.append(f'{stem}-attributes.csv')
    tables.write_attributes_csv(gdf.drop(columns='geometry'), d / written[-1])

    new = [n for n in cfg.NEW_SIDE_FILES[product] if b.side(product, reg, n).exists()]
    for name in cfg.SIDE_FILES[product] + tuple(new):
        written.append(f'{stem}-{name}')
        shutil.copyfile(b.side(product, reg, name), d / written[-1])

    written.append(cfg.readme_name(stem, fmt['readme_prefixed']))
    shutil.copyfile(cfg.README_TEMPLATE, d / written[-1])

    _check_folder(d, written)
    _zip(region_zip(b, product, reg), d, written)
    return {'product': product, 'region': reg, 'n': len(gdf)}


def write_globals(root):
    """Global zips and attribute CSVs, product folder READMEs, regions zip, top README,
    MD5 list of the release. Runs after write_region for all product-regions."""
    b = Build.open(root)
    fmt = b.read_format()

    for product in b.products:
        # product folder README (on the server, not in a zip: no name clash)
        shutil.copyfile(cfg.README_TEMPLATE, region_zip(b, product, b.regions[0]).parent / 'README.md')

        # global zip: the regional zips, stored as they are (already compressed)
        gstem = f'{cfg.PREFIX_OUT}-{product}-global'
        gd = b.files / gstem
        gd.mkdir()
        written = []
        for reg in b.regions:
            zp = region_zip(b, product, reg)
            shutil.copyfile(zp, gd / zp.name)
            written.append(zp.name)
        written.append(cfg.readme_name(gstem, fmt['readme_prefixed']))
        shutil.copyfile(cfg.README_TEMPLATE, gd / written[-1])
        _check_folder(gd, written)
        _zip(global_zip(b, product), gd, written, compression=zipfile.ZIP_STORED)

        # global attribute table: the regional CSVs one after the other, header once
        _global_csv(b, product, 'attributes.csv', global_attributes_zip(b, product))
        # global RGI6 links, the same way (T#41)
        if product == 'G' and fmt.get('global_rgi6_links', False):
            _global_csv(b, product, 'rgi6_links.csv', global_links_zip(b))
        # region-wide hypsometry (T#56)
        if fmt.get('region_hypsometry', False) and product in hypsometry.PRODUCTS:
            parts = [(b.read(product, r)[['rgi_id', 'o1region', 'o2region']],
                      b.read_side_csv(product, r, 'hypsometry.csv', dtype={'rgi_id': str})) for r in b.regions]
            for level, df in hypsometry.region_hypsometry(parts).items():
                region_hypsometry_path(b, product, level).write_bytes(hypsometry.to_csv_bytes(df))

    # regions zip: same content as 7.0, version 7.1 in the names (D6)
    rd = b.files / f'{cfg.PREFIX_OUT}-regions'
    rd.mkdir()
    written = []
    for neutral in cfg.REGIONS_MEMBERS:
        if neutral == 'README.md':
            out = cfg.readme_name(f'{cfg.PREFIX_OUT}-regions', fmt['readme_prefixed'])
        else:
            out = f'{cfg.PREFIX_OUT}-{neutral}'
        shutil.copyfile(b.work / 'regions' / neutral, rd / out)
        written.append(out)
    _check_folder(rd, written)
    _zip(regions_zip(b), rd, written)

    # every value changed one by one: the change log of the build, as it is (D5)
    shutil.copyfile(b.report / 'changes.csv', b.release / 'global_files' / cfg.CHANGES_CSV_NAME)

    # top README with the list of changes, and the change log (rgi71/changelog.py)
    (b.release / 'README.md').write_text(changelog.render_release_readme(b.root), encoding='utf-8')
    (b.release / cfg.CHANGES_NAME).write_text(changelog.render_changes(b.root), encoding='utf-8')

    # MD5 of every release file
    lines = [f'{md5(p)}  {p.relative_to(b.release).as_posix()}'
             for p in sorted(x for x in b.release.rglob('*') if x.is_file())]
    (b.report / 'release.md5').write_text('\n'.join(lines) + '\n')
