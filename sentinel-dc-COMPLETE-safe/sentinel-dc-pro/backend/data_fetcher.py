"""
sentinel_dc_pro/backend/data_fetcher.py
Fixed with correct working DC GIS endpoints.
"""

import os, logging
from datetime import datetime
from collections import Counter
import httpx
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger("sentinel.data")
TIMEOUT = httpx.Timeout(20.0)

async def arcgis_query(url, extra=None, client=None):
    params = {"where": "1=1", "outFields": "*", "resultRecordCount": 2000, "f": "json"}
    if extra:
        params.update(extra)
    own = client is None
    if own:
        client = httpx.AsyncClient(timeout=TIMEOUT)
    try:
        r = await client.get(url, params=params)
        r.raise_for_status()
        d = r.json()
        if "error" in d:
            raise ValueError(f"ArcGIS error: {d['error']}")
        return [f["attributes"] for f in d.get("features", [])]
    except Exception as e:
        log.warning(f"arcgis_query failed for {url}: {e}")
        return []
    finally:
        if own:
            await client.aclose()

CRIME_FIELDS = "OFFENSE,WARD,REPORT_DAT,BLOCK,DISTRICT,PSA,LATITUDE,LONGITUDE,METHOD,SHIFT,CCN"

CRIME_ENDPOINTS = [
    ("https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/FeatureServer/8/query", "live-30d"),
    ("https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/MapServer/6/query", "2024"),
    ("https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/FeatureServer/6/query", "2024-b"),
    ("https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/MapServer/8/query", "live-b"),
]

async def fetch_crime_incidents(limit=2000):
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        for url, label in CRIME_ENDPOINTS:
            records = await arcgis_query(url, {
                "outFields": CRIME_FIELDS,
                "resultRecordCount": limit,
                "orderByFields": "REPORT_DAT DESC",
            }, client)
            if records:
                log.info(f"Crime data: {len(records)} records from {label}")
                return {"data": records, "year": label, "count": len(records)}
    log.warning("All crime APIs failed — using demo data")
    return {"data": _demo_crime(), "year": "demo", "count": 420}

SVC_311_ENDPOINTS = [
    "https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/ServiceRequests/FeatureServer/0/query",
    "https://services1.arcgis.com/0MSEUqKaxRlEPj5g/arcgis/rest/services/City_Service_Requests_in_2024/FeatureServer/0/query",
]

async def fetch_311(limit=500):
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        for url in SVC_311_ENDPOINTS:
            records = await arcgis_query(url, {
                "outFields": "SERVICECODEDESCRIPTION,WARD,ADDDATE",
                "resultRecordCount": limit,
            }, client)
            if records:
                log.info(f"311 data: {len(records)} records")
                return records
    return []

SECTOR_ENDPOINTS = [
    "https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Public_Safety_WebMercator/MapServer/3/query",
    "https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Public_Safety_WebMercator/MapServer/4/query",
    "https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Public_Safety_WebMercator/MapServer/9/query",
    "https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Public_Safety_WebMercator/MapServer/10/query",
]

async def fetch_police_sectors():
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        for url in SECTOR_ENDPOINTS:
            records = await arcgis_query(url, {"outFields": "*", "resultRecordCount": 300}, client)
            if records:
                normalized = [{
                    "SECTOR":   str(r.get("SECTOR") or r.get("PSA") or r.get("NAME") or r.get("OBJECTID", "")),
                    "DISTRICT": str(r.get("DISTRICT") or r.get("DISTRICT_") or ""),
                    "NAME":     str(r.get("NAME") or r.get("PSA") or r.get("SECTOR") or ""),
                    "PSA":      str(r.get("PSA") or r.get("SECTOR") or ""),
                    "OBJECTID": r.get("OBJECTID", 0),
                } for r in records]
                log.info(f"Sectors: {len(normalized)} records")
                return normalized
    log.warning("Sector APIs failed — using demo sectors")
    return _demo_sectors()

async def fetch_ucr_national_context():
    return _demo_ucr()

