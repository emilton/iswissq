#!/usr/bin/env python3
"""Scan the prospective Git file set without printing matched private values."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {'.git', '.venv', '__pycache__', '.pytest_cache', 'node_modules', 'dist', '.wrangler', 'data', 'print-folder', 'output'}
PATTERNS = {
    'API credential': rb'\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}',
    'GitHub credential': rb'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})',
    'AWS access key': rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',
    'private key': rb'-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----',
    'persisted password hash': rb'scrypt\$\d+\$[0-9a-f]{24,}\$[0-9a-f]{40,}',
    'hosting deployment ID': rb'\bappg(?:prj|dep)_[A-Za-z0-9]{12,}',
}
EMAIL = re.compile(rb'\b[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b')
HOME_PATH = re.compile(rb'/(?:Users|home)/([^/\s\x00\"\'<>]+)')
FORBIDDEN_SUFFIXES = {'.pem', '.key', '.p12', '.pfx', '.db', '.sqlite', '.sqlite3', '.log'}


def file_set():
    if (ROOT / '.git').exists():
        result = subprocess.run(['git', '-C', str(ROOT), 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], check=True, capture_output=True)
        return sorted({ROOT / name.decode() for name in result.stdout.split(b'\0') if name})
    # An unpacked review ZIP has no Git metadata. Its contents are the share set.
    return sorted(p for p in ROOT.rglob('*') if p.is_file() and not set(p.relative_to(ROOT).parts) & SKIP)


def main():
    findings = []
    files = file_set()
    for path in files:
        rel = path.relative_to(ROOT)
        if path.is_symlink():
            findings.append((str(rel), 0, 'symlink requires review'))
            continue
        if not path.is_file():
            continue
        if (path.name == '.env' or path.name.startswith('.env.') and path.name != '.env.example'
                or path.name == 'settings.env' or path.suffix in FORBIDDEN_SUFFIXES
                or set(rel.parts) & {'data', 'print-folder', '.openai', '.aws', '.codex'}):
            findings.append((str(rel), 0, 'private runtime/configuration file'))
        data = path.read_bytes()
        for category, pattern in PATTERNS.items():
            for match in re.finditer(pattern, data):
                findings.append((str(rel), data[:match.start()].count(b'\n') + 1, category))
        for match in EMAIL.finditer(data):
            domain = match[1].decode().lower()
            if domain not in {'example.com', 'example.org', 'example.net'} and not domain.endswith(('.test', '.invalid', '.example')):
                findings.append((str(rel), data[:match.start()].count(b'\n') + 1, 'non-example email'))
        for match in HOME_PATH.finditer(data):
            if match[1] not in {b'studio', b'operator', b'example'}:
                findings.append((str(rel), data[:match.start()].count(b'\n') + 1, 'personal home path'))
        if path.suffix.lower() in {'.jpg', '.jpeg'} and any(tag in data for tag in [b'Exif\0\0', b'http://ns.adobe.com/xap/1.0/', b'Photoshop 3.0\0']):
            findings.append((str(rel), 0, 'image metadata requires review'))
    for path, line, category in findings:
        print(f'{path}:{line}: {category}')
    if findings:
        print(f'REVIEW REQUIRED: {len(findings)} findings in {len(files)} files. Values withheld.')
        return 1
    print(f'PASS: {len(files)} shareable files scanned; no configured patterns found.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
