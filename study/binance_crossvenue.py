#!/usr/bin/env python3
"""Fetch checksum-audited Binance USD-M cross-venue diagnostic archives.

Raw exchange files are stored outside this repository. This script does not
compute executable P&L because the archive lacks historical BBO and queue data.
"""
import argparse, hashlib, json, time, urllib.error, urllib.request, zipfile
from datetime import datetime, timezone
from pathlib import Path

PAIRS = ["XBTUSD","ETHUSD","SOLUSD","XRPUSD","ADAUSD","XDGUSD","LINKUSD","AVAXUSD","LTCUSD","DOTUSD","BCHUSD","ETCUSD","UNIUSD","AAVEUSD","TRXUSD","SUIUSD","SHIBUSD","NEARUSD","ATOMUSD","FILUSD","ARBUSD","OPUSD","INJUSD","TONUSD","WIFUSD"]
def holdouts():
    import hashlib
    return sorted(PAIRS,key=lambda p:hashlib.sha256(("pair-holdout-v1:"+p).encode()).hexdigest())[:5]
def sha(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()
def get(url,timeout=60):
    req=urllib.request.Request(url,headers={"User-Agent":"research-reproducibility/1.0"})
    return urllib.request.urlopen(req,timeout=timeout)
def download(url,dest):
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() and dest.stat().st_size:
        return {"status":"cached","bytes":dest.stat().st_size,"sha256":sha(dest)}
    part=dest.with_suffix(dest.suffix+".part")
    h=hashlib.sha256(); size=0
    try:
        with get(url,180) as response, open(part,"wb") as out:
            while True:
                chunk=response.read(1024*1024)
                if not chunk: break
                out.write(chunk); h.update(chunk); size+=len(chunk)
        part.replace(dest)
        return {"status":"downloaded","bytes":size,"sha256":h.hexdigest()}
    except urllib.error.HTTPError as e:
        part.unlink(missing_ok=True)
        return {"status":"http_error","code":e.code,"url":url}
    except Exception as e:
        part.unlink(missing_ok=True)
        return {"status":"error","error":str(e),"url":url}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--root",required=True)
    ap.add_argument("--dates",nargs="+",default=["2026-11-25","2026-11-26"])
    x=ap.parse_args(); root=Path(x.root); root.mkdir(parents=True,exist_ok=True)
    symbols={"XBTUSD":"BTCUSDT","XDGUSD":"DOGEUSDT"}
    for p in holdouts():
        symbols.setdefault(p,p[:-3]+"USDT")
    rows=[]
    base="https://data.binance.vision/data/futures/um/daily"
    for pair in holdouts():
        symbol=symbols[pair]
        for day in x.dates:
            for kind in ("aggTrades","bookDepth"):
                name=f"{symbol}-{kind}-{day}.zip"
                url=f"{base}/{kind}/{symbol}/{name}"
                local=root/kind/symbol/name
                print("fetch",pair,symbol,kind,day,flush=True)
                rec=download(url,local); rec.update({"pair":pair,"symbol":symbol,"kind":kind,"date":day,"url":url})
                if rec.get("status") in ("downloaded","cached"):
                    chk_urls=[url+".CHECKSUM",url.replace(".zip",".CHECKSUM")]
                    for chk_url in dict.fromkeys(chk_urls):
                        cr=download(chk_url,local.with_suffix(local.suffix+".checksum"))
                        if cr.get("status") in ("downloaded","cached"):
                            txt=local.with_suffix(local.suffix+".checksum").read_text(errors="replace").strip()
                            token=txt.split()[0] if txt else ""
                            rec["checksum_file_sha256"]=cr.get("sha256")
                            rec["checksum_expected"]=token.lower() if len(token)==64 else None
                            rec["checksum_verified"]=rec["checksum_expected"]==rec["sha256"]
                            break
                    try:
                        with zipfile.ZipFile(local) as zf:
                            rec["members"]=zf.namelist()
                            member=zf.namelist()[0]
                            with zf.open(member) as f:
                                rec["sample_lines"]=[f.readline().decode("utf-8","replace").strip() for _ in range(4)]
                    except Exception as e:
                        rec["zip_error"]=str(e)
                rows.append(rec)
                print(json.dumps(rec),flush=True)
    manifest={"venue":"Binance USD-M futures","scope":"five preregistered pair holdouts; Nov 25-26 2026",
      "license":"Binance Vision Terms v1.0 (last updated 2026-08-26) and CC BY-NC-SA 4.0; non-commercial research only; raw files are not included in this repo",
      "attribution":"Contains data from Binance Vision, accessed 2026-12-01. Licensed under CC BY-NC-SA 4.0.",
      "limitations":["bookDepth is 30-second percent-band depth, not per-level L2",
        "historical BBO/bookTicker archive unavailable for the test interval",
        "cannot validate spread, fill, queue position, or executable net P&L"],
      "holdout_pairs":holdouts(),"files":rows,"created_utc":datetime.now(timezone.utc).isoformat()}
    with open(root/"manifest.json","w",encoding="utf-8") as f: json.dump(manifest,f,indent=2)
    print("MANIFEST",root/"manifest.json",flush=True)
if __name__=="__main__": main()
