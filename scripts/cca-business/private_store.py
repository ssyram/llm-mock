"""Exclusive private artifacts and content-addressed evidence checks."""
import hashlib
import json
import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def private_root(path):
    path = Path(path).resolve()
    path.relative_to(REPO)
    if subprocess.run(['git', 'check-ignore', '-q', str(path)], cwd=REPO).returncode:
        raise ValueError('artifact directory must be git-ignored')
    path.mkdir(mode=0o700, parents=True, exist_ok=False)
    return path


def put(path, content):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = content if isinstance(content, bytes) else content.encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)
    return {'sha256': digest(data), 'bytes': len(data)}


def put_json(path, value):
    return put(path, json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n')


def read_json(path):
    return json.loads(Path(path).read_text())


def verify_corpus(root):
    root = Path(root).resolve()
    index = read_json(root / 'index.json')
    for row in index['files']:
        path = root / row['copy']
        data = path.read_bytes()
        if digest(data) != row['sha256'] or len(data) != row['bytes']:
            raise ValueError('evidence content mismatch: ' + row['copy'])
        if path.stat().st_mode & 0o077:
            raise ValueError('evidence is not private: ' + row['copy'])
    if root.stat().st_mode & 0o077 or any(path.stat().st_mode & 0o077 for path in root.rglob('*')):
        raise ValueError('corpus directory or entry is not private')
    return index


def seal_permissions(root):
    for path in Path(root).rglob('*'):
        path.chmod(0o700 if path.is_dir() else 0o600)
