#!/usr/bin/env python3
"""Split the feed into feed files and plan which Cloudflare Pages site holds each product image.

Old products (ids in legacy_ids.txt, the catalog as of Dec 27, 2026) never move:
  feed.tsv  = old non-Comfort Colors products, feed2.tsv = old Comfort Colors products
  images: old Comfort Colors -> popcorn-images-3, else even id -> popcorn-images, odd -> popcorn-images-2
Every newer product goes to the shards listed in shards.json, by product id (ids only grow):
  sites: a product goes to the last site whose first_id <= its id
  feeds: the same for feed files
When the newest site passes site_cap images, or the newest feed file passes feed_cap_bytes, a new
shard starts at the first id over the cap and shards.json is rewritten (the workflow commits it back).
Existing shards never change, so a published image or feed row never moves.

Usage: plan.py <feed.tsv> <images.txt> <legacy_ids.txt> <shards.json>
Writes: site dirs' feed files under out/site/, dl.txt ("<dir> <id> <url>"), sites.txt ("<dir> <project>"),
        feeds.txt (feed file names), new_feeds.txt (feed files started in this build), and shards.json.
"""
import json, re, sys, os

feed_path, images_path, legacy_path, shards_path = sys.argv[1:5]
shards = json.load(open(shards_path))
legacy = set(open(legacy_path).read().split())

also = re.compile(r'\s*Also comes as a classic tee[^.]*\.')
ret = re.compile(r"\s*Printed just for you:.*?refund it\.")
IMG = re.compile(r'https://popcorn-images(?:-\d+)?\.pages\.dev/img/(\d+)(?:-c)?\.jpg')

lines = open(feed_path, encoding='utf-8').read().split('\n')
head, rows = lines[0], [l for l in lines[1:] if l.strip()]
cols_h = head.split('\t')
ptype = cols_h.index('product_type') if 'product_type' in cols_h else 11

parsed, cc = [], set()
for l in rows:
    c = l.split('\t')
    if len(c) > ptype and 'Comfort Colors' in c[ptype]:
        cc.add(c[0])
    if len(c) > 2:
        c[2] = ret.sub('', also.sub('', c[2])).strip()
    parsed.append(c)

def shard_for(lst, i):
    i = int(i); pick = lst[0]
    for s in lst:
        if int(s['first_id']) <= i: pick = s
    return pick['name']

def site_for(i):
    if i in legacy:
        return 'popcorn-images-3' if i in cc else ('popcorn-images-2' if i[-1] in '13579' else 'popcorn-images')
    return shard_for(shards['sites'], i)

def feed_for(i):
    if i in legacy:
        return 'feed2.tsv' if i in cc else 'feed.tsv'
    return shard_for(shards['feeds'], i)

def line_of(c):
    return IMG.sub(lambda m: f'https://{site_for(m.group(1))}.pages.dev/img/{m.group(1)}-c.jpg', '\t'.join(c)) + '\n'

new_ids = sorted({c[0] for c in parsed if c[0] not in legacy}, key=int)
img_ids = []
for l in open(images_path):
    p = l.split()
    if len(p) == 2: img_ids.append(p)
new_img_ids = sorted({p[0] for p in img_ids if p[0] not in legacy}, key=int)

# Grow sites: if the newest site holds more than site_cap new images, start a new site at the next id.
started_sites = []
while True:
    last = shards['sites'][-1]
    mine = [i for i in new_img_ids if site_for(i) == last['name']]
    if len(mine) <= shards['site_cap']: break
    n = int(re.search(r'-(\d+)$', last['name']).group(1)) + 1
    shards['sites'].append({'name': f'popcorn-images-{n}', 'first_id': int(mine[shards['site_cap']])})
    started_sites.append(shards['sites'][-1]['name'])

# Grow feed files the same way, by size.
started_feeds = []
size_of = {c[0]: len(line_of(c).encode('utf-8')) for c in parsed if c[0] not in legacy}
while True:
    last = shards['feeds'][-1]
    total, cut = 0, None
    for i in new_ids:
        if feed_for(i) != last['name']: continue
        total += size_of[i]
        if total > shards['feed_cap_bytes']: cut = i; break
    if cut is None: break
    n = int(re.search(r'feed(\d+)\.tsv$', last['name']).group(1)) + 1
    shards['feeds'].append({'name': f'feed{n}.tsv', 'first_id': int(cut)})
    started_feeds.append(shards['feeds'][-1]['name'])

# Directory per site: popcorn-images -> site, popcorn-images-N -> siteN
def dir_of(name):
    m = re.search(r'-(\d+)$', name)
    return 'site' + (m.group(1) if m else '')

all_sites = ['popcorn-images', 'popcorn-images-2', 'popcorn-images-3'] + [s['name'] for s in shards['sites']]
all_feeds = ['feed.tsv', 'feed2.tsv'] + [f['name'] for f in shards['feeds']]
os.makedirs('site', exist_ok=True)
for s in all_sites: os.makedirs(f'{dir_of(s)}/img', exist_ok=True)

out = {f: [head + '\n'] for f in all_feeds}
for c in parsed:
    out[feed_for(c[0])].append(line_of(c))
for f, ls in out.items():
    open(f'site/{f}', 'w', encoding='utf-8').writelines(ls)

with open('dl.txt', 'w') as o:
    for i, url in img_ids:
        o.write(f'{dir_of(site_for(i))} {i} {url}\n')
open('sites.txt', 'w').write(''.join(f'{dir_of(s)} {s}\n' for s in all_sites))
open('feeds.txt', 'w').write(''.join(f + '\n' for f in all_feeds))
open('new_feeds.txt', 'w').write(''.join(f + '\n' for f in started_feeds))
if started_sites or started_feeds:
    json.dump(shards, open(shards_path, 'w'), indent=1)

per_feed = {f: len(ls) - 1 for f, ls in out.items()}
per_site = {}
for i, _ in img_ids: per_site[site_for(i)] = per_site.get(site_for(i), 0) + 1
print('feed rows:', per_feed)
print('images per site:', per_site)
for s in started_sites: print(f'::notice::New image site {s} started (the newest site reached {shards["site_cap"]} images).')
for f in started_feeds:
    print(f'::warning::New feed file {f} started. Add https://popcorn-images.pages.dev/{f} as a new data source in Google Merchant Center and in the Pinterest catalog, or its products will not show there.')
