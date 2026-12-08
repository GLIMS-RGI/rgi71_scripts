"""Read and write the RGI tables with the conventions of 7.0.

With these settings, reading and writing a 7.0 CSV gives the same bytes
(checked on regions 04, 06 and 11, 2026-12-07).
"""
import csv

import numpy as np
import pandas as pd

KINDS = {'str', 'int', 'float'}


def schema(metadata):
    """{column: 'str'|'int'|'float'} from an attributes_metadata.json dict (without geometry)."""
    out = {k: v['datatype'] for k, v in metadata.items() if k != 'geometry'}
    bad = {k: v for k, v in out.items() if v not in KINDS}
    if bad:
        raise ValueError(f'unknown datatypes in metadata: {bad}')
    return out


def dbf_fields(data):
    """[(name, type, width, decimals)] from the header of a .dbf file (bytes)."""
    out, i = [], 32
    while data[i] != 0x0D:
        out.append((data[i:i + 11].split(b'\0')[0].decode(), chr(data[i + 11]), data[i + 16], data[i + 17]))
        i += 32
    return out


def dbf_kinds(data):
    """{column: 'str'|'int'|'float'} as stored in a .dbf file.

    This, not the metadata, gives the types of 7.0: e.g. aspect_sec is
    float in regions 04, 12 and 19 of G although the metadata says int.
    """
    out = {}
    for name, t, _, dec in dbf_fields(data):
        if t == 'C':
            out[name] = 'str'
        elif t in 'NF':
            out[name] = 'int' if dec == 0 else 'float'
        else:
            raise ValueError(f'unexpected .dbf field type {t} for {name}')
    return out


def read_attributes_csv(f, kinds):
    """Attribute table of a product (rgi_id as a column), with the given column types."""
    dtype = {c: {'str': str, 'int': 'int64', 'float': 'float64'}[t] for c, t in kinds.items()}
    na_values = {c: [''] for c, t in kinds.items() if t == 'float'}
    df = pd.read_csv(f, dtype=dtype, keep_default_na=False, na_values=na_values,
                     float_precision='round_trip')
    if list(df.columns) != list(kinds):
        raise ValueError(f'columns {list(df.columns)} differ from the expected {list(kinds)}')
    return df


def read_csv_text(f):
    """Any RGI CSV with every cell as text, exactly as written (for comparisons)."""
    return pd.read_csv(f, dtype=str, keep_default_na=False, na_values=[])


def write_attributes_csv(df, path):
    df.set_index('rgi_id').to_csv(path, quoting=csv.QUOTE_NONNUMERIC)


def read_side_csv(f, **kwargs):
    """Side table (submission_info...): strings kept as they are, no NaN parsing."""
    return pd.read_csv(f, keep_default_na=False, na_values=[], float_precision='round_trip', **kwargs)


def write_side_csv(df, path):
    df.to_csv(path, quoting=csv.QUOTE_NONNUMERIC, index=False)


def compare_columns(a, b, atol=1e-9):
    """Number of differing values per column of two frames with the same columns and rows.

    Floats within `atol` are equal (the .dbf stores 15 decimals, the CSV full
    precision), NaN equals NaN, None equals '' (empty .dbf strings are read as None).
    """
    if list(a.columns) != list(b.columns):
        raise ValueError(f'columns differ: {list(a.columns)} vs {list(b.columns)}')
    if len(a) != len(b):
        raise ValueError(f'number of rows differs: {len(a)} vs {len(b)}')
    out = {}
    for c in a.columns:
        x, y = a[c].to_numpy(), b[c].to_numpy()
        if pd.api.types.is_numeric_dtype(a[c]) and pd.api.types.is_numeric_dtype(b[c]):
            x, y = x.astype(float), y.astype(float)
            same = np.isclose(x, y, rtol=0, atol=atol) | (np.isnan(x) & np.isnan(y))
        else:
            same = pd.Series(x).fillna('').astype(str).to_numpy() == pd.Series(y).fillna('').astype(str).to_numpy()
        n = int((~same).sum())
        if n:
            out[c] = n
    return out
