import random, urllib.error, email.utils, statistics, json, math, time, urllib.request, urllib.parse, pathlib, datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
FIELDS=['snowfall_sum','rain_sum','temperature_2m_min','temperature_2m_max','wind_speed_10m_max']
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def normalize(v):
    d=v['daily']; dates=d['time']; unit=v['daily_units']['snowfall_sum']
    if len(dates)!=17 or unit not in ('cm','inch','in'): raise ValueError('Invalid dates or snowfall unit')
    out={'time':dates}
    for k in FIELDS:
        a=d.get(k,[]); out[k]=[a[i] if i<len(a) and isinstance(a[i],(int,float)) and math.isfinite(a[i]) else None for i in range(len(dates))]
    if unit=='cm': out['snowfall_sum']=[x/2.54 if x is not None else None for x in out['snowfall_sum']]
    historical={'time':dates[:7],'snowfall_sum':[x if x is not None and x>=0 else None for x in out['snowfall_sum'][:7]]}
    out={k:a[7:] for k,a in out.items()}; dates=dates[7:]
    if not all(x is not None and x>=0 for x in out['snowfall_sum']): raise ValueError('Incomplete snowfall')
    h=v.get('hourly') or {}; units=v.get('hourly_units') or {}; times=h.get('time',[]); values=h.get('freezing_level_height',[])
    factor={'m':3.28084,'ft':1}.get(units.get('freezing_level_height'))
    pairs=[(t,x*factor) for t,x in zip(times,values) if factor and isinstance(t,str) and isinstance(x,(int,float)) and math.isfinite(x)]
    for key in ['freeze_min','freeze_max','freeze_ski']:
        out[key]=[]
    for day in dates:
        a=[x for t,x in pairs if t[:10]==day]; b=[x for t,x in pairs if t[:10]==day and '09:00'<=t[11:16]<='16:00']
        out['freeze_min'].append(min(a) if len(a)>=23 else None)
        out['freeze_max'].append(max(a) if len(a)>=23 else None)
        out['freeze_ski'].append(statistics.median(b) if len(b)==8 else None)
    return {'daily':out,'historical':historical,'fetched':now(),'timezone':v.get('timezone'),'freezing':{'time':[t for t,x in pairs],'feet':[x for t,x in pairs]}}
class RateLimited(Exception): pass

def retry_delay(error, attempt):
    raw=error.headers.get('Retry-After') if error.headers else None
    if raw:
        try: return max(0, float(raw))
        except ValueError:
            try: return max(0, (email.utils.parsedate_to_datetime(raw)-datetime.datetime.now(datetime.timezone.utc)).total_seconds())
            except (ValueError, TypeError, OverflowError): pass
    return 30*2**attempt+random.uniform(0,5)

def fetch(rs):
    p={k:','.join(str(r[v]) for r in rs) for k,v in [('latitude','lat'),('longitude','lon'),('elevation','elev')]}
    p.update(hourly='freezing_level_height',daily=','.join(FIELDS),temperature_unit='fahrenheit',wind_speed_unit='mph',precipitation_unit='inch',timezone='auto',forecast_days=10,past_days=7)
    for attempt in range(3):
        try:
            with urllib.request.urlopen('https://api.open-meteo.com/v1/forecast?'+urllib.parse.urlencode(p),timeout=60) as response: j=json.load(response)
            j=j if isinstance(j,list) else [j]
            if len(j)!=len(rs): raise ValueError('Unexpected response count')
            return j
        except urllib.error.HTTPError as e:
            if e.code==429:
                delay=retry_delay(e,attempt)
                if attempt==2 or delay>120: raise RateLimited(f'HTTP 429; retry delay {delay:.0f}s') from e
                print(f'HTTP 429; waiting {delay:.0f}s',flush=True)
                time.sleep(delay)
            elif e.code in (500,502,503,504) and attempt<2:
                time.sleep(10*2**attempt)
            else: raise
        except (urllib.error.URLError, TimeoutError):
            if attempt==2: raise
            time.sleep(10*2**attempt)
def main():
    rs=json.loads((ROOT/'resorts.json').read_text()); path=ROOT/'forecasts.json'; old=json.loads(path.read_text()) if path.exists() else {}; entries={k:v for k,v in old.get('resorts',{}).items() if k in {r['name'] for r in rs}}; errors=[]; count=0
    for i in range(0,len(rs),5):
        batch=rs[i:i+5]
        try: results=fetch(batch)
        except RateLimited as e:
            errors.extend(f"{r['name']}: {e}; remaining requests skipped" for r in rs[i:])
            break
        except Exception as e:
            errors.extend(f"{r['name']}: {e}" for r in batch); continue
        for r,v in zip(batch,results):
            try: entries[r['name']]=normalize(v); count+=1
            except Exception as e: errors.append(f"{r['name']}: {e}")
    print(f'Fresh: {count}; cached: {len(entries)-count}; unavailable: {len(rs)-len(entries)}')
    freeze_complete=sum(all(isinstance(x,(int,float)) and math.isfinite(x) for x in e.get('daily',{}).get('freeze_ski',[])) and len(e.get('daily',{}).get('freeze_ski',[]))==10 for e in entries.values())
    print(f'Updated {count}/{len(rs)}; errors: {errors}; complete freezing coverage (including cached): {freeze_complete}/{len(rs)}')
    if count==0: raise SystemExit('No fresh forecasts; refusing to replace published site')
    if not entries: raise SystemExit('No forecasts available; no file published')
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(dict(schema=1,updated=now(),resorts=entries,errors=errors),allow_nan=False)); tmp.replace(path)
if __name__=='__main__': main()
