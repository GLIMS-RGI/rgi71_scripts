"""Build RGI 7.1 by patching the published RGI 7.0 files."""
import os

# Without an activated conda env, GDAL (pyogrio) does not find proj.db and
# prints "ERROR 1: PROJ: proj_create_from_database". pyproj knows where it is.
# Must run before pyogrio is imported.
if 'PROJ_DATA' not in os.environ:
    try:
        import pyproj
        os.environ['PROJ_DATA'] = pyproj.datadir.get_data_dir()
    except Exception:  # pragma: no cover
        pass
