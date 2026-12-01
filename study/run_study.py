#!/usr/bin/env python3
"""Causal grammar-vs-MoE gate study; paper research only, no exchange orders."""
import argparse, hashlib, itertools, json, math, os, platform, random, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

try:
    import resource
except ImportError:  # Windows does not provide resource.getrusage.
    resource = None

PAIRS = ["XBTUSD","ETHUSD","SOLUSD","XRPUSD","ADAUSD","XDGUSD","LINKUSD","AVAXUSD","LTCUSD","DOTUSD","BCHUSD","ETCUSD","UNIUSD","AAVEUSD","TRXUSD","SUIUSD","SHIBUSD","NEARUSD","ATOMUSD","FILUSD","ARBUSD","OPUSD","INJUSD","TONUSD","WIFUSD"]
FIELDS = ["bid","ask","bid_qty","ask_qty","buy","sell","trades","last_ts"]
STEP, ORDER_USD, TAKER_FEE, MAKER_FEE = 2, 750.0, .006, .003
MAX_FILL_LATENCY_SECONDS = 4
DEFAULT_FILL_PERCENTAGES, TUNING_FILL_FRACTION = (25.,55.,100.), .55
PURGE_SECONDS = 60
BLOCK, BOOTSTRAPS, SEED = 21600, 10000, 20261130
GRID_VALUES = {
    "flow_window_s": (10, 30), "flow_threshold": (.10, .20, .30, .45),
    "depth_threshold": (None, .15, .30, .45, .60),
    "entry_slope_threshold": (None, .02, .04, .08, .16),
    "spread_cap_bps": (25, 40, 60, 90, 120),
    "exit_feature": ("flow10", "flow30", "depth_ratio", "depth_slope_30s"),
    "exit_threshold": (-.10, -.20, -.35, -.50),
}
def ts(y,m,d,h): return int(datetime(y,m,d,h,tzinfo=timezone.utc).timestamp())
TRAIN_START, TRAIN_END, VAL_END, TEST_END = ts(2026,11,22,4),ts(2026,11,24,22),ts(2026,11,25,20),ts(2026,11,26,18)

