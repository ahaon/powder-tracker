import json, math, time, urllib.request, urllib.parse, pathlib, datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
FIELDS=['snowfall_sum','rain_sum','temperature_2m_min','temperature_2m_max','wind_speed_10m_max']
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def normalize(v):
    d=v['daily']; dates=d['time']; unit=v['daily_units']['snowfall_sum']
    if len(dates)!=10 or unit not in ('cm','inch','in'): raise ValueError('Invalid dates or snowfall unit')
    out={'time':dates}
    for k in FIELDS:
        a=d.get(k,[]); out[k]=[a[i] if i<len(a) and isinstance(a[i],(int,float)) and math.isfinite(a[i]) else None for i in range(len(dates))]
    if unit=='cm': out['snowfall_sum']=[x/2.54 if x is not None else None for x in out['snowfall_sum']]
    if not all(x is not None and x>=0 for x in out['snowfall_sum']): raise ValueError('Incomplete snowfall')
    return {'daily':out,'fetched':now()}
def fetch(rs):
    p={k:','.join(str(r[v]) for r in rs) for k,v in [('latitude','lat'),('longitude','lon'),('elevation','elev')]}
    p.update(daily=','.join(FIELDS),temperature_unit='fahrenheit',wind_speed_unit='mph',precipitation_unit='inch',timezone='auto',forecast_days=10)
    for attempt in range(2):
        try:
            with urllib.request.urlopen('https://api.open-meteo.com/v1/forecast?'+urllib.parse.urlencode(p),timeout=60) as response: j=json.load(response)
            j=j if isinstance(j,list) else [j]
            if len(j)!=len(rs): raise ValueError('Unexpected response count')
            return j
        except Exception:
            if attempt: raise
            time.sleep(5)
def main():
    rs=json.loads((ROOT/'resorts.json').read_text()); path=ROOT/'forecasts.json'; old=json.loads(path.read_text()) if path.exists() else {}; entries=old.get('resorts',{}); errors=[]; count=0
    for i in range(0,len(rs),5):
        batch=rs[i:i+5]
        try: results=fetch(batch)
        except Exception as e:
            errors.extend(f"{r['name']}: {e}" for r in batch); continue
        for r,v in zip(batch,results):
            try: entries[r['name']]=normalize(v); count+=1
            except Exception as e: errors.append(f"{r['name']}: {e}")
    print(f'Updated {count}/{len(rs)}; errors: {errors}')
    if not entries: raise SystemExit('No forecasts available; no file published')
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(dict(schema=1,updated=now(),resorts=entries,errors=errors),allow_nan=False)); tmp.replace(path)
if __name__=='__main__': main()
