"""Build an explicit public-only Pages artifact; never copy the repository tree."""
import argparse
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ('index.html', 'style.css', 'app.js', 'favicon.svg', 'docs/data-sources.md')
MARKERS = (b'__DASHBOARD_TOKEN__', b'X-Dashboard-Token', b'sandbox.api.visa.com', b'sandbox.api.mastercard.com', b'-----BEGIN PRIVATE KEY-----', b'-----BEGIN RSA PRIVATE KEY-----', b'-----BEGIN ENCRYPTED PRIVATE KEY-----', b'VISA_SANDBOX_PASSWORD=', b'MASTERCARD_KEYSTORE_PASSWORD=')


def build(root, output):
    root, output = Path(root).resolve(), Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise ValueError('Output must not exist; choose a fresh directory.')
    for name in PUBLIC:
        src = root / name
        if any(p.is_symlink() for p in (src, *src.parents) if p != root and root in p.parents):
            raise ValueError(f'Symlink not allowed: {name}')
        if not src.is_file() or not src.stat().st_size:
            raise ValueError(f'Missing or empty public file: {name}')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / 'site'
        stage.mkdir()
        for name in PUBLIC:
            raw = (root / name).read_bytes()
            if any(marker.lower() in raw.lower() for marker in MARKERS):
                raise ValueError(f'Forbidden content marker in public file: {name}')
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
        (stage / '.nojekyll').write_bytes(b'')
        verify(stage)
        stage.rename(output)
    return output


def verify(output):
    output = Path(output)
    if output.is_symlink() or not output.is_dir():
        raise ValueError('Invalid artifact directory')
    expected = set(PUBLIC) | {'.nojekyll'}
    found = set()
    for p in output.rglob('*'):
        if p.is_symlink():
            raise ValueError('Artifact contains a symlink')
        if p.is_file():
            found.add(p.relative_to(output).as_posix())
            if any(marker.lower() in p.read_bytes().lower() for marker in MARKERS):
                raise ValueError('Artifact contains forbidden content marker')
        elif not p.is_dir() or p.relative_to(output).as_posix() != 'docs':
            raise ValueError('Unexpected artifact entry')
    if found != expected:
        raise ValueError('Artifact does not match public allowlist')
    if any(not (output / name).stat().st_size for name in PUBLIC):
        raise ValueError('Empty public file')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    if args.verify_only:
        verify(args.output)
    else:
        build(ROOT, args.output)
    print('Public Pages allowlist verified: 6 files; no repository-wide copy.')


if __name__ == '__main__':
    main()
