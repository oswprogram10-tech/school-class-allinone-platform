import json, sys
rows = json.load(open(sys.argv[1]))
print(f"{'start':>6} {'dur':>6} {'wait':>6} {'recv':>5} {'blk':>5} {'xferKB':>6} {'bodyKB':>6} c type      path")
for r in rows:
    p = r['path'].replace('/학생용_프로그램/', '/S/').replace('/교사용_프로그램/', '/T/')
    print(f"{r['start']:6.2f} {r['time']:6.0f} {r['wait']:6.0f} {r['receive']:5.0f} {max(r['blocked'],0):5.0f} {max(r['size'],0)/1024:6.1f} {r['content']/1024:6.1f} {'C' if r['fromcache'] else '-'} {r['rtype'][:9]:9} {r['method'][0]} {r['status']} {p}{r['q']}"[:160])
