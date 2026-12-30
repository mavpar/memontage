#!/usr/bin/env python3
# Memontage. Copyright 2026 mavparadeza. SPDX-License-Identifier: Apache-2.0
"""Packs the memontage folder into dist/memontage.skill, a ZIP file that Claude can add."""

import os, zipfile

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(os.path.join(root, 'dist'), exist_ok=True)
out = os.path.join(root, 'dist', 'memontage.skill')
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    for r, d, f in os.walk(os.path.join(root, 'memontage')):
        d[:] = sorted(x for x in d if x != '__pycache__')
        for x in sorted(f):
            if x.startswith('.') or x.endswith('.pyc'):
                continue
            i = zipfile.ZipInfo(os.path.relpath(os.path.join(r, x), root).replace(os.sep, '/'), (2026, 1, 1, 0, 0, 0))
            i.compress_type = zipfile.ZIP_DEFLATED
            i.external_attr = 0o644 << 16
            z.writestr(
                i, open(os.path.join(r, x), 'rb').read()
            )  # fixed dates, so the file says nothing about the computer that built it
print('Wrote', out)