def sha(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for b in iter(lambda:f.read(4*1024*1024),b""): h.update(b)
    return h.hexdigest()
def canon(g): return json.dumps(g,sort_keys=True,separators=(",",":"))
def gid(g): return hashlib.sha256(canon(g).encode()).hexdigest()[:12]

def load(paths):
    parts={k:[] for k in FIELDS}; grids=[]; meta=[]
    for path in paths:
        z=np.load(path,allow_pickle=True); m=json.loads(str(z["metadata"].item()))
        p=m["pairs"]; miss=[x for x in PAIRS if x not in p]
        if miss: raise ValueError(f"Missing required pairs in {path}: {miss}")
        if int(m["step"])!=STEP: raise ValueError("Archive cadence differs from frozen protocol")
        start,end=int(m["start"]),int(m["end"])
        if z["bid"].shape[0]!=(end-start)//STEP: raise ValueError("Archive rows disagree with timestamps")
        grids.append(np.arange(start,end,STEP,dtype=np.int64))
        meta.append({"path":path,"sha256":sha(path),"start":start,"end":end,"rows":z["bid"].shape[0],"pairs":len(p)})
        ix=[p.index(x) for x in PAIRS]
        for k in FIELDS: parts[k].append(np.asarray(z[k][:,ix],dtype=np.float64))
        z.close()
    for a,b in zip(meta,meta[1:]):
        if a["end"]!=b["start"]: raise ValueError("Archive windows are not contiguous")
    t=np.concatenate(grids)
    if np.any(np.diff(t)!=STEP): raise ValueError("Timestamp gap in combined sample grid")
    return t,{k:np.concatenate(v,axis=0) for k,v in parts.items()},{"segments":meta,"pair_order":PAIRS}

def rsum(x,w):
    x=np.nan_to_num(x,nan=0.,posinf=0.,neginf=0.)
    cs=np.r_[0.,np.cumsum(x,dtype=np.float64)]
    o=np.full(len(x),np.nan); o[w-1:]=cs[w:]-cs[:-w]; return o

def rolling_mad(x,w):
    out=np.full(len(x),np.nan); counts=np.zeros(len(x),dtype=np.int16)
    if len(x)<w: return out,counts
    windows=np.lib.stride_tricks.sliding_window_view(x,w)
    finite=np.isfinite(windows); n=finite.sum(axis=1); keep=n>=math.ceil(.8*w)
    counts[w-1:]=n
    if np.any(keep):
        med=np.nanmedian(np.where(finite[keep],windows[keep],np.nan),axis=1)
        dev=np.abs(windows[keep]-med[:,None])
        mad=np.nanmedian(dev,axis=1)
        out[np.flatnonzero(keep)+w-1]=1.4826*mad
    return out,counts

def features(t,raw):
    out={}
    for j,p in enumerate(PAIRS):
        b,a,bq,aq=(raw[k][:,j] for k in ("bid","ask","bid_qty","ask_qty"))
        buy,sell=raw["buy"][:,j],raw["sell"][:,j]
        trade_count=raw["trades"][:,j]
        qr=raw["last_ts"][:,j].copy()
        if np.nanmax(qr,initial=0)>1e12: qr/=1000.
        v=np.isfinite(b)&np.isfinite(a)&np.isfinite(bq)&np.isfinite(aq)&(b>0)&(a>b)&(bq>0)&(aq>0)
        # The archive's dedicated receive-time field is empty. last_ts is the
        # recorder's last event timestamp within each 2-second sample bin, so
        # compare it with the bin end and label this only as a freshness proxy.
        age=np.where(np.isfinite(qr)&(qr>1e9),t+STEP-qr,np.inf)
        age[(age<0)|(age>86400)]=np.inf
        fresh=v&(age<=4.)
        mid=(b+a)/2
        spr=np.where(v&(mid>0),10000*(a-b)/mid,np.nan)
        bd=np.where(v,b*bq,np.nan); ad=np.where(v,a*aq,np.nan)
        depth=np.log((bd+1)/(ad+1))
        b10,s10=rsum(buy,5),rsum(sell,5); b30,s30=rsum(buy,15),rsum(sell,15)
        f10=(b10-s10)/(b10+s10+1); f30=(b30-s30)/(b30+s30+1)
        trade_obs=np.isfinite(buy)&np.isfinite(sell)&np.isfinite(trade_count)
        trade_obs_n_10s=rsum(trade_obs.astype(float),5)
        trade_obs_n_30s=rsum(trade_obs.astype(float),15)
        trade_rate_30s=rsum(trade_count,15)/30.
        trade_rate_30s[trade_obs_n_30s<15]=np.nan
        f10[trade_obs_n_10s<5]=np.nan
        f30[trade_obs_n_30s<15]=np.nan
        logret=np.full(len(t),np.nan)
        logret[1:]=np.diff(np.log(np.where(v,mid,np.nan)))
        vol_mad_30s,vol_mad_n_30s=rolling_mad(logret,15)
        slope=np.full(len(t),np.nan); slope[15:]=depth[15:]-depth[:-15]
        ready=fresh&(rsum(fresh.astype(float),15)>=15)&np.isfinite(f10)&np.isfinite(f30)&np.isfinite(slope)
        stale_run=np.zeros(len(t),dtype=np.int32)
        bad=(~fresh).astype(np.int8)
        for i in range(1,len(t)): stale_run[i]=stale_run[i-1]+1 if bad[i] else 0
        out[p]={"bid":b,"ask":a,"mid":mid,"spread":spr,"bd":bd,"ad":ad,"depth":depth,
                "f10":f10,"f30":f30,"slope":slope,"age":age,"event_ts":qr,
                "trade_rate_30s":trade_rate_30s,"trade_obs_n_10s":trade_obs_n_10s,
                "trade_obs_n_30s":trade_obs_n_30s,"vol_mad_30s":vol_mad_30s,
                "vol_mad_n_30s":vol_mad_n_30s,"fresh":fresh,"ready":ready,
                "long_gap":stale_run>=30}
    return out

def entry(g,f):
    flow=f["f10"] if g["flow_window_s"]==10 else f["f30"]
    m=f["ready"]&(flow>=g["flow_threshold"])&(f["spread"]<=g["spread_cap_bps"])
    if g["depth_threshold"] is not None: m &= f["depth"]>=g["depth_threshold"]
    if g["entry_slope_threshold"] is not None: m &= f["slope"]>=g["entry_slope_threshold"]
    return m
def exit_(g,f):
    key={"flow10":"f10","flow30":"f30","depth_ratio":"depth","depth_slope_30s":"slope"}[g["exit_feature"]]
    return f["ready"]&(f[key]<=g["exit_threshold"])
def crosses(m):
    prev=np.zeros_like(m,dtype=bool); prev[1:]=m[:-1]; return m&~prev

def next_fresh_quote(f,t,signal_index,hi):
    max_steps=math.ceil(MAX_FILL_LATENCY_SECONDS/STEP)
    for n in range(signal_index+1,min(hi,signal_index+1+max_steps)):
        if t[n]-t[signal_index]>MAX_FILL_LATENCY_SECONDS: break
        if f["fresh"][n]: return n
    return None

def simulate(pair,g,f,t,lo,hi,fill_fraction,mode="taker"):
    buy_ev, sell_ev=crosses(entry(g,f)),crosses(exit_(g,f))
    ix=np.flatnonzero((buy_ev|sell_ev)&(np.arange(len(t))>=lo)&(np.arange(len(t))<hi))
    passive=mode=="maker"; fee=MAKER_FEE if passive else TAKER_FEE
    buy_px,buy_depth=("bid","bd") if passive else ("ask","ad")
    sell_px,sell_depth=("ask","ad") if passive else ("bid","bd")
    pos=None; last_flat=lo-10**9; closed=[]; censored=[]; orders_submitted=0; unfilled=0; unfilled_usd=0.; partial=0
    gap_prefix=np.cumsum(f["long_gap"].astype(np.int32))
    for i in ix:
        if pos is not None and gap_prefix[i]>pos["gap_count"]:
            censored.append({"pair":pair,"gate_id":gid(g),"entry_time":pos["entry_time"],
                "censor_time":int(t[i]),"reason":"recorder_gap_over_60s","marked_unrealized_usd":None,
                "partial_realized_net_usd":pos["net"],"remaining_qty":pos["qty"],
                "execution_legs":pos["entry_executions"]+pos["exit_executions"]})
            pos=None; last_flat=i
        if pos is None:
            if not buy_ev[i] or i-last_flat<15: continue
            orders_submitted+=1; requested=ORDER_USD
            n=next_fresh_quote(f,t,i,hi)
            if n is None:
                unfilled+=1; unfilled_usd+=requested; continue
            assumed_target=requested*fill_fraction
            depth=max(0.,float(f[buy_depth][n])); fill=min(assumed_target,depth)
            if fill+1e-9<requested: unfilled+=1; unfilled_usd+=requested-fill; partial+=int(fill>0)
            if not np.isfinite(fill) or fill<=0: continue
            px=float(f[buy_px][n]); qty=fill/px
            pos={"qty":qty,"cost":fill,"fee_left":fill*fee,"entry_time":int(t[n]),
                "entry_index":n,"entry_signal_time":int(t[i]),"entry_px":px,"entry_mid":float(f["mid"][n]),
                "entry_requested":requested,"entry_fill":fill,"exit_requested":0.,"exit_fill":0.,
                "entry_trade_rate_30s":float(f["trade_rate_30s"][n]),
                "entry_trade_obs_n_30s":int(f["trade_obs_n_30s"][n]),
                "entry_vol_mad_30s":float(f["vol_mad_30s"][n]),"entry_vol_mad_n_30s":int(f["vol_mad_n_30s"][n]),
                "entry_event_ts":float(f["event_ts"][n]) if np.isfinite(f["event_ts"][n]) else None,
                "entry_executions":[{"side":"buy","signal_reason":"buy_gate_crossing","signal_time":int(t[i]),"fill_time":int(t[n]),
                  "fill_delay_seconds":int(t[n]-t[i]),"requested_usd":requested,
                  "assumed_fill_percent":fill_fraction*100,"filled_usd":fill,"fill_fraction_of_order":fill/requested,
                  "fill_price":px,"fee_usd":fill*fee,"realized_net_usd":None,"exit_reason":None,
                  "visible_l1_notional_usd":depth,"event_ts":float(f["event_ts"][n]) if np.isfinite(f["event_ts"][n]) else None,
                  "signal_event_ts":float(f["event_ts"][i]) if np.isfinite(f["event_ts"][i]) else None,
                  "recv_ts":None,"window_end_ts":int(t[n]+STEP),"quote_age_ms":float(f["age"][n]*1000),
                  "spread_bps":float(f["spread"][n]),"trade_rate_30s":float(f["trade_rate_30s"][n]),
                  "trade_obs_n_30s":int(f["trade_obs_n_30s"][n]),"vol_mad_30s":float(f["vol_mad_30s"][n]),
                  "vol_mad_n_30s":int(f["vol_mad_n_30s"][n]),"data_quality":"2s_sample_fresh_quote_within_4s_l1_capped_assumption"}],"exit_executions":[],
                "entry_spread":float(f["spread"][n]),
                "entry_quote_age_ms":float(f["age"][n]*1000),"entry_l1_depth_usd":float(f[buy_depth][n]),
                "exit_fee":0.,"net":0.,"gross_mid_value":0.,"exit_qty":0.,
                "exit_reasons":[],"gap_count":int(gap_prefix[n])}
        elif sell_ev[i]:
            orders_submitted+=1
            n=next_fresh_quote(f,t,i,hi)
            if n is None:
                unfilled+=1; unfilled_usd+=pos["qty"]*float(f[sell_px][i]); continue
            px=float(f[sell_px][n]); depth=max(0.,float(f[sell_depth][n]))
            request=pos["qty"]*px; assumed_target=request*fill_fraction
            fill=min(assumed_target,depth,request)
            if fill+1e-9<request: unfilled+=1; unfilled_usd+=request-fill; partial+=int(fill>0)
            if not np.isfinite(fill) or fill<=0: continue
            q=min(pos["qty"],fill/px); ratio=q/pos["qty"]
            cost=pos["cost"]*ratio; entry_fee=pos["fee_left"]*ratio; out_fee=q*px*fee
            leg_net=q*px-out_fee-cost-entry_fee
            pos["net"]+=leg_net
            pos["exit_fee"]+=out_fee; pos["gross_mid_value"]+=q*float(f["mid"][n]); pos["exit_qty"]+=q
            pos["exit_requested"]+=request; pos["exit_fill"]+=q*px
            pos["exit_executions"].append({"side":"sell","signal_reason":g["exit_feature"],"signal_time":int(t[i]),"fill_time":int(t[n]),
              "fill_delay_seconds":int(t[n]-t[i]),"requested_usd":request,
              "assumed_fill_percent":fill_fraction*100,"filled_usd":q*px,"fill_fraction_of_order":q*px/request,
              "fill_price":px,"fee_usd":out_fee,"realized_net_usd":leg_net,
              "exit_reason":g["exit_feature"],"visible_l1_notional_usd":depth,
              "event_ts":float(f["event_ts"][n]) if np.isfinite(f["event_ts"][n]) else None,
              "signal_event_ts":float(f["event_ts"][i]) if np.isfinite(f["event_ts"][i]) else None,
              "recv_ts":None,"window_end_ts":int(t[n]+STEP),"quote_age_ms":float(f["age"][n]*1000),
              "spread_bps":float(f["spread"][n]),
              "trade_rate_30s":float(f["trade_rate_30s"][n]),"trade_obs_n_30s":int(f["trade_obs_n_30s"][n]),
              "vol_mad_30s":float(f["vol_mad_30s"][n]),"vol_mad_n_30s":int(f["vol_mad_n_30s"][n]),
              "data_quality":"2s_sample_fresh_quote_within_4s_l1_capped_assumption"})
            pos["cost"]-=cost; pos["fee_left"]-=entry_fee; pos["qty"]-=q
            pos["exit_reasons"].append(g["exit_feature"])
            if pos["qty"]*px<=.01:
                closed.append({"venue":"Kraken","pair":pair,"gate_id":gid(g),
                  "signal_time":pos["entry_signal_time"],"entry_time":pos["entry_time"],
                  "exit_signal_time":int(t[i]),"exit_time":int(t[n]),"entry_price":pos["entry_px"],
                  "exit_mid_vwap":pos["gross_mid_value"]/max(pos["exit_qty"],1e-12),
                  "requested_usd":pos["entry_requested"],"entry_requested_usd":pos["entry_requested"],
                  "filled_usd":pos["entry_fill"],"entry_filled_usd":pos["entry_fill"],
                  "assumed_fill_percent":fill_fraction*100,
                  "entry_fill_fraction_of_order":pos["entry_fill"]/pos["entry_requested"],
                  "exit_requested_usd":pos["exit_requested"],"exit_filled_usd":pos["exit_fill"],
                  "exit_fill_fraction_of_orders":pos["exit_fill"]/pos["exit_requested"] if pos["exit_requested"] else 0.,
                  "entry_executions":pos["entry_executions"],"exit_executions":pos["exit_executions"],
                  "entry_fee_usd":pos["entry_fill"]*fee,"fees_usd":pos["entry_fill"]*fee+pos["exit_fee"],
                  "spread_cost_usd":(pos["gross_mid_value"]-
                    pos["entry_mid"]*pos["entry_fill"]/pos["entry_px"]-pos["net"]-
                    pos["entry_fill"]*fee-pos["exit_fee"]),
                  "spread_bps":pos["entry_spread"],"quote_age_ms":pos["entry_quote_age_ms"],
                  "event_ts":pos["entry_event_ts"],"recv_ts":None,"window_end_ts":int(pos["entry_time"]+STEP),
                  "trade_rate_30s":pos["entry_trade_rate_30s"],"trade_obs_n_30s":pos["entry_trade_obs_n_30s"],
                  "vol_mad_30s":pos["entry_vol_mad_30s"],"vol_mad_n_30s":pos["entry_vol_mad_n_30s"],
                  "entry_l1_depth_usd":pos["entry_l1_depth_usd"],"exit_l1_depth_usd":depth,
                  "exit_fee_usd":pos["exit_fee"],"net_usd":pos["net"],
                  "gross_mid_edge_usd":pos["gross_mid_value"]-pos["entry_mid"]*pos["entry_fill"]/pos["entry_px"],
                  "hold_seconds":int(t[n]-pos["entry_time"]),"exit_reason":"|".join(pos["exit_reasons"]),
                  "realized_net_usd":pos["net"],"execution_mode":mode,"data_quality":"2s_sample_fresh_quote_within_4s_l1_capped_assumption",
                  "feed_integrity":"sampled freshness and 60s gap proxy only; reconnect/sequence logs unavailable"})
                pos=None; last_flat=n
    if pos is not None:
        n=hi-1; mtm=None
        if f["fresh"][n]:
            mtm=float(pos["qty"]*f[sell_px][n]-pos["cost"]-pos["fee_left"])
        gap_ix=np.flatnonzero(f["long_gap"][pos["entry_index"]:n+1])
        reason="recorder_gap_over_60s" if len(gap_ix) else "open_at_window_end"
        censor_time=int(t[pos["entry_index"]+gap_ix[0]]) if len(gap_ix) else int(t[n])
        censored.append({"pair":pair,"gate_id":gid(g),"entry_time":pos["entry_time"],
          "censor_time":censor_time,"reason":reason,"marked_unrealized_usd":mtm,
          "partial_realized_net_usd":pos["net"],"remaining_qty":pos["qty"],
          "execution_legs":pos["entry_executions"]+pos["exit_executions"]})
    return {"trades":closed,"censored":censored,"orders_submitted":orders_submitted,"unfilled_orders":unfilled,
            "unfilled_order_notional_usd":unfilled_usd,"partially_filled_orders":partial}

def score(g,pairs,fs,t,start,end,frac,mode="taker",keep=False):
    lo,hi=np.searchsorted(t,[start,end]).astype(int); trades=[]; cens=[]; orders=0; unfilled=0; unfilled_usd=0.; partial=0
    lo=min(hi,lo+math.ceil(PURGE_SECONDS/STEP))
    for p in pairs:
        r=simulate(p,g,fs[p],t,lo,hi,frac,mode); trades+=r["trades"]; cens+=r["censored"]; orders+=r["orders_submitted"]
        unfilled+=r["unfilled_orders"]; unfilled_usd+=r["unfilled_order_notional_usd"]; partial+=r["partially_filled_orders"]
    trades.sort(key=lambda x:(x["exit_time"],x["pair"]))
    pnl=np.array([x["net_usd"] for x in trades]); notion=np.array([x["filled_usd"] for x in trades])
    block0=start//BLOCK*BLOCK; nb=max(1,math.ceil((end-block0)/BLOCK)); bp=np.zeros(nb); bn=np.zeros(nb)
    for x in trades:
        k=min(nb-1,max(0,(x["exit_time"]-block0)//BLOCK)); bp[k]+=x["net_usd"]; bn[k]+=x["filled_usd"]
    br=np.divide(bp,bn,out=np.zeros_like(bp),where=bn>0)
    rng=np.random.default_rng(SEED+start%100003+end%99991); draws=rng.integers(0,nb,size=(BOOTSTRAPS,nb)); bm=br[draws].mean(axis=1)
    eq=np.cumsum(pnl); peaks=np.maximum.accumulate(np.r_[0.,eq])[1:] if len(eq) else np.array([])
    ret=float(pnl.sum()/notion.sum()) if notion.sum() else None
    entry_fees=float(sum(x["entry_fee_usd"] for x in trades))
    exit_fees=float(sum(x["exit_fee_usd"] for x in trades))
    fee_total=entry_fees+exit_fees
    spread_cost=float(sum(x["spread_cost_usd"] for x in trades))
    censored_partial_net=float(sum(x.get("partial_realized_net_usd",0.) for x in cens))
    fill_delays=[leg["fill_delay_seconds"] for trade in trades+cens
                 for leg in trade.get("entry_executions",[])+trade.get("exit_executions",[])]
    out={"gate_id":gid(g),"gate":g,"execution_mode":mode,"assumed_fill_percent":frac*100,"pairs":len(pairs),
      "completed_trades":len(trades),"wins":int(np.sum(pnl>0)),"win_rate":float(np.mean(pnl>0)) if len(pnl) else None,
      "pairs_traded":len({x["pair"] for x in trades}),"gross_mid_usd":float(sum(x["gross_mid_edge_usd"] for x in trades)),
      "spread_cost_usd":spread_cost,"spread_and_fee_drag_usd":spread_cost+fee_total,
      "entry_fees_usd":entry_fees,"exit_fees_usd":exit_fees,"fees_usd":fee_total,
      "net_usd":float(pnl.sum()),"filled_entry_notional_usd":float(notion.sum()),
      "net_return_on_filled_notional":ret,"mean_6h_block_return":float(br.mean()),
      "n_6h_blocks":int(nb),"n_6h_blocks_with_trades":int(np.sum(bn>0)),
      "lcb90_block_return":float(np.quantile(bm,.10)),
      "ci90_block_return":[float(np.quantile(bm,.05)),float(np.quantile(bm,.95))],
      "ci95_block_return":[float(np.quantile(bm,.025)),float(np.quantile(bm,.975))],
      "block_returns":[float(x) for x in br],"max_realized_drawdown_usd":float(np.max(peaks-eq)) if len(eq) else 0.,
      "censored_positions":len(cens),"censored_partial_realized_net_usd":censored_partial_net,
      "orders_submitted":orders,"unfilled_orders":unfilled,"partially_filled_orders":partial,
      "unfilled_order_notional_usd":float(unfilled_usd),
      "assumed_sample_to_fill_delay_seconds":{"n":len(fill_delays),
        "median":float(np.median(fill_delays)) if fill_delays else None,
        "p95":float(np.quantile(fill_delays,.95)) if fill_delays else None,
        "max":int(max(fill_delays)) if fill_delays else None},
      "early_evidence_only":len(trades)<20}
    if keep: out["trade_rows"],out["censored_rows"]=trades,cens
    return out

def grid():
    keys=tuple(GRID_VALUES)
    return [dict(zip(keys,values)) for values in itertools.product(*(GRID_VALUES[k] for k in keys))]
def sample_grid(n,seed,exclude=()):
    seen={canon(x) for x in exclude}; g=[x for x in grid() if canon(x) not in seen]; random.Random(seed).shuffle(g); return g[:n]
def valid_gate(x):
    try:
        g={"flow_window_s":int(x["flow_window_s"]),"flow_threshold":round(float(x["flow_threshold"]),4),
           "depth_threshold":None if x.get("depth_threshold") is None else round(float(x["depth_threshold"]),4),
           "spread_cap_bps":round(float(x["spread_cap_bps"]),2),"exit_feature":str(x["exit_feature"]),
           "entry_slope_threshold":None if x.get("entry_slope_threshold") is None else round(float(x["entry_slope_threshold"]),4),
           "exit_threshold":round(float(x["exit_threshold"]),4)}
        if g["flow_window_s"] not in (10,30) or not .05<=g["flow_threshold"]<=.60: return None
        if g["depth_threshold"] is not None and not .05<=g["depth_threshold"]<=.80: return None
        if g["entry_slope_threshold"] is not None and not 0.<=g["entry_slope_threshold"]<=.25: return None
        if not 10<=g["spread_cap_bps"]<=150 or g["exit_feature"] not in ("flow10","flow30","depth_ratio","depth_slope_30s"): return None
        if not -.80<=g["exit_threshold"]<=-.05: return None
        if any(g[k] not in values for k,values in GRID_VALUES.items()): return None
        return g
    except (KeyError,ValueError,TypeError): return None

def request_json(url,payload=None,timeout=360):
    data=None if payload is None else json.dumps(payload).encode()
    req=urllib.request.Request(url,data=data,headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=timeout) as r: return json.loads(r.read().decode())

def moe_candidates(model,api,warm,warm_scores,summary,target,request_timeout_seconds=3600,
                   max_consecutive_no_new=3):
    if max_consecutive_no_new < 1:
        raise ValueError("max_consecutive_no_new must be positive")
    base=list(warm); seen={canon(g) for g in base}; attempts=invalid=duplicates=malformed=0
    consecutive_parse_failures=0; consecutive_no_new=0; ph=[]; attempt_records=[]
    usage={"prompt_tokens":0,"generated_tokens":0,"inference_duration_ns":0,
           "model_load_duration_ns":0,"generation_wall_seconds":0.}
    tags=request_json(api.rstrip("/")+"/api/tags"); digest=next((m.get("digest") for m in tags.get("models",[]) if m.get("name")==model or m.get("model")==model),None)
    if digest is None: raise RuntimeError(f"Required model {model!r} is not installed at {api}; refusing to substitute another model")
    server=request_json(api.rstrip("/")+"/api/version")
    model_info=request_json(api.rstrip("/")+"/api/show",{"model":model})
    batch_size=1
    max_attempts=48
    while len(base)<target and attempts<max_attempts:
        attempts+=1
        requested=min(batch_size,target-len(base)+4)
        prompt={"task":"Propose one new causal crypto microstructure gate using ONLY this training summary and the warm-up gate results.",
         "training_feature_summary":summary,
         "warmup_gate_results":[{"gate":g,"trades":s["completed_trades"],"pairs":s["pairs_traded"],
          "net_return":s["net_return_on_filled_notional"],"mean_block_return":s["mean_6h_block_return"],
          "lcb90":s["lcb90_block_return"]} for g,s in zip(warm,warm_scores)],
         "allowed_fields":{k:list(v) for k,v in GRID_VALUES.items()},
         "required_gate_fields":sorted(GRID_VALUES),
         "selection_guidance":"Use the training summaries and warm-up gate results to choose values; do not echo a sample gate or choose arbitrary defaults.",
         "propose":requested,"required_exact_gate_count":requested,
         "constraints":["Return exactly one JSON gate object; do not wrap it in a gates array.",
          "JSON only; no markdown or explanation","include every gate field exactly once",
          "no future or price-level features",
          "each gate must use only the listed discrete values","do not repeat warm-up or prior proposed gates",
          "do not copy a default, example, or placeholder gate"]}
        # Keep changing batch metadata at the end of the serialized prompt. This
        # preserves Ollama's cached training-only prefix while making a seeded
        # retry a genuinely different deterministic request.
        prompt["z_batch_index"]=attempts
        prompt["z_prior_proposed_gates"]=base[len(warm):]
        text=json.dumps(prompt,sort_keys=True); prompt_hash=hashlib.sha256(text.encode()).hexdigest(); ph.append(prompt_hash)
        inference_started=time.perf_counter()
        result=request_json(api.rstrip("/")+"/api/generate",{"model":model,"prompt":text,"stream":False,
          # Thinking-capable Ollama models return reasoning and the final answer
          # separately. This model's low setting was smoke-checked; its JSON is
          # parsed and validated locally against the frozen gate grid.
          "think":"low",
          "options":{"temperature":0,"seed":SEED+attempts-1,"num_ctx":8192,"num_predict":128}},timeout=request_timeout_seconds)
        usage["generation_wall_seconds"]+=time.perf_counter()-inference_started
        usage["prompt_tokens"]+=int(result.get("prompt_eval_count",0) or 0)
        usage["generated_tokens"]+=int(result.get("eval_count",0) or 0)
        usage["inference_duration_ns"]+=int(result.get("eval_duration",0) or 0)
        usage["model_load_duration_ns"]+=int(result.get("load_duration",0) or 0)
        before=len(base); malformed_before=malformed; parse_error=None
        response_text=str(result.get("response","{}"))
        thinking_text=str(result.get("thinking", ""))
        try:
            response_doc=json.loads(response_text)
            if isinstance(response_doc,dict) and isinstance(response_doc.get("gates"),list):
                proposed=response_doc["gates"]
            elif isinstance(response_doc,dict) and isinstance(response_doc.get("gates"),dict):
                proposed=[response_doc["gates"]]
            elif isinstance(response_doc,dict) and valid_gate(response_doc) is not None:
                # Accept a single valid gate object when a model obeys the gate
                # schema but omits the requested outer {"gates": [...]} wrapper.
                proposed=[response_doc]
            else:
                proposed=[]; malformed+=1; parse_error="missing gates list or valid gate object"
        except Exception as exc:
            proposed=[]; malformed+=1; parse_error=f"{type(exc).__name__}: {exc}"
        for item in proposed:
            g=valid_gate(item)
            if g is None: invalid+=1
            elif canon(g) in seen: duplicates+=1
            else:
                base.append(g); seen.add(canon(g))
                if len(base)>=target: break
        attempt_records.append({"attempt":attempts,"seed":SEED+attempts-1,
          "prompt_sha256":prompt_hash,"requested_gate_count":requested,
          "returned_gate_count":len(proposed),"new_valid_unique_count":len(base)-before,
          "generated_tokens":int(result.get("eval_count",0) or 0),"malformed_json":malformed>malformed_before,
          "parse_error":parse_error,"response_sha256":hashlib.sha256(response_text.encode()).hexdigest(),
          "response_preview":response_text[:500],"response_fields":sorted(result.keys()),
          "thinking_field_chars":len(thinking_text),
          "thinking_field_sha256":hashlib.sha256(thinking_text.encode()).hexdigest(),
          "done_reason":result.get("done_reason"),"think_requested":"low"})
        print(f"moe proposal attempt {attempts}/{max_attempts}: requested={requested} returned={len(proposed)} new_unique={len(base)-before} parse_error={parse_error!r} response_sha256={hashlib.sha256(response_text.encode()).hexdigest()} thinking_chars={len(thinking_text)} done_reason={result.get('done_reason')!r} response={response_text[:500]!r}",flush=True)
        new_unique=len(base)-before
        if parse_error is not None:
            consecutive_parse_failures+=1
            if consecutive_parse_failures>=3:
                print("stopping MoE retries after three consecutive JSON parse failures",flush=True)
                break
        else:
            consecutive_parse_failures=0
            if new_unique==0:
                consecutive_no_new+=1
                if consecutive_no_new>=max_consecutive_no_new:
                    print(f"stopping MoE retries after {max_consecutive_no_new} consecutive valid responses produced no new unique gate",flush=True)
                    break
            else:
                consecutive_no_new=0
    arch=model_info.get("model_info",{})
    arch_fields={k:v for k,v in arch.items() if any(token in k for token in
      ("architecture","expert","block_count","parameter_count","context_length"))}
    return base,{"model":model,"digest":digest,"ollama_version":server.get("version"),
      "model_details":model_info.get("details",{}),"architecture_fields":arch_fields,
      "model_info_keys":sorted(arch.keys()),
      "model_capabilities":model_info.get("capabilities",[]),
      "model_template_sha256":hashlib.sha256(str(model_info.get("template", "")).encode()).hexdigest(),
      "think_requested":"low",
      "response_mode":"plain JSON prompt with strict local gate validation",
      "generation_request_timeout_seconds":request_timeout_seconds,
      "temperature":0,"seed":SEED,"prompt_sha256":ph,"proposal_batches":attempt_records,
      "malformed_responses":malformed,
      "attempts":attempts,"invalid":invalid,"duplicates":duplicates,
      "consecutive_no_new_unique":consecutive_no_new,
      "max_consecutive_no_new_unique":max_consecutive_no_new,
      "valid_unique_proposals":len(base)-len(warm),"inference_usage":usage}

def eval_lib(gs,pairs,fs,t,start,end,frac,tag):
    out=[]; t0=time.time()
    for i,g in enumerate(gs,1):
        one_started=time.perf_counter()
        result=score(g,pairs,fs,t,start,end,frac)
        result["evaluation_seconds"]=time.perf_counter()-one_started
        out.append(result)
        if i%16==0 or i==len(gs): print(f"{tag} {i}/{len(gs)} gates {time.time()-t0:.1f}s",flush=True)
    return out
def require_moe_proposals(out,modelmeta,protocol_hash,runner_hash,feature_hash):
    """Refuse a no-op model comparison and preserve its proposal audit before validation."""
    if int(modelmeta.get("valid_unique_proposals",0))>0:
        return
    audit={"status":"aborted_before_validation","locked_test_not_opened":True,
      "reason":"zero valid unique MoE proposals; shared warm-up gates do not count as MoE candidates",
      "protocol_sha256":protocol_hash,"runner_sha256":runner_hash,
      "feature_cache_sha256":feature_hash,"model_generation":modelmeta}
    path=Path(out)/"moe-proposal-abort.json"
    with path.open("w",encoding="utf-8",newline="\n") as f:
        json.dump(audit,f,indent=2,allow_nan=False); f.write("\n"); f.flush(); os.fsync(f.fileno())
    raise RuntimeError(f"MoE proposal run produced no valid unique gates; stopped before validation. Audit: {path}")

def choose(train,val):
    ok={x["gate_id"] for x in train if x["completed_trades"]>=20 and x["pairs_traded"]>=5 and x["lcb90_block_return"]>0}
    candidates=[x for x in val if x["gate_id"] in ok]
    key=lambda x:(x["mean_6h_block_return"],-x["completed_trades"],canon(x["gate"]))
    if candidates: return sorted(candidates,key=key,reverse=True)[0],True
    # Keep a predeclared, explicitly diagnostic comparison possible when no
    # gate passes training eligibility. This fallback cannot be promoted.
    fallback=sorted(val,key=key,reverse=True)
    return (fallback[0],False) if fallback else (None,False)

def freeze_gate_manifest(path,selected,candidate_sets,protocol_hash,runner_hash,feature_hash,
                         candidate_count,modelmeta):
    """Persist the final training/validation choices before any locked-test replay."""
    frozen_utc=datetime.now(timezone.utc).isoformat()
    methods={}
    for method,(choice,eligible) in selected.items():
        score,eligible=choice,eligible
        gates=candidate_sets[method]
        methods[method]={
          "status":("selected_on_validation" if eligible else
                    "diagnostic_fallback_no_train_gate_met_eligibility") if score is not None else "no_candidate_available",
          "evidence_eligible":bool(eligible),
          "selected_gate_id":score["gate_id"] if score is not None else None,
          "selected_gate":score["gate"] if score is not None else None,
          "validation_score":score if score is not None else None,
          "candidate_count":len(gates),
          "candidate_set_sha256":hashlib.sha256("\n".join(canon(g) for g in gates).encode()).hexdigest(),
        }
    doc={"study_id":"grammar-vs-moe-crypto-microstructure-v1",
      "frozen_utc":frozen_utc,"protocol_sha256":protocol_hash,"runner_sha256":runner_hash,
      "feature_cache_sha256":feature_hash,"candidate_count_each_method":candidate_count,
      "moe_model":modelmeta.get("model"),"moe_model_digest":modelmeta.get("digest"),
      "methods":methods,
      "locked_test_not_yet_replayed":True}
    path=Path(path)
    with path.open("w",encoding="utf-8",newline="\n") as f:
        json.dump(doc,f,indent=2,allow_nan=False)
        f.write("\n"); f.flush(); os.fsync(f.fileno())
    doc["manifest_sha256"]=sha(path)
    return doc

def final_results(g,pairs,fs,t,start,end,fill_percentages):
    res={}
    for fill_pct in fill_percentages:
        frac=fill_pct/100.
        res[str(fill_pct)]={}
        for mode in ("taker","maker"):
            bypair={}; trades=[]; cens=[]; unfilled=0
            for p in pairs:
                r=score(g,[p],fs,t,start,end,frac,mode,True)
                bypair[p]={"trades":r["completed_trades"],"wins":r["wins"],"net_usd":r["net_usd"],
                           "filled_notional_usd":r["filled_entry_notional_usd"],"censored":r["censored_positions"]}
                trades+=r["trade_rows"]; cens+=r["censored_rows"]; unfilled+=r["unfilled_orders"]
            summary=score(g,pairs,fs,t,start,end,frac,mode)
            res[str(fill_pct)][mode]={"summary":summary,"by_pair":bypair,"trades":trades,
                                   "censored":cens,"unfilled_orders":unfilled,
                                   "unfilled_order_notional_usd":summary["unfilled_order_notional_usd"]}
    return res

def portfolio(g,pairs,fs,t,start,end,fill_fraction,mode,pair_priority=None,initial=1000.,slots=2):
    lo,hi=np.searchsorted(t,[start,end]).astype(int)
    lo=min(hi,lo+math.ceil(PURGE_SECONDS/STEP))
    ent={p:crosses(entry(g,fs[p])) for p in pairs}; ex={p:crosses(exit_(g,fs[p])) for p in pairs}
    passive=mode=="maker"; fee=MAKER_FEE if passive else TAKER_FEE
    buy_px,buy_dep=("bid","bd") if passive else ("ask","ad")
    sell_px,sell_dep=("ask","ad") if passive else ("bid","bd")
    pair_priority=pair_priority or {p:0. for p in pairs}
    cash=initial; reserve={}; pos={}; pending={}; cooldown={p:lo-10**9 for p in pairs}
    trades=[]; reject=unfilled=orders=partial=0; unfilled_usd=0.; realized=0.; total_fees=0.; realized_fees=0.; gross_mid_realized=0.
    equity_marks=[]; unmarked_equity_samples=0
    for i in range(lo,hi):
        for p,q in pos.items():
            if fs[p]["long_gap"][i] and not q.get("censored",False):
                q["censored"]=True; q["censor_time"]=int(t[i]); q["censor_reason"]="recorder_gap_over_60s"
        for o in sorted(pending.pop(i,[]),key=lambda z:(0 if z["side"]=="sell" else 1,
             -z.get("priority",0.) if z["side"]=="buy" else 0.,z["pair"])):
            p=o["pair"]; f=fs[p]
            if o["side"]=="buy":
                requested=o["target"]
                if not f["fresh"][i]:
                    if i<o["expiry_index"]:
                        pending.setdefault(i+1,[]).append(o); continue
                    reserve.pop(p,None); unfilled+=1; unfilled_usd+=requested; continue
                reserve.pop(p,None)
                depth=max(0.,float(f[buy_dep][i])); amount=min(requested*fill_fraction,depth)
                if amount+1e-9<requested: unfilled+=1; unfilled_usd+=requested-amount; partial+=int(amount>0)
                if amount<=0: continue
                px=float(f[buy_px][i]); pos[p]={"qty":amount/px,"cost":amount,"fee_left":amount*fee,
                    "net":0.,"fees":amount*fee,"entry_time":int(t[i]),"entry_signal_time":o["signal_time"],"entry_px":px,
                    "entry_mid":float(f["mid"][i]),"entry_usd":amount,"entry_requested":requested,
                    "entry_fill_fraction":amount/requested,"exit_requested":0.,"exit_filled":0.,
                    "entry_quote_age_ms":float(f["age"][i]*1000),"entry_spread_bps":float(f["spread"][i]),
                    "entry_trade_rate_30s":float(f["trade_rate_30s"][i]),
                    "entry_trade_obs_n_30s":int(f["trade_obs_n_30s"][i]),
                    "entry_vol_mad_30s":float(f["vol_mad_30s"][i]),"entry_vol_mad_n_30s":int(f["vol_mad_n_30s"][i]),
                    "entry_event_ts":float(f["event_ts"][i]) if np.isfinite(f["event_ts"][i]) else None,
                    "exit_mid":0.,"exit_qty":0.,"execution_legs":[{"side":"buy","signal_reason":"buy_gate_crossing","signal_time":o["signal_time"],"fill_time":int(t[i]),
                     "fill_delay_seconds":int(t[i]-o["signal_time"]),
                     "requested_usd":requested,"assumed_fill_percent":fill_fraction*100,"filled_usd":amount,
                     "fill_fraction_of_order":amount/requested,"fill_price":px,"fee_usd":amount*fee,
                     "realized_net_usd":None,"exit_reason":None,"visible_l1_notional_usd":depth,
                     "event_ts":float(f["event_ts"][i]) if np.isfinite(f["event_ts"][i]) else None,"recv_ts":None,
                     "window_end_ts":int(t[i]+STEP),"quote_age_ms":float(f["age"][i]*1000),
                     "spread_bps":float(f["spread"][i]),"trade_rate_30s":float(f["trade_rate_30s"][i]),
                     "trade_obs_n_30s":int(f["trade_obs_n_30s"][i]),"vol_mad_30s":float(f["vol_mad_30s"][i]),
                     "vol_mad_n_30s":int(f["vol_mad_n_30s"][i]),"data_quality":"2s_sample_fresh_quote_within_4s_l1_capped_assumption"}]}
                cash-=amount*(1+fee)
                total_fees+=amount*fee
            elif p in pos and pos[p].get("censored",False):
                unfilled+=1; unfilled_usd+=o.get("requested_usd",pos[p]["qty"]*pos[p]["entry_px"]); continue
            elif p in pos:
                if not f["fresh"][i]:
                    if i<o["expiry_index"]:
                        pending.setdefault(i+1,[]).append(o); continue
                    unfilled+=1; unfilled_usd+=o.get("requested_usd",pos[p]["qty"]*pos[p]["entry_px"]); continue
                f=fs[p]; q=pos[p]; px=float(f[sell_px][i])
                requested=q["qty"]*px; depth=max(0.,float(f[sell_dep][i]))
                amount=min(requested*fill_fraction,depth,requested)
                if amount+1e-9<requested: unfilled+=1; unfilled_usd+=requested-amount; partial+=int(amount>0)
                if amount<=0: continue
                qty=min(q["qty"],amount/px); r=qty/q["qty"]; cost=q["cost"]*r; ef=q["fee_left"]*r; xf=qty*px*fee
                leg_net=qty*px-xf-cost-ef; q["net"]+=leg_net; realized+=leg_net
                q["fees"]+=xf; q["cost"]-=cost; q["fee_left"]-=ef; q["qty"]-=qty
                total_fees+=xf; realized_fees+=ef+xf
                gross_mid_realized+=qty*float(f["mid"][i])-qty*q["entry_mid"]
                q["exit_requested"]+=requested; q["exit_filled"]+=qty*px
                q["execution_legs"].append({"side":"sell","signal_reason":g["exit_feature"],"signal_time":o["signal_time"],"fill_time":int(t[i]),
                  "fill_delay_seconds":int(t[i]-o["signal_time"]),"requested_usd":requested,
                  "assumed_fill_percent":fill_fraction*100,"filled_usd":qty*px,
                  "fill_fraction_of_order":qty*px/requested,"fill_price":px,"fee_usd":xf,
                  "realized_net_usd":leg_net,"exit_reason":g["exit_feature"],"visible_l1_notional_usd":depth,
                  "event_ts":float(f["event_ts"][i]) if np.isfinite(f["event_ts"][i]) else None,"recv_ts":None,
                  "window_end_ts":int(t[i]+STEP),"quote_age_ms":float(f["age"][i]*1000),
                  "spread_bps":float(f["spread"][i]),"trade_rate_30s":float(f["trade_rate_30s"][i]),
                  "trade_obs_n_30s":int(f["trade_obs_n_30s"][i]),"vol_mad_30s":float(f["vol_mad_30s"][i]),
                  "vol_mad_n_30s":int(f["vol_mad_n_30s"][i]),"data_quality":"2s_sample_fresh_quote_within_4s_l1_capped_assumption"})
                q["exit_mid"]+=qty*float(f["mid"][i]); q["exit_qty"]+=qty; cash+=qty*px-xf
                if q["qty"]*px<=.01:
                    trades.append({"pair":p,"entry_signal_time":q["entry_signal_time"],"entry_time":q["entry_time"],"exit_time":int(t[i]),
                      "requested_usd":q["entry_requested"],"filled_usd":q["entry_usd"],
                      "venue":"Kraken","gate_id":gid(g),"entry_event_ts":q["entry_event_ts"],"recv_ts":None,
                      "window_end_ts":int(q["entry_time"]+STEP),"quote_age_ms":q["entry_quote_age_ms"],
                      "spread_bps":q["entry_spread_bps"],"trade_rate_30s":q["entry_trade_rate_30s"],
                      "trade_obs_n_30s":q["entry_trade_obs_n_30s"],"vol_mad_30s":q["entry_vol_mad_30s"],
                      "vol_mad_n_30s":q["entry_vol_mad_n_30s"],
                      "entry_fill_fraction_of_order":q["entry_fill_fraction"],
                      "exit_requested_usd":q["exit_requested"],"exit_filled_usd":q["exit_filled"],
                      "exit_fill_fraction_of_orders":q["exit_filled"]/q["exit_requested"] if q["exit_requested"] else 0.,
                      "execution_legs":q["execution_legs"],"net_usd":q["net"],"realized_net_usd":q["net"],"fees_usd":q["fees"],
                       "entry_fee_usd":sum(leg["fee_usd"] for leg in q["execution_legs"] if leg["side"]=="buy"),
                       "exit_fee_usd":sum(leg["fee_usd"] for leg in q["execution_legs"] if leg["side"]=="sell"),
                       "gross_mid_edge_usd":q["exit_mid"]-q["entry_mid"]*q["entry_usd"]/q["entry_px"],
                       "spread_cost_usd":q["exit_mid"]-q["entry_mid"]*q["entry_usd"]/q["entry_px"]-q["net"]-q["fees"],
                      "exit_reason":"|".join(leg["signal_reason"] for leg in q["execution_legs"] if leg["side"]=="sell"),
                      "data_quality":"2s_sample_fresh_quote_within_4s_l1_capped_assumption",
                      "gross_mid_usd":q["exit_mid"]-q["entry_mid"]*q["entry_usd"]/q["entry_px"]})
                    pos.pop(p); cooldown[p]=i
        for p in pairs:
            if p in pos and not pos[p].get("censored",False) and ex[p][i] and i+1<hi:
                orders+=1
                pending.setdefault(i+1,[]).append({"pair":p,"side":"sell","signal_time":int(t[i]),
                                                    "requested_usd":pos[p]["qty"]*float(fs[p][sell_px][i]),
                                                    "expiry_index":min(hi-1,i+math.ceil(MAX_FILL_LATENCY_SECONDS/STEP))})
        for p in sorted((p for p in pairs if p not in pos and p not in reserve and ent[p][i] and i-cooldown[p]>=15),
                        key=lambda p:(-pair_priority.get(p,0.),p)):
            if i+1>=hi: continue
            target=ORDER_USD; need=target*(1+fee)
            if len(pos)+len(reserve)>=slots or cash-sum(reserve.values())<need: reject+=1; continue
            reserve[p]=need; orders+=1; pending.setdefault(i+1,[]).append({"pair":p,"side":"buy","target":target,"signal_time":int(t[i]),
                                                                  "expiry_index":min(hi-1,i+math.ceil(MAX_FILL_LATENCY_SECONDS/STEP)),
                                                                  "priority":pair_priority.get(p,0.)})
        if all(fs[p]["fresh"][i] for p in pos):
            mark_equity=cash+sum(q["qty"]*float(fs[p]["bid"][i])*(1-TAKER_FEE) for p,q in pos.items())
            equity_marks.append((int(t[i]),mark_equity))
        else:
            unmarked_equity_samples+=1
    open_rows=[]; marked_inventory=0.; unrealized=0.; unmarked=0
    for p,q in pos.items():
        f=fs[p]; mark=float(f["bid"][hi-1]) if f["fresh"][hi-1] else None
        liquidation_value=None if mark is None else q["qty"]*mark*(1-TAKER_FEE)
        u=None if liquidation_value is None else liquidation_value-q["cost"]-q["fee_left"]
        if liquidation_value is None: unmarked+=1
        else:
            marked_inventory+=liquidation_value
            unrealized+=u
        open_rows.append({"pair":p,"entry_signal_time":q["entry_signal_time"],"entry_time":q["entry_time"],
          "entry_requested_usd":q["entry_requested"],"entry_filled_usd":q["entry_usd"],
          "exit_requested_usd":q["exit_requested"],"exit_filled_usd":q["exit_filled"],
          "partial_realized_net_usd":q["net"],"remaining_qty":q["qty"],"marked_unrealized_usd":u,
          "mark_price":mark,"liquidation_value_after_taker_fee_usd":liquidation_value,
          "censored":bool(q.get("censored",False)),"censor_time":q.get("censor_time"),
          "censor_reason":q.get("censor_reason"),
          "execution_legs":q["execution_legs"],
          "mark_status":("valid_bid_mark_gap_censored" if q.get("censored",False) else "valid_bid_mark")
                         if mark is not None else "no_fresh_end_mark"})
    equity=None if unmarked else cash+marked_inventory
    equity_change=None if equity is None else equity-initial
    unrealized_total=None if unmarked else unrealized
    reconciliation=None if equity_change is None else equity_change-(realized+unrealized)
    equity_path=np.asarray([initial]+[value for _,value in equity_marks],dtype=float)
    equity_peak=np.maximum.accumulate(equity_path)
    max_dd=float(np.max(equity_peak-equity_path)) if len(equity_path) else 0.
    return {"mode":mode,"assumed_fill_percent":fill_fraction*100,"initial_cash_usd":initial,"ending_cash_usd":cash,
      "ending_equity_usd":equity,"net_equity_change_usd":equity_change,
      "marked_open_inventory_value_usd":marked_inventory,"unrealized_net_usd":unrealized_total,
      "unmarked_open_positions":unmarked,"equity_reconciliation_error_usd":reconciliation,
      "equity_mark_rule":"cash plus remaining inventory liquidated at observed bid less a taker fee; if any open position lacks a fresh end mark, ending equity and net change are null",
      "completed_trades":len(trades),
      "censored_positions":sum(bool(q.get("censored",False)) for q in pos.values()),
      "wins":sum(x["net_usd"]>0 for x in trades),"net_realized_usd":realized,
      "max_drawdown_usd":max_dd,"equity_mark_samples":len(equity_marks),
      "unmarked_equity_samples":unmarked_equity_samples,
      "drawdown_rule":"maximum peak-to-trough drawdown of sampled portfolio equity; open inventory marked at fresh bid less taker fee; timestamps with any active position lacking a fresh quote are skipped, so data-gap risk may be understated",
      "fees_usd":total_fees,"fees_on_realized_trades_usd":realized_fees,
      "gross_mid_usd":gross_mid_realized,
      "spread_cost_usd":gross_mid_realized-realized-realized_fees,
      "spread_and_fee_drag_usd":gross_mid_realized-realized,
      "orders_submitted":orders,"capital_or_slot_rejections":reject,"unfilled_orders":unfilled,
      "partially_filled_orders":partial,"unfilled_order_notional_usd":unfilled_usd,
      "open_positions":open_rows,"trade_rows":trades,
      "priority":"risk-reducing exits first; simultaneous entries sorted by validation 90% block-bootstrap LCB descending, then pair; no leverage"}

def paired(a,b):
    n=min(len(a),len(b))
    if not n: return {"n_blocks":0}
    d=np.asarray(a[:n])-np.asarray(b[:n]); r=np.random.default_rng(SEED+77)
    draws=r.integers(0,n,size=(BOOTSTRAPS,n)); m=d[draws].mean(axis=1)
    return {"n_blocks":n,"mean_difference":float(d.mean()),"ci90":[float(np.quantile(m,.05)),float(np.quantile(m,.95))],
            "ci95":[float(np.quantile(m,.025)),float(np.quantile(m,.975))],"block_differences":d.tolist()}

def main():
    run_started=time.perf_counter()
    a=argparse.ArgumentParser(); a.add_argument("--npz",nargs="+"); a.add_argument("--feature-cache"); a.add_argument("--out",required=True)
    a.add_argument("--model",default="gpt-oss:20b"); a.add_argument("--ollama",default="http://127.0.0.1:11435")
    a.add_argument("--candidate-budget",type=int,default=64)
    a.add_argument("--model-timeout-seconds",type=int,default=None,
      help="Ollama generation request timeout; defaults to the preregistered protocol value")
    a.add_argument("--fill-percentages",nargs="+",type=float,default=list(DEFAULT_FILL_PERCENTAGES),
      help="assumed percent of each submitted buy/sell order filled; the remainder is unfilled")
    x=a.parse_args()
    protocol=json.loads(Path(__file__).with_name("protocol.json").read_text(encoding="utf-8"))
    model_timeout=(protocol["search"]["model_generation_timeout_seconds"]
                   if x.model_timeout_seconds is None else x.model_timeout_seconds)
    if model_timeout<1: raise ValueError("model timeout must be positive")
    if any(not 1.<=p<=100. for p in x.fill_percentages): raise ValueError("fill percentages must be in [1, 100]")
    if len(set(x.fill_percentages))!=len(x.fill_percentages): raise ValueError("fill percentages must be unique")
    out=Path(x.out); out.mkdir(parents=True,exist_ok=True)
    cache_hash=None
    if x.feature_cache:
        z=np.load(x.feature_cache,allow_pickle=True); t=z["times"]
        source=json.loads(str(z["source_meta"].item()))
        fs={p:{k:z[f"{p}__{k}"] for k in ("bid","ask","mid","spread","bd","ad","depth","f10","f30","slope","age","event_ts","trade_rate_30s","trade_obs_n_10s","trade_obs_n_30s","vol_mad_30s","vol_mad_n_30s","fresh","ready","long_gap")} for p in PAIRS}
        cache_hash=sha(x.feature_cache); z.close()
    elif x.npz:
        t,raw,source=load(x.npz); fs=features(t,raw)
    else: raise ValueError("Pass --feature-cache or --npz archives")
    if t[0]!=TRAIN_START or t[-1]+STEP!=TEST_END: raise ValueError("Archive dates do not match frozen split")
    ordered=sorted(PAIRS,key=lambda p:hashlib.sha256(("pair-holdout-v1:"+p).encode()).hexdigest())
    held=ordered[:5]; trainpairs=sorted(set(PAIRS)-set(held))
    warm=random.Random(SEED).sample(grid(),min(16,x.candidate_budget))
    summary={"window":[TRAIN_START,TRAIN_END],"pair_count":len(trainpairs),"train_only":True}
    summary["features"]={}
    for key in ("f10","f30","depth","slope","spread","age","trade_rate_30s","trade_obs_n_30s","vol_mad_30s","vol_mad_n_30s"):
        vals=np.concatenate([fs[p][key][(t>=TRAIN_START)&(t<TRAIN_END)&fs[p]["ready"]] for p in trainpairs])
        vals=vals[np.isfinite(vals)]
        summary["features"][key]={"n":int(len(vals)),"q10":float(np.quantile(vals,.1)) if len(vals) else None,
          "median":float(np.median(vals)) if len(vals) else None,"q90":float(np.quantile(vals,.9)) if len(vals) else None}
    warm_started=time.perf_counter()
    warm_scores=[score(g,trainpairs,fs,t,TRAIN_START,TRAIN_END,TUNING_FILL_FRACTION) for g in warm]
    warm_scoring_seconds=time.perf_counter()-warm_started
    model_started=time.perf_counter()
    moe,modelmeta=moe_candidates(x.model,x.ollama,warm,warm_scores,summary,x.candidate_budget,model_timeout,
      int(protocol["search"]["moe_max_consecutive_no_new"]))
    model_generation_seconds=time.perf_counter()-model_started
    require_moe_proposals(out,modelmeta,sha(Path(__file__).with_name("protocol.json")),sha(__file__),cache_hash)
    count=min(len(moe),x.candidate_budget); moe=moe[:count]
    grammar=warm+sample_grid(max(0,count-len(warm)),SEED,warm)
    print("held-out pairs",held,"training pairs",len(trainpairs),"candidates",len(grammar),len(moe),flush=True)
    tg=eval_lib(grammar,trainpairs,fs,t,TRAIN_START,TRAIN_END,TUNING_FILL_FRACTION,"grammar/train")
    tm=eval_lib(moe,trainpairs,fs,t,TRAIN_START,TRAIN_END,TUNING_FILL_FRACTION,"moe/train")
    vg=eval_lib(grammar,trainpairs,fs,t,TRAIN_END,VAL_END,TUNING_FILL_FRACTION,"grammar/validation")
    vm=eval_lib(moe,trainpairs,fs,t,TRAIN_END,VAL_END,TUNING_FILL_FRACTION,"moe/validation")
    candidate_scoring_seconds={"grammar_train":sum(x["evaluation_seconds"] for x in tg),
      "moe_train":sum(x["evaluation_seconds"] for x in tm),
      "grammar_validation":sum(x["evaluation_seconds"] for x in vg),
      "moe_validation":sum(x["evaluation_seconds"] for x in vm)}
    selected={"grammar":choose(tg,vg),"moe":choose(tm,vm)}
    result={"study_id":"grammar-vs-moe-crypto-microstructure-v1","status":"executed_research_pilot",
      "generated_utc":datetime.now(timezone.utc).isoformat(),"protocol_sha256":sha(Path(__file__).with_name("protocol.json")),
      "runner_sha256":sha(__file__),"source_archives":source,"feature_cache_sha256":cache_hash,
      "environment":{"python":sys.version,"numpy":np.__version__,"platform":platform.platform(),
        "cpu_count":os.cpu_count()},
      "data_coverage":{p:{"samples":int(len(t)),
        "fresh_quote_fraction":float(np.mean(fs[p]["fresh"])),
        "ready_feature_fraction":float(np.mean(fs[p]["ready"])),
        "long_gap_samples":int(np.sum(fs[p]["long_gap"]))} for p in PAIRS},
      "pair_split":{"train":trainpairs,"heldout":held,"rule":"first five SHA256(pair-holdout-v1:<pair>)"},
      "time_split_utc":{"train":[TRAIN_START,TRAIN_END],"validation":[TRAIN_END,VAL_END],"test":[VAL_END,TEST_END]},
      "purge_seconds_at_each_window_start":PURGE_SECONDS,
      "execution":{"taker_fee_each_side":TAKER_FEE,"maker_fee_each_side":MAKER_FEE,"order_usd":ORDER_USD,
        "fill_percentages":x.fill_percentages,
        "fill_definition":"assumed fraction of each submitted order filled; entry request is $750 and exit request is remaining inventory; fill is capped by observed L1 notional at the first subsequent fresh sample within 4 seconds and the balance is unfilled. Sensitivity only, not an observed fill rate or profit share.",
        "sample_seconds":STEP,"max_fill_latency_seconds":MAX_FILL_LATENCY_SECONDS,
        "fill_selection":"first subsequent fresh sample within the maximum; sample-to-fill delay is recorded per leg; recv_ts is unavailable so this is not measured network or exchange latency",
        "book_walk":"unavailable from sampled L1 archive",
        "tick_size":"not archived; spread in bps only","freshness_source":"last_ts age to 2-second bin end; last_quote_received was empty, so this is a sampled-event freshness proxy, not verified quote receive age",
        "timestamps":{"signal_sample_time":"2-second grid timestamp","event_ts":"last_ts proxy within sample bin","recv_ts":None,"window_end_ts":"sample grid time + 2 seconds"},
        "feed_integrity":"stale samples and >=60s gaps are labeled; reconnect/sequence/resync logs are unavailable in the archive"},
      "model_generation":modelmeta,"candidate_count_each_method":count,
      "search_counts":{"finite_grid_size":len(grid()),"candidate_budget_per_method":x.candidate_budget,
        "shared_warmup_gates":len(warm),"grammar_unique_candidates":len(grammar),
        "moe_unique_candidates":len(moe),"moe_valid_unique_proposals":modelmeta["valid_unique_proposals"],
        "moe_proposal_attempts":modelmeta["attempts"],"moe_invalid_or_out_of_grid":modelmeta["invalid"],
        "moe_duplicates":modelmeta["duplicates"],
        "training_gate_pair_replays_per_method":count*len(trainpairs),
        "validation_gate_pair_replays_per_method":count*len(trainpairs),
        "shared_warmup_training_gate_pair_replays":len(warm)*len(trainpairs),
        "locked_test_independent_pair_replays_per_method_total":(len(held)+len(trainpairs))*len(x.fill_percentages)*2,
        "locked_test_independent_pair_replays_per_method_per_fill_execution_mode":len(held)+len(trainpairs),
        "locked_test_aggregate_cohort_scores_per_method":2*len(x.fill_percentages)*2,
        "shared_cash_portfolio_replays_per_method":len(x.fill_percentages)*2},
      "gates":{"grammar":grammar,"moe":moe},"train_scores":{"grammar":tg,"moe":tm},
      "validation_scores":{"grammar":vg,"moe":vm},"selected":{},"locked_test":{},
      "portfolio_validation_priority":{},"portfolio":{},
      "training_summary_only":summary,"statistics":{"block_seconds":BLOCK,"bootstrap_resamples":BOOTSTRAPS,
        "selection_min_train_trades":20,"selection_min_train_pairs":5,"selection_train_lcb90_gt":0.,
        "diagnostic_fallback":"if no gate passes training eligibility, select the highest validation block-return gate only for a clearly labeled diagnostic locked-test comparison; never evidence-eligible or promotable",
        "minimum_heldout_test_trades_for_established_evidence":20}}
    frozen=freeze_gate_manifest(out/"frozen-gates.json",selected,
      {"grammar":grammar,"moe":moe},result["protocol_sha256"],result["runner_sha256"],
      cache_hash,count,modelmeta)
    test_opened_utc=datetime.now(timezone.utc).isoformat()
    result["gate_freeze_manifest"]={"path":"frozen-gates.json",
      "sha256":frozen["manifest_sha256"],"frozen_utc":frozen["frozen_utc"],
      "locked_test_opened_utc":test_opened_utc}
    locked_test_started=time.perf_counter()
    for method,choice in selected.items():
        s,eligible=choice
        if s is None:
            result["selected"][method]={"status":"no_candidate_available"}; continue
        g=s["gate"]; result["selected"][method]={
          "status":"selected_on_validation" if eligible else "diagnostic_fallback_no_train_gate_met_eligibility",
          "evidence_eligible":eligible,"promotable":False,"gate_id":gid(g),"gate":g,"validation":s}
        result["locked_test"][method]={
          "known_pairs_time_test":final_results(g,trainpairs,fs,t,VAL_END,TEST_END,x.fill_percentages),
          "heldout_pairs_time_test":final_results(g,held,fs,t,VAL_END,TEST_END,x.fill_percentages)}
        # Do not use validation outcomes from the five pair holdouts to order
        # portfolio entries. This selected gate's shared validation LCB is
        # identical for every pair; canonical pair name breaks simultaneous
        # entry ties without leaking held-out-pair outcomes.
        gate_priority=float(s["lcb90_block_return"])
        pair_priority={p:gate_priority for p in PAIRS}
        result["portfolio_validation_priority"][method]={
          "gate_validation_lcb90":gate_priority,
          "per_pair_priority":pair_priority,
          "tie_break":"canonical pair name; held-out pair outcomes are not used"
        }
        result["portfolio"][method]={}
        for fill_pct in x.fill_percentages:
            result["portfolio"][method][str(fill_pct)]={
              m:portfolio(g,PAIRS,fs,t,VAL_END,TEST_END,fill_pct/100.,m,pair_priority) for m in ("taker","maker")}
    if selected["grammar"][0] is not None and selected["moe"][0] is not None:
        sg=score(selected["grammar"][0]["gate"],trainpairs,fs,t,VAL_END,TEST_END,TUNING_FILL_FRACTION)
        sm=score(selected["moe"][0]["gate"],trainpairs,fs,t,VAL_END,TEST_END,TUNING_FILL_FRACTION)
        hg=score(selected["grammar"][0]["gate"],held,fs,t,VAL_END,TEST_END,TUNING_FILL_FRACTION)
        hm=score(selected["moe"][0]["gate"],held,fs,t,VAL_END,TEST_END,TUNING_FILL_FRACTION)
        result["paired_test_difference_55pct"]={
          "known_pairs_time_test_taker":paired(sg["block_returns"],sm["block_returns"]),
          "heldout_pairs_and_time_test_taker":paired(hg["block_returns"],hm["block_returns"]),
          "note":"paired gate-method comparison at the 55% assumed order-fill scenario; small block counts limit inference"
        }
    else: result["paired_test_difference_55pct"]={"status":"not_computed_one_or_both_methods_abstained"}
    result["runtime_breakdown_seconds"]={"shared_warmup_training_scores":warm_scoring_seconds,
      "moe_candidate_generation_wall":model_generation_seconds,
      "moe_candidate_generation_model_reported":modelmeta["inference_usage"]["generation_wall_seconds"],
      "candidate_scoring":candidate_scoring_seconds,
      "locked_test_and_portfolio":time.perf_counter()-locked_test_started}
    with open(out/"locked-test-trades.jsonl","w",encoding="utf-8") as f:
        for method,cohorts in result["locked_test"].items():
            for cohort,scenarios in cohorts.items():
                for fraction,modes in scenarios.items():
                    for mode,data in modes.items():
                        for trade in data["trades"]:
                            f.write(json.dumps({"method":method,"cohort":cohort,"assumed_fill_percent":float(fraction),**trade})+"\n")
    result["wall_time_seconds"]=time.perf_counter()-run_started
    result["peak_process_rss_mb"]=(float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)/1024.
                                   if resource is not None else None)
    with open(out/"results.json","w",encoding="utf-8") as f: json.dump(result,f,indent=2,allow_nan=False)
    print("RESULT",json.dumps({"out":str(out),"selected":{k:(v.get("gate_id") if v.get("status") in ("selected_on_validation","diagnostic_fallback_no_train_gate_met_eligibility") else None) for k,v in result["selected"].items()},
      "portfolio":{k:{f:{m:v["net_equity_change_usd"] for m,v in modes.items()} for f,modes in fs2.items()} for k,fs2 in result["portfolio"].items()}},default=str),flush=True)

if __name__=="__main__": main()
