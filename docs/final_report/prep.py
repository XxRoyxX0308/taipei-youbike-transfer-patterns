import json, pandas as pd, numpy as np
# Rebuilds data/*.dat for main.tex. Paths, set by environment variables:
#   REPO  root of this repository (default ../../)
#   PRES  folder with the presentation export CSVs (hourly_rentals, station_scatter,
#         rain_hours, h4_top_shares), made from the processed tables
#   MRT   northern-taiwan.geojson from github.com/repeat/northern-taiwan-metro-stations
import os
R=os.environ.get('REPO','../../').rstrip('/')+'/'; P=os.environ['PRES'].rstrip('/')+'/'
D='data/'
h=pd.read_csv(P+'hourly_rentals.csv',encoding='utf-8-sig').pivot(index='hour',columns='day_type',values='mean_rentals')
pd.DataFrame({'hour':h.index,'dayoff':h['day_off'],'workday':h['workday']}).to_csv(D+'hourly.dat',sep=' ',index=False)
p=pd.read_csv(R+'reports/tables/h1_type_profiles.csv')
m={'AM-arrival':'am','PM-arrival':'pm','balanced':'bal','rental-heavy':'rh'}
for dt in ['workday','day_off']:
  for role in ['departures','arrivals']:
    q=p[(p.day_type==dt)&(p.role==role)].pivot(index='hour',columns='type_name',values='share').rename(columns=m)
    q.reset_index()[['hour','am','pm','bal','rh']].to_csv(D+f'prof_{dt}_{role}.dat',sep=' ',index=False)
s=pd.read_csv(P+'station_scatter.csv',encoding='utf-8-sig')
s['x']=s.departure_share; s['y']=s.am_arrival_share-s.pm_arrival_share
for t,k in m.items(): s[s.type_name==t][['x','y','lon','lat']].to_csv(D+f'sc_{k}.dat',sep=' ',index=False)
g=json.load(open(os.environ['MRT']))
import re
st={f['properties']['車站編號']:f['geometry']['coordinates'] for f in g['features']}
segs={}
for c in st:
  mm=re.match(r'([A-Z]+)(\d+)$',c)
  if not mm: continue
  L,n=mm.group(1),int(mm.group(2))
  segs.setdefault(L+('b' if (L=='O' and n>=50) else ''),[]).append((n,c))
segs['Ob'].append((49,'O12'))  # Luzhou branch joins at Daqiaotou
with open(D+'mrt.dat','w') as o:
  o.write('lon lat\n')
  for v in segs.values():
    for _,c in sorted(v): o.write(f'{st[c][0]} {st[c][1]}\n')
    o.write('\n')
  for b,c in [('R22','R22A'),('G03','G03A')]:
    for x in (b,c): o.write(f'{st[x][0]} {st[x][1]}\n')
    o.write('\n')
w=pd.read_csv(R+'reports/tables/h1_min_activity_sweep.csv')
pd.DataFrame({'thr':range(len(w)),'real':w.test_ari,'nullmax':w.null_test_ari_max}).to_csv(D+'h1sweep.dat',sep=' ',index=False)
H=json.load(open(R+'research/h2_landuse/results/h2_results.json'))['splits']['test']
rows=[('primary',H['primary'])]+list(H['sensitivities'].items())
with open(D+'h2sens.dat','w') as o:
  o.write('i w r\n')
  for i,(k,v) in enumerate(rows): o.write(f"{i} {v['measures']['work_school']['delta']*100:.2f} {v['measures']['residential']['delta']*100:.2f}\n")
for k,v in rows: print(k, round(v['measures']['work_school']['delta']*100,2), round(v['measures']['residential']['delta']*100,2))
r=pd.read_csv(P+'rain_hours.csv',encoding='utf-8-sig')
pd.DataFrame({'x':r.matched_dry_mean,'y':r.rentals,'mm':r.precip_mm}).to_csv(D+'rain.dat',sep=' ',index=False)
print('rain',len(r),(r.rentals<r.matched_dry_mean).sum())
N=json.load(open(R+'reports/metrics/h3_nearest_gauge.json'))['versions']['C']['test']
pa=sorted(N['per_area_descriptive'].items(),key=lambda kv:-kv[1]['weight_jan_jun'])
with open(D+'gauges.dat','w') as o:
  o.write('i gauge stations weight hours change\n')
  for i,(k,v) in enumerate(pa): o.write(f"{i} {k} {v['stations']} {v['weight_jan_jun']:.4f} {v['rainy_hours_matched']} {v['effect']*100:.1f}\n")
print(N['pooled_change'],N['ci_95'],N['placebo_dry_vs_dry']['pooled_change'])
t=pd.read_csv(P+'h4_top_shares.csv',encoding='utf-8-sig')
pd.DataFrame({'i':range(len(t)),'pct':t.top_percent_of_pairs,'obs':t.observed_recomputed*100,'grav':t.gravity_recomputed*100,'ind':t.independent_recomputed*100}).round(2).to_csv(D+'h4.dat',sep=' ',index=False)
print(t)
