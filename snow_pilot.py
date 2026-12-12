"""Manual pilot; no production writes. All elevations provisional."""
import json, math, time, urllib.request, urllib.parse, urllib.error
from pathlib import Path
RESORTS = [
 ("Whistler Blackcomb",50.08,-122.95,2214,7494),
 ("Mt. Bachelor",43.98,-121.69,6300,9065),
 ("Mt. Hood Meadows",45.33,-121.67,4523,7300),
 ("Stevens Pass",47.74,-121.09,4061,5845),
 ("Crystal Mountain",46.94,-121.48,4400,7012),
 ("White Pass",46.64,-121.39,4500,6550)]
FIELDS = "temperature_2m,wet_bulb_temperature_2m,precipitation,rain,showers,snowfall,freezing_level_height,snowfall_height".split(",")
def valid(v): return isinstance(v,(int,float)) and math.isfinite(v)
def summarize(h,n):
    size=n*24
    def series(k): return h.get(k,[])[:size]
    def total(k):
        a=series(k)
        return round(sum(a),2) if len(a)==size and all(map(valid,a)) else None
    def bounds(k):
        a=[v for v in series(k) if valid(v)]
        return [round(min(a)*3.28084),round(max(a)*3.28084)] if a else None
    snow=total("snowfall"); rain=total("rain"); showers=total("showers")
    return {"snow_inches":round(snow/2.54,2) if snow is not None else None,
            "liquid_rain_and_showers_mm":round(rain+showers,2) if rain is not None and showers is not None else None,
            "freezing_level_ft_range":bounds("freezing_level_height"),
            "snow_level_ft_range":bounds("snowfall_height"),
            "valid_hours":{k:sum(map(valid,series(k))) for k in FIELDS}}
def main():
    results=[]; requests=0; stopped=False
    for name,lat,lon,base,top in RESORTS:
        for label,feet in [("base",base),("mid",(base+top)/2),("summit",top)]:
            row={"resort":name,"band":label,"requested_elevation_ft":feet}
            if stopped:
                row["error"]="Skipped after rate limit"
            else:
                q=urllib.parse.urlencode(dict(latitude=lat,longitude=lon,elevation=round(feet*.3048),hourly=",".join(FIELDS),forecast_days=7,timezone="auto"))
                try:
                    requests+=1
                    with urllib.request.urlopen("https://api.open-meteo.com/v1/forecast?"+q,timeout=30) as f: data=json.load(f)
                    h=data["hourly"]
                    row.update(returned_elevation_m=data.get("elevation"),units=data.get("hourly_units"),timezone=data.get("timezone"),hourly=h,days3=summarize(h,3),days7=summarize(h,7))
                except urllib.error.HTTPError as e:
                    row["error"]=f"HTTP {e.code}: "+e.read().decode()[:300]
                    if e.code==429: stopped=True
                except Exception as e: row["error"]=str(e)
                time.sleep(2)
            results.append(row)
    out={"requests_attempted":requests,"points":results}
    Path("pilot-results.json").write_text(json.dumps(out,indent=2))
    for r in results:
        print(r["resort"],r["band"],r.get("error",r.get("days7")))
    if any("error" in r for r in results): raise SystemExit(1)
if __name__=="__main__": main()
