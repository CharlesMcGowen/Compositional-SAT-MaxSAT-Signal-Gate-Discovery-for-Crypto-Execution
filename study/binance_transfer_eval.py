#!/usr/bin/env python3
"""Held-out Binance transfer diagnostic; no quotes, fills, or net P&L."""
import argparse, bisect, csv, json, math, zipfile
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

START=int(datetime(2026,11,25,20,tzinfo=timezone.utc).timestamp())
END=int(datetime(2026,11,26,18,tzinfo=timezone.utc).timestamp())
SYMBOL={"XBTUSD":"BTCUSDT","XDGUSD":"DOGEUSDT"}
def utc(s):
    return datetime.strptime(s,"%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
def read_zip_csv(path):
    def rows():
        with zipfile.ZipFile(path) as z:
            with z.open(z.namelist()[0]) as f:
                reader=csv.reader((line.decode("utf-8","replace") for line in f))
                yield next(reader)
                yield from reader
    return iter(rows())
def load_pair(root,pair):
    symbol=SYMBOL.get(pair,pair[:-3]+"USDT")
    trades=[]
    depth={}
    missing=[]
    for day in ("2026-11-25","2026-11-26"):
        for kind in ("aggTrades","bookDepth"):
            path=root/kind/symbol/f"{symbol}-{kind}-{day}.zip"
            if not path.exists():
                missing.append(str(path)); continue
            reader=read_zip_csv(path); header=next(reader); rows=reader
            if kind=="aggTrades":
                ix={k:header.index(k) for k in ("price","quantity","transact_time","is_buyer_maker")}
                for row in rows:
                    ms=int(row[ix["transact_time"]]); sec=ms/1000.
                    if START-60<=sec<END+60:
                        usd=float(row[ix["price"]])*float(row[ix["quantity"]])
                        sell=row[ix["is_buyer_maker"]].strip().lower()=="true"
                        trades.append((sec,float(row[ix["price"]]),0. if sell else usd,usd if sell else 0.))
            else:
                ix={k:header.index(k) for k in ("timestamp","percentage","notional")}
                for row in rows:
                    sec=utc(row[ix["timestamp"]])
                    if START-60<=sec<END+60:
                        depth.setdefault(sec,{})[float(row[ix["percentage"]])]=float(row[ix["notional"]])
    trades.sort(key=lambda x:x[0])
    ta=np.array([x[0] for x in trades]); prices=np.array([x[1] for x in trades])
    buys=np.array([x[2] for x in trades]); sells=np.array([x[3] for x in trades])
    return symbol,ta,prices,buys,sells,depth,missing

def quality(pair,symbol,ta,prices,depth,missing):
    snapshots=[(t,d) for t,d in sorted(depth.items()) if START<=t<END]
    bands=set().union(*(d.keys() for _,d in snapshots)) if snapshots else set()
    expected=int((END-START)/30)
    selected=[]
    for band in (-.5,.5,-1.0,1.0,-5.0,5.0):
        values=[d.get(band) for _,d in snapshots if band in d]
        selected.append({"band_pct":band,"n":len(values),"distinct":len(set(values)),
                         "constant_fraction":(1-len(set(values))/len(values)) if values else None})
    return {"pair":pair,"symbol":symbol,"trades_in_window":int(np.sum((ta>=START)&(ta<END))),
      "first_trade_price":float(prices[np.searchsorted(ta,START)]) if np.searchsorted(ta,START)<len(prices) else None,
      "last_trade_price":float(prices[max(0,np.searchsorted(ta,END,side="left")-1)]) if len(prices) and np.searchsorted(ta,START)<len(prices) else None,
      "depth_snapshots":len(snapshots),"expected_30s_snapshots":expected,
      "snapshot_coverage":len(snapshots)/expected if expected else None,
      "observed_bands_pct":sorted(bands),"band_quality":selected,"missing_files":missing}

def response(gate,pair,ta,prices,buys,sells,depth):
    snaps=[(t,d) for t,d in sorted(depth.items()) if START+60<=t<END]
    entries=[]; exits=[]; in_pos=False; prev_buy=prev_sell=False; entry=None
    prior_depth_ratio=None; prior_depth_time=None
    for t,d in snaps:
        buy_i=np.searchsorted(ta,t,side="left")
        def flow(window):
            left=np.searchsorted(ta,t-window,side="left")
            b=buys[left:buy_i].sum(); s=sells[left:buy_i].sum()
            return (b-s)/(b+s+1.)
        f10,f30=flow(10),flow(30)
        matched=next(((d.get(-band),d.get(band)) for band in (.5,1.0,5.0)
                      if d.get(-band) is not None and d.get(band) is not None),None)
        if matched is None: continue
        lo,hi=matched
        if not np.isfinite(lo+hi): continue
        depth_ratio=math.log((lo+1.)/(hi+1.))
        slope=(depth_ratio-prior_depth_ratio if prior_depth_ratio is not None
               and prior_depth_time is not None and t-prior_depth_time==30 else None)
        prior_depth_ratio=depth_ratio; prior_depth_time=t
        flow_value=f10 if gate["flow_window_s"]==10 else f30
        buy_now=(flow_value>=gate["flow_threshold"]
                 and (gate["depth_threshold"] is None or depth_ratio>=gate["depth_threshold"])
                 and (gate.get("entry_slope_threshold") is None
                      or (slope is not None and slope>=gate["entry_slope_threshold"])))
        key={"flow10":f10,"flow30":f30,"depth_ratio":depth_ratio,"depth_slope_30s":slope}[gate["exit_feature"]]
        sell_now=key is not None and key<=gate["exit_threshold"]
        if buy_now and not prev_buy and not in_pos:
            pi=np.searchsorted(ta,t,side="right")
            if pi<len(ta):
                entry={"signal_time":t,"fill_time":float(ta[pi]),"entry_trade_price":float(prices[pi]),
                       "flow_ratio":float(flow_value),"depth_log_ratio":float(depth_ratio),
                       "depth_slope_30s":float(slope) if slope is not None else None,
                       "spread_cap_applied":False}
                in_pos=True; entries.append(entry)
        elif sell_now and not prev_sell and in_pos:
            pi=np.searchsorted(ta,t,side="right")
            if pi<len(ta):
                px=float(prices[pi]); ret=px/entry["entry_trade_price"]-1
                exits.append({**entry,"exit_signal_time":t,"exit_trade_time":float(ta[pi]),
                    "exit_trade_price":px,"gross_trade_price_return":ret})
                in_pos=False; entry=None
        prev_buy,prev_sell=buy_now,sell_now
    return {"pair":pair,"buy_pulses":len(entries),"closed_trade_price_responses":len(exits),
      "unclosed_at_end":int(in_pos),"gross_trade_price_returns":[x["gross_trade_price_return"] for x in exits],
      "trades":exits,"spread_cap_checked":False,
      "limitation":"partial-condition transfer diagnostic only: the entry slope is applied where available, but the Kraken spread-cap condition cannot be evaluated because historical BBO is unavailable. Binance depth bands differ from Kraken L1; prices are prints; fills, latency, fees and net P&L are not validated. These are not exact gate executions."}

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--root",required=True); ap.add_argument("--kraken-results")
    ap.add_argument("--out",required=True); x=ap.parse_args()
    root=Path(x.root); manifest=json.loads((root/"manifest.json").read_text())
    result={"venue":"Binance USD-M futures","test_window_utc":[START,END],
      "license":"Binance Vision Terms v1.0 (last updated 2026-08-26) and CC BY-NC-SA 4.0; non-commercial research only",
      "attribution":"Contains data from Binance Vision, accessed 2026-12-01. Licensed under CC BY-NC-SA 4.0.",
      "data_limitation":"No historical BBO/bookTicker in this interval; no spread cap, queue, latency, fill or net P&L is evaluated.",
      "pairs":{},"selected_gate_transfer":{}}
    loaded={}
    for pair in manifest["holdout_pairs"]:
        symbol,ta,prices,buy,sell,depth,missing=load_pair(root,pair)
        loaded[pair]=(ta,prices,buy,sell,depth)
        result["pairs"][pair]=quality(pair,symbol,ta,prices,depth,missing)
    if x.kraken_results:
        kr=json.loads(Path(x.kraken_results).read_text())
        for method,selected in kr.get("selected",{}).items():
            if "gate" not in selected:
                result["selected_gate_transfer"][method]={"status":"no_gate_available"}
                continue
            gate=selected["gate"]; rows=[]
            for pair,(ta,prices,buy,sell,depth) in loaded.items():
                rows.append(response(gate,pair,ta,prices,buy,sell,depth))
            vals=[v for row in rows for v in row["gross_trade_price_returns"]]
            result["selected_gate_transfer"][method]={"selected_status":selected.get("status"),
              "evidence_eligible_on_Kraken":bool(selected.get("evidence_eligible",False)),
              "gate_id":selected["gate_id"],"gate":gate,
              "pairs":rows,"closed_responses":len(vals),
              "mean_gross_trade_price_return":float(np.mean(vals)) if vals else None,
              "median_gross_trade_price_return":float(np.median(vals)) if vals else None,
              "win_fraction_before_costs":float(np.mean(np.array(vals)>0)) if vals else None,
              "spread_cap_checked":False}
    Path(x.out).parent.mkdir(parents=True,exist_ok=True)
    Path(x.out).write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps({"out":x.out,"pairs":{p:{"trades":v["trades_in_window"],"depth_snapshots":v["depth_snapshots"],"coverage":v["snapshot_coverage"]} for p,v in result["pairs"].items()},
      "transfer":{k:{"closed":v.get("closed_responses"),"mean_gross":v.get("mean_gross_trade_price_return")} for k,v in result["selected_gate_transfer"].items()}},default=str),flush=True)
if __name__=="__main__": main()
