"""Apply hand-made correction tables (corrections/*.csv).

A table has the columns: product, region, <key>, column, old, new, source.
Each row changes one value. The current value must be `old`, otherwise
nothing is written and CorrectionError is raised: a correction can't hit
the wrong row silently.
"""
import pandas as pd

from . import config as cfg


class CorrectionError(RuntimeError):
    pass


def read_table(path, key):
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    need = ['product', 'region', key, 'column', 'old', 'new', 'source']
    if list(df.columns) != need:
        raise CorrectionError(f'{path.name}: columns must be {need}, got {list(df.columns)}')
    return df


def _cast(value, like):
    """Value of the correction table (str) with the dtype of the column."""
    if pd.api.types.is_integer_dtype(like):
        return int(value)
    if pd.api.types.is_float_dtype(like):
        return float(value)
    return value


def _apply(build, path, key, file, read, write):
    """Apply the correction table `path` to the tables read by `read(product, reg)` and
    stored by `write(product, reg, df)`; changes are logged under the name `file`."""
    corr = read_table(path, key)
    skipped = []
    for (product, reg), rows in corr.groupby(['product', 'region'], sort=True):
        if reg not in cfg.REGIONS or product not in cfg.PRODUCTS:
            raise CorrectionError(f'{path.name}: unknown product/region {product}/{reg}')
        if (product, reg) not in build.items():
            skipped.append(rows)
            continue
        df = read(product, reg)
        for _, r in rows.iterrows():
            if r['column'] not in df:
                raise CorrectionError(f'{path.name}: no column {r["column"]} in {product}-{reg} {file}')
            sel = df[key].astype(str) == r[key]
            if sel.sum() != 1:
                raise CorrectionError(f'{path.name}: {key}={r[key]} found {sel.sum()} times in '
                                      f'{product}-{reg} {file}, expected once')
            i = df.index[sel][0]
            current = df.at[i, r['column']]
            if str(current) != r['old']:
                raise CorrectionError(f'{path.name}: {product}-{reg} {key}={r[key]} {r["column"]} is '
                                      f'{current!r}, the table expects {r["old"]!r}')
            df.at[i, r['column']] = _cast(r['new'], df[r['column']])
            build.log_change(product, reg, file, key, r[key], r['column'], r['old'], r['new'])
        write(product, reg, df)
    return pd.concat(skipped) if skipped else corr.iloc[:0]


def apply_side_table(build, path, name, key):
    """Apply the correction table `path` to the side table `name` (e.g. 'submission_info.csv'),
    whose rows are identified by the column `key` (e.g. 'subm_id').

    Returns the rows not applied because their region or product is not in the build.
    """
    return _apply(build, path, key, name,
                  read=lambda product, reg: build.read_side_csv(product, reg, name),
                  write=lambda product, reg, df: build.write_side_csv(product, reg, name, df))


def apply_attribute_table(build, path, key='rgi_id'):
    """Apply the correction table `path` to the attribute tables (build.read / build.write),
    whose rows are identified by the column `key` (ids as in the working copy when the
    patch runs: 7.1 ids after d01_ids_v71).

    Returns the rows not applied because their region or product is not in the build.
    """
    return _apply(build, path, key, 'attributes.csv', read=build.read, write=build.write)
