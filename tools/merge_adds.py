#!/usr/bin/env python3
"""Merge batch add-on files into feed.tsv / images.txt, by product id (first column).
feed_add/*.tsv.gz: a header line plus rows; images_add/*.txt.gz: "<id> <url>" lines.
Files are applied in name order; a row for an id already present replaces it in place."""
import glob, gzip, sys
feed, images = sys.argv[1:3]
adds = sorted(glob.glob('feed_add/*.tsv.gz'))
if adds:
    lines = open(feed, encoding='utf-8').read().split('\n')
    head, rows = lines[0], [l for l in lines[1:] if l.strip()]
    idx = {r.split('\t', 1)[0]: n for n, r in enumerate(rows)}
    for f in adds:
        al = gzip.open(f, 'rt', encoding='utf-8').read().split('\n')
        if al[0] != head: sys.exit(f'::error::{f} has a different header than feed.tsv')
        k = 0
        for r in al[1:]:
            if not r.strip(): continue
            i = r.split('\t', 1)[0]
            if i in idx: rows[idx[i]] = r
            else: idx[i] = len(rows); rows.append(r)
            k += 1
        print(f'{f}: {k} rows')
    open(feed, 'w', encoding='utf-8').write(head + '\n' + ''.join(r + '\n' for r in rows))
iadds = sorted(glob.glob('images_add/*.txt.gz'))
if iadds:
    im = {}
    for l in open(images):
        p = l.split()
        if len(p) == 2: im[p[0]] = p[1]
    for f in iadds:
        for l in gzip.open(f, 'rt'):
            p = l.split()
            if len(p) == 2: im[p[0]] = p[1]
    open(images, 'w').write(''.join(f'{a} {b}\n' for a, b in im.items()))
print(f'merged {len(adds)} feed add-on and {len(iadds)} image add-on files')
