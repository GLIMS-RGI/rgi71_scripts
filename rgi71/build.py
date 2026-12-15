"""A build folder: working copy, release, report, and the change log.

Layout of a build folder:

    <root>/build_info.json   settings of the build (regions, products, input...)
    <root>/work/<P>-<RR>/    working copy of a product-region:
                             geodata.parquet (geometry + attributes) and the side files
    <root>/files/            release files, unzipped, one folder per product-region
    <root>/release/          zips
    <root>/report/           changes.csv, changes_bulk.csv, check.csv, build.log
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import geopandas as gpd
import pandas as pd

from . import config as cfg
from . import tables

CHANGE_COLUMNS = ['patch', 'issue', 'product', 'region', 'file', 'key_column', 'key',
                  'column', 'old', 'new']
BULK_COLUMNS = ['patch', 'issue', 'product', 'region', 'file', 'description', 'n']


@dataclass
class Build:
    root: Path
    input_dir: Path
    regions: tuple
    products: tuple
    processes: int = 1
    _changes: list = field(default_factory=list, repr=False)
    _bulk: list = field(default_factory=list, repr=False)
    current_patch: object = field(default=None, repr=False)

    # --- creation ---------------------------------------------------------

    @classmethod
    def create(cls, root, input_dir=None, regions=None, products=None, processes=1, info=None):
        """New build in `root`, which must not exist (a build never overwrites)."""
        root = Path(root)
        if root.exists():
            raise FileExistsError(f'{root} exists: choose a new build folder')
        b = cls(root=root, input_dir=Path(input_dir or cfg.INPUT_DIR),
                regions=tuple(regions or cfg.REGIONS), products=tuple(products or cfg.PRODUCTS),
                processes=processes)
        for r in b.regions:
            if r not in cfg.REGIONS:
                raise ValueError(f'unknown region {r}')
        for p in b.products:
            if p not in cfg.PRODUCTS:
                raise ValueError(f'unknown product {p}')
        root.mkdir(parents=True)
        for d in (b.work, b.files, b.release, b.report):
            d.mkdir()
        meta = {'input_dir': str(b.input_dir), 'regions': b.regions, 'products': b.products,
                'processes': processes}
        meta.update(info or {})
        (root / 'build_info.json').write_text(json.dumps(meta, indent=2, default=str))
        return b

    @classmethod
    def open(cls, root):
        root = Path(root)
        meta = json.loads((root / 'build_info.json').read_text())
        return cls(root=root, input_dir=Path(meta['input_dir']), regions=tuple(meta['regions']),
                   products=tuple(meta['products']), processes=meta.get('processes', 1))

    # --- folders ----------------------------------------------------------

    @property
    def work(self):
        return self.root / 'work'

    @property
    def files(self):
        return self.root / 'files'

    @property
    def release(self):
        return self.root / 'release'

    @property
    def report(self):
        return self.root / 'report'

    def items(self):
        """All (product, region) pairs of the build."""
        return [(p, r) for p in self.products for r in self.regions]

    def wdir(self, product, reg):
        return self.work / f'{product}-{reg}'

    # --- working copy -----------------------------------------------------

    def metadata(self, product, reg):
        return json.loads(self.side(product, reg, 'attributes_metadata.json').read_text())

    def read(self, product, reg):
        """Geometry and attributes of a product-region (GeoDataFrame)."""
        return gpd.read_parquet(self.wdir(product, reg) / 'geodata.parquet')

    def write(self, product, reg, gdf):
        """Store the GeoDataFrame. Columns must match attributes_metadata.json."""
        sch = tables.schema(self.metadata(product, reg))
        cols = [c for c in gdf.columns if c != 'geometry']
        if cols != list(sch):
            raise ValueError(f'{product}-{reg}: columns {cols} differ from the metadata {list(sch)}: '
                             'update attributes_metadata.json in the same patch')
        gdf.to_parquet(self.wdir(product, reg) / 'geodata.parquet')

    def read_format(self):
        """Format settings of the release (work/format.json, see cfg.FORMAT_70)."""
        return json.loads((self.work / 'format.json').read_text())

    def set_format(self, key, value):
        """Change a format setting. The patch must log the change (log_bulk)."""
        f = self.read_format()
        if key not in f:
            raise KeyError(f'unknown format setting {key}, known: {list(f)}')
        f[key] = value
        (self.work / 'format.json').write_text(json.dumps(f, indent=2))

    def side(self, product, reg, name):
        """Path of a side file in the working copy (e.g. 'submission_info.csv')."""
        if name not in cfg.SIDE_FILES[product] + cfg.NEW_SIDE_FILES[product]:
            raise ValueError(f'{name} is not a side file of product {product}')
        return self.wdir(product, reg) / name

    def read_side_csv(self, product, reg, name, **kwargs):
        return tables.read_side_csv(self.side(product, reg, name), **kwargs)

    def write_side_csv(self, product, reg, name, df):
        tables.write_side_csv(df, self.side(product, reg, name))

    # --- change log -------------------------------------------------------

    def _patch_ids(self):
        p = self.current_patch
        if p is None:
            raise RuntimeError('changes can only be logged while a patch runs')
        return p.__name__.split('.')[-1], p.ISSUE

    def log_change(self, product, reg, file, key_column, key, column, old, new):
        """One value changed by the running patch. `file` is the working-copy name
        ('attributes.csv' for the attribute table, or a side file name)."""
        name, issue = self._patch_ids()
        self._changes.append([name, issue, product, reg, file, key_column, str(key),
                              column, str(old), str(new)])

    # description of a bulk entry for n values of a column changed from old to new without
    # listing them: "values of <column> <old> -> <new>: ..." (see check.py)
    VALUE_CHANGE = re.compile(r'values of (\w+) (\S+) -> (\S+): ')

    def log_bulk(self, product, reg, file, description, n):
        """A systematic change (e.g. all ids renamed), with the number of values."""
        name, issue = self._patch_ids()
        self._bulk.append([name, issue, product, reg, file, description, int(n)])

    def save_logs(self):
        pd.DataFrame(self._changes, columns=CHANGE_COLUMNS).to_csv(self.report / 'changes.csv', index=False)
        pd.DataFrame(self._bulk, columns=BULK_COLUMNS).to_csv(self.report / 'changes_bulk.csv', index=False)

    def load_changes(self):
        return pd.read_csv(self.report / 'changes.csv', dtype=str, keep_default_na=False)

    def load_bulk(self):
        return pd.read_csv(self.report / 'changes_bulk.csv', dtype={'region': str}, keep_default_na=False)