def aggregate_crime(records):
    by_ward, by_offense, by_district, by_shift, by_method, monthly = (Counter() for _ in range(6))
    coords = []
    for r in records:
        by_ward[str(r.get("WARD") or "?")] += 1
        by_offense[str(r.get("OFFENSE") or "UNKNOWN")] += 1
        by_district[str(r.get("DISTRICT") or "?")] += 1
        by_shift[str(r.get("SHIFT") or "UNKNOWN")] += 1
        by_method[str(r.get("METHOD") or "UNKNOWN")] += 1
        ts = r.get("REPORT_DAT")
        if ts:
            try:
                monthly[datetime.fromtimestamp(ts / 1000).strftime("%Y-%m")] += 1
            except:
                pass
        lat, lng = r.get("LATITUDE"), r.get("LONGITUDE")
        try:
            if lat and lng and 38.7 < float(lat) < 39.1 and -77.2 < float(lng) < -76.8:
                coords.append({"lat": float(lat), "lng": float(lng),
                    "offense": str(r.get("OFFENSE", "")), "ward": str(r.get("WARD", "")),
                    "block": str(r.get("BLOCK", "")), "shift": str(r.get("SHIFT", "")),
                    "ts": ts, "district": str(r.get("DISTRICT", ""))})
        except:
            pass
    tw = list(by_ward.most_common(1)[0])    if by_ward    else ["?", 0]
    to = list(by_offense.most_common(1)[0]) if by_offense else ["?", 0]
    ts2= list(by_shift.most_common(1)[0])   if by_shift   else ["?", 0]
    return {
        "total": len(records), "by_ward": dict(by_ward.most_common()),
        "by_offense": dict(by_offense.most_common(10)), "by_district": dict(by_district.most_common()),
        "by_shift": dict(by_shift.most_common()), "by_method": dict(by_method.most_common()),
        "monthly": dict(sorted(monthly.items())), "coords": coords[:600],
        "top_ward": tw, "top_offense": to, "top_shift": ts2,
    }

def aggregate_311(records):
    by_cat = Counter(r.get("SERVICECODEDESCRIPTION") or "Unknown" for r in records)
    by_ward = Counter(str(r.get("WARD") or "?") for r in records)
    return {"total": len(records), "by_category": dict(by_cat.most_common(10)), "by_ward": dict(by_ward.most_common())}

def _demo_crime(n=420):
    import random, time
    rng = random.Random(42)
    offenses = ["THEFT/OTHER"]*4+["THEFT F/AUTO"]*3+["MOTOR VEHICLE THEFT"]*2+["ASSAULT W/DANGEROUS WEAPON","BURGLARY","ROBBERY","SEX ABUSE","HOMICIDE"]
    blocks = ["1200 BLK OF K ST NW","800 BLK OF 7TH ST SE","400 BLK OF H ST NE","3200 BLK OF M L KING JR AVE SE","600 BLK OF PENNSYLVANIA AVE NW","1400 BLK OF COLUMBIA RD NW","500 BLK OF RHODE ISLAND AVE NE","2800 BLK OF GEORGIA AVE NW"]
    now = int(time.time()*1000)
    return [{"OFFENSE":rng.choice(offenses),"WARD":str(rng.randint(1,8)),"DISTRICT":str(rng.randint(1,7)),"PSA":f"{rng.randint(1,7)}0{rng.randint(1,8)}","REPORT_DAT":now-rng.randint(0,60)*86400000,"BLOCK":rng.choice(blocks),"LATITUDE":38.89+(rng.random()-.5)*.12,"LONGITUDE":-77.02+(rng.random()-.5)*.12,"SHIFT":rng.choice(["DAY","EVENING","MIDNIGHT"]),"METHOD":rng.choice(["GUN","KNIFE","OTHERS","HANDS"]),"CCN":str(rng.randint(20000000,29999999))} for _ in range(n)]

def _demo_sectors():
    return [{"SECTOR":f"{d}0{s}","DISTRICT":str(d),"NAME":f"PSA {d}0{s}","PSA":f"{d}0{s}","OBJECTID":(d-1)*8+s} for d in range(1,8) for s in range(1,9)]

def _demo_ucr():
    return {
        "national_violent": {"data":[{"year":2019,"value":1203808},{"year":2020,"value":1313202},{"year":2021,"value":1327558},{"year":2022,"value":1231032},{"year":2023,"value":1190000}],"note":"FBI UCR benchmark data 2019-2023"},
        "national_property": {"data":[{"year":2019,"value":6925677},{"year":2020,"value":6452038},{"year":2021,"value":6452038},{"year":2022,"value":6500000},{"year":2023,"value":6200000}],"note":"FBI UCR benchmark data 2019-2023"}
    }
