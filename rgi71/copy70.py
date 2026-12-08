"""Step 1: copy a 7.0 regional zip into the working copy, without loss.

Geometry comes from the shapefile, attributes from the CSV (full precision);
both go into one GeoParquet file. Side files are copied byte for byte.
On the way, the shapefile and the CSV are checked against each other.
"""
import json
import zipfile

import geopandas as gpd
import pyogrio
import shapely

from . import config as cfg
from . import tables


def copy_format(work_dir):
    """Format settings of 7.0, changed later by patches."""
    (work_dir / 'format.json').write_text(json.dumps(cfg.FORMAT_70, indent=2))


def copy_regions(input_dir, work_dir):
    """The regions zip, member by member, without the version prefix in the names."""
    zp = cfg.regions_zip(input_dir)
    out = work_dir / 'regions'
    out.mkdir()
    prefix = f'{cfg.PREFIX_IN}-'
    with zipfile.ZipFile(zp) as z:
        names = {n.removeprefix(prefix): n for n in z.namelist() if not n.startswith(cfg.SKIP_PREFIXES)}
        if set(names) != set(cfg.REGIONS_MEMBERS):
            raise ValueError(f'{zp.name}: members {sorted(names)} differ from {sorted(cfg.REGIONS_MEMBERS)}')
        for neutral, n in names.items():
            (out / neutral).write_bytes(z.read(n))


def copy_region(product, reg, input_dir, work_dir):
    zp = cfg.input_zip(product, reg, input_dir)
    stem = cfg.stem(cfg.PREFIX_IN, product, reg)
    out = work_dir / f'{product}-{reg}'
    out.mkdir()

    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        skipped = sorted(n for n in names if cfg.skip_member(n))
        kept = set(names) - set(skipped)
        expected = ({f'{stem}.{e}' for e in cfg.SHP_EXTS} | {f'{stem}-attributes.csv'}
                    | {f'{stem}-{s}' for s in cfg.SIDE_FILES[product]})
        if kept != expected:
            raise ValueError(f'{zp.name}: unexpected members {sorted(kept - expected)}, '
                             f'missing {sorted(expected - kept)}')
        meta = json.loads(z.read(f'{stem}-attributes_metadata.json'))
        with z.open(f'{stem}.dbf') as fh:
            kinds = tables.dbf_kinds(fh.read(8192))  # the header is enough
        if list(kinds) != list(tables.schema(meta)):
            raise ValueError(f'{zp.name}: .dbf columns differ from the metadata')
        with z.open(f'{stem}-attributes.csv') as f:
            attrs = tables.read_attributes_csv(f, kinds)
        for s in cfg.SIDE_FILES[product]:
            (out / s).write_bytes(z.read(f'{stem}-{s}'))

    shp = pyogrio.read_dataframe(f'/vsizip/{zp}/{stem}.shp')

    # The shapefile and the CSV must agree
    if len(shp) != len(attrs) or not (shp['rgi_id'].to_numpy() == attrs['rgi_id'].to_numpy()).all():
        raise ValueError(f'{zp.name}: rgi_id differ between the shapefile and the CSV')
    diffs = tables.compare_columns(shp.drop(columns='geometry'), attrs)
    if diffs:
        raise ValueError(f'{zp.name}: values differ between the shapefile and the CSV: {diffs}')

    gdf = gpd.GeoDataFrame(attrs, geometry=shp.geometry.to_numpy(), crs=shp.crs)
    gdf.to_parquet(out / 'geodata.parquet')

    geoms = gdf.geometry.to_numpy()
    return {'product': product, 'region': reg, 'n': len(gdf),
            'geom_types': ','.join(sorted(set(shapely.get_type_id(geoms).astype(str)))),
            'has_z': bool(shapely.has_z(geoms).any()),
            'skipped': ' '.join(skipped)}
