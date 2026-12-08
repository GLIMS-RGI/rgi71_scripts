"""Check the RGI 7.0 input files against the MD5 list in inputs/."""
import hashlib
from pathlib import Path

from . import config as cfg


class InputError(RuntimeError):
    pass


def md5(path, chunk=2**22):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        while b := f.read(chunk):
            h.update(b)
    return h.hexdigest()


def read_manifest(path=None):
    """{path relative to the input dir: md5} from a `md5sum` output file."""
    out = {}
    for line in Path(path or cfg.INPUT_MD5).read_text().splitlines():
        if line.strip():
            digest, rel = line.split(maxsplit=1)
            out[rel.strip()] = digest
    return out


def check_inputs(paths, input_dir=None, manifest=None):
    """Raise InputError if a file is missing, unknown or has another MD5."""
    input_dir = Path(input_dir or cfg.INPUT_DIR)
    manifest = read_manifest(manifest)
    for p in paths:
        p = Path(p)
        rel = p.relative_to(input_dir).as_posix()
        if rel not in manifest:
            raise InputError(f'{rel} is not in the MD5 list')
        if not p.exists():
            raise InputError(f'{p} is missing')
        if md5(p) != manifest[rel]:
            raise InputError(f'{p} has another MD5 than in the list: not the published 7.0 file')
