"""Summarize native events recorded by the isolated Corne test views."""
import sys
import statistics
from pathlib import Path

lines = [row.split() for row in Path(sys.argv[1]).read_text().splitlines()]
for kind in ("scroll", "magnify"):
    current = []
    for fields in lines:
        if fields[2] != kind:
            continue
        if fields[4] in ("32","16") or (fields[4]=="1" and (not current or current[-1][4]!="32")):
            current = []
        current.append(fields)
        if fields[4] == "8" and len(current)>1:
            times = [float(f[0]) for f in current]
            samples = [float(f[3]) for f in current]
            gaps = [(b-a)*1000 for a,b in zip(times,times[1:])]
            print(kind, len(current), 'events, sum', round(sum(samples),4),
                  'median ms', round(statistics.median(gaps),2),
                  'precise' if kind=='scroll' and all(f[6]=='1' for f in current) else '')
            keys = [f for f in lines if f[1]==fields[1] and times[0]<float(f[0])<times[-1] and f[2] in ('K-down','K-up')]
            if [k[2] for k in keys] == ['K-down','K-up']:
                start, end = [float(k[0]) for k in keys]
                moving = [t for t,d in zip(times,samples) if d]
                counts = (sum(t<start for t in moving),sum(start<t<end for t in moving),sum(end<t for t in moving))
                print("K pressed and released within gesture, moving samples before/during/after", counts)
            current = []
for fields in lines:
    if fields[2] in ('K-down','K-up','active-space-changed','state'):
        print(' '.join(fields))
