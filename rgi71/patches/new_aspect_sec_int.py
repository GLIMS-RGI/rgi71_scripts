"""aspect_sec is stored as float (1.0; .dbf N 24.15) in G regions 04, 12 and
19, and as int everywhere else and in the metadata. Store it as int.

No issue (D16). The values don't change, only how they are written, so the
patch logs one bulk entry per region ("type of aspect_sec: ..."), which the
check accepts for cells whose numeric value is the same, rather than one
change per glacier. The patch fails if a value is not a whole number, or if
another region than 04, 12, 19 has floats.
"""
import numpy as np
import pandas as pd

ISSUE = 'new'
TITLE = 'Aspect sector `aspect_sec` stored as an integer everywhere'
SECTION = 'format'
CHANGELOG = """
In regions 04, 12 and 19 the aspect sector `aspect_sec` was stored as a decimal number
(`1.0`), in the other regions and in the metadata as an integer (`1`). It is now an integer
everywhere, in the attribute tables and in the shapefiles. The values do not change.
"""

FLOAT_REGIONS = ('04', '12', '19')


def apply(build):
    for product, reg in build.items():
        if product != 'G':
            continue
        gdf = build.read(product, reg)
        col = gdf['aspect_sec']
        is_int = pd.api.types.is_integer_dtype(col)
        if is_int == (reg in FLOAT_REGIONS):
            raise ValueError(f'G-{reg}: aspect_sec is {col.dtype}, expected '
                             f'{"float" if reg in FLOAT_REGIONS else "int"}')
        if is_int:
            continue
        v = col.to_numpy()
        if np.isnan(v).any() or (v != np.round(v)).any():
            raise ValueError(f'G-{reg}: aspect_sec has missing or non-integer values')
        gdf['aspect_sec'] = v.astype('int64')
        build.write(product, reg, gdf)
        build.log_bulk(product, reg, 'attributes.csv', 'type of aspect_sec: float -> int, values unchanged',
                       len(gdf))
        build.log_bulk(product, reg, 'dbf', 'aspect_sec: N 24.15 -> N 18.0', 1)
