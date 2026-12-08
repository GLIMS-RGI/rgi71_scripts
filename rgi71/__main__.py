"""Command line: python -m rgi71 build --out DIR [options]   (or: check DIR)."""
import argparse
import logging
import multiprocessing
import platform
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from . import config as cfg
from .build import Build
from .check import check_globals, check_region, summarize
from .copy70 import copy_format, copy_region, copy_regions
from .inputs import check_inputs
from .patches import run_patches
from .write import write_globals, write_region

log = logging.getLogger('rgi71')


def _git_info():
    def git(*a):
        r = subprocess.run(['git', '-C', str(cfg.REPO_DIR), *a], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else ''
    return {'rgi71_scripts_commit': git('rev-parse', 'HEAD') or 'no commit',
            'rgi71_scripts_dirty': bool(git('status', '--porcelain'))}


def _versions():
    import geopandas
    import pyarrow
    import pyogrio
    import shapely
    return {'python': platform.python_version(), 'pandas': pd.__version__,
            'geopandas': geopandas.__version__, 'shapely': shapely.__version__,
            'pyogrio': pyogrio.__version__, 'gdal': pyogrio.__gdal_version_string__,
            'pyarrow': pyarrow.__version__}


def _map(fn, arglist, processes):
    if processes > 1 and len(arglist) > 1:
        # not fork: the parent is multi-threaded (GDAL, arrow), fork may deadlock
        ctx = multiprocessing.get_context('forkserver')
        with ProcessPoolExecutor(processes, mp_context=ctx) as ex:
            return list(ex.map(fn, *zip(*arglist)))
    return [fn(*a) for a in arglist]


def _setup_logging(logfile=None):
    handlers = [logging.StreamHandler(sys.stdout)]
    if logfile is not None:
        handlers.append(logging.FileHandler(logfile))
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s', datefmt='%H:%M:%S',
                        handlers=handlers, force=True)


def run_check(b):
    t = time.time()
    log.info('check: comparing %d product-regions with 7.0', len(b.items()))
    out = _map(check_region, [(b.root, p, r) for p, r in b.items()], b.processes)
    rows = [row for rr, _ in out for row in rr] + check_globals(b.root)
    n_explained = sum(n for _, n in out)
    changes = b.load_changes()
    n_logged = len(changes.drop_duplicates(['product', 'region', 'file', 'key', 'column']))
    df = summarize(rows, n_explained, n_logged)
    df.to_csv(b.report / 'check.csv', index=False)
    counts = df['status'].value_counts().to_dict()
    log.info('check done in %.0f s: %s (report/check.csv)', time.time() - t, counts)
    for r in df.loc[df['status'] == 'FAIL'].itertuples():
        log.info('  FAIL %s-%s %s: %s', r.product, r.region, r.item, r.detail)
    for item, g in df.loc[df['status'] == 'CHANGED'].groupby('item', sort=False):
        where = ', '.join(f'{p}-{r}' for p, r in zip(g['product'], g['region']))
        if len(g) > 4:
            where = f'{len(g)} product-regions'
        log.info('  CHANGED %s (%s), e.g. %s', item, where, g['detail'].iloc[0])
    return counts.get('FAIL', 0) == 0


def cmd_build(args):
    info = {'command': ' '.join(sys.argv), 'started': time.strftime('%Y-%m-%d %H:%M:%S'),
            'until': args.until, **_git_info(), **_versions()}
    b = Build.create(args.out, input_dir=args.input, regions=args.regions,
                     products=args.products, processes=args.processes, info=info)
    _setup_logging(b.report / 'build.log')
    log.info('build in %s: products %s, regions %s', b.root, ','.join(b.products), ','.join(b.regions))

    t = time.time()
    zips = [cfg.input_zip(p, r, b.input_dir) for p, r in b.items()] + [cfg.regions_zip(b.input_dir)]
    check_inputs(zips, b.input_dir)
    log.info('inputs: MD5 of %d zips OK (%.0f s)', len(zips), time.time() - t)

    t = time.time()
    copy_format(b.work)
    copy_regions(b.input_dir, b.work)
    out = _map(copy_region, [(p, r, b.input_dir, b.work) for p, r in b.items()], b.processes)
    pd.DataFrame(out).to_csv(b.report / 'copy.csv', index=False)
    log.info('copy: %d product-regions, %d features (%.0f s)', len(out), sum(o['n'] for o in out),
             time.time() - t)

    t = time.time()
    run_patches(b, until=args.until)
    b.save_logs()
    log.info('patches: %d values changed, %d bulk changes (%.0f s)', len(b._changes), len(b._bulk),
             time.time() - t)

    t = time.time()
    _map(write_region, [(b.root, p, r) for p, r in b.items()], b.processes)
    write_globals(b.root)
    log.info('write: %d regional zips and the global files (%.0f s)', len(b.items()), time.time() - t)

    return 0 if run_check(b) else 1


def cmd_check(args):
    b = Build.open(args.build)
    b.processes = args.processes
    _setup_logging()
    return 0 if run_check(b) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m rgi71', description=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('build', help='copy 7.0, apply the patches, write and check 7.1')
    p.add_argument('--out', required=True, help='new build folder (must not exist)')
    p.add_argument('--input', default=None, help=f'RGI 7.0 folder (default {cfg.INPUT_DIR})')
    p.add_argument('--regions', nargs='+', default=None, help='e.g. 04 06 (default: all)')
    p.add_argument('--products', nargs='+', default=None, help='e.g. G C (default: all)')
    p.add_argument('--until', default=None, help='stop after this patch (module name)')
    p.add_argument('--processes', type=int, default=1, help='parallel processes (login node: <= 8)')
    p.set_defaults(func=cmd_build)
    p = sub.add_parser('check', help='check an existing build again')
    p.add_argument('build')
    p.add_argument('--processes', type=int, default=1)
    p.set_defaults(func=cmd_check)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
