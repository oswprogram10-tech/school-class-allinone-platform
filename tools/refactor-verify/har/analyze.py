import json, sys, collections, urllib.parse, datetime
d = json.load(open(sys.argv[1], encoding='utf-8'))
log = d['log']; es = log['entries']
print('creator:', log.get('creator', {}).get('name'), log.get('creator', {}).get('version'), '| pages:', len(log.get('pages', [])), '| entries:', len(es))
for p in log.get('pages', []):
    print('  page', p.get('id'), urllib.parse.unquote(p.get('title', ''))[:90], p.get('startedDateTime'), p.get('pageTimings'))
def ts(s): return datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
t0 = min(ts(e['startedDateTime']) for e in es)
rows = []
for e in es:
    u = urllib.parse.urlsplit(e['request']['url'])
    t = e['timings']; resp = e['response']
    hdr = {h['name'].lower(): h['value'] for h in resp.get('headers', [])}
    rows.append(dict(start=(ts(e['startedDateTime']) - t0).total_seconds(), method=e['request']['method'], host=u.netloc,
        path=urllib.parse.unquote(u.path), q=('?' + u.query[:40]) if u.query else '', status=resp['status'], time=e['time'],
        blocked=t.get('blocked', -1), dns=t.get('dns', -1), connect=t.get('connect', -1), ssl=t.get('ssl', -1), send=t.get('send', -1), wait=t.get('wait', -1), receive=t.get('receive', -1),
        size=resp.get('_transferSize', resp.get('bodySize', 0)), content=resp.get('content', {}).get('size', 0), rtype=e.get('_resourceType', ''),
        cache=hdr.get('cache-control', ''), fromcache=bool(e.get('_fromCache')) or resp.get('_transferSize', 1) == 0, page=e.get('pageref', ''), proto=resp.get('httpVersion', ''),
        prio=e.get('_priority', ''), served=hdr.get('x-served-by', ''), xcache=hdr.get('x-cache', '')))
rows.sort(key=lambda r: r['start'])
json.dump(rows, open(sys.argv[2], 'w'), ensure_ascii=False)
span = max(r['start'] + r['time'] / 1000 for r in rows)
print(f'time span: {span:.1f}s | hosts:', dict(collections.Counter(r['host'] for r in rows)))
print('by type:', {k: (v, round(sum(r['size'] for r in rows if r['rtype'] == k) / 1024)) for k, v in collections.Counter(r['rtype'] for r in rows).items()}, '(count, KB)')
print('status:', dict(collections.Counter(r['status'] for r in rows)), '| from cache:', sum(r['fromcache'] for r in rows), '| protocols:', dict(collections.Counter(r['proto'] for r in rows)))
print('total transferred KB:', round(sum(max(r['size'], 0) for r in rows) / 1024), '| total content KB:', round(sum(r['content'] for r in rows) / 1024))
