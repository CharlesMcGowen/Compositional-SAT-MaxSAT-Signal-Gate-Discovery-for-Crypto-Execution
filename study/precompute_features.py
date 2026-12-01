#!/usr/bin/env python3
"""Build a private compact feature cache for the frozen Kraken archive."""
import argparse, json
from pathlib import Path
import numpy as np
from run_study import PAIRS, load, features

KEYS=("bid","ask","mid","spread","bd","ad","depth","f10","f30","slope","age","event_ts",
      "trade_rate_30s","trade_obs_n_10s","trade_obs_n_30s","vol_mad_30s","vol_mad_n_30s",
      "fresh","ready","long_gap")
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--npz",nargs="+",required=True); ap.add_argument("--out",required=True)
    x=ap.parse_args(); t,raw,source=load(x.npz); fs=features(t,raw)
    payload={"times":t,"source_meta":np.array(json.dumps(source))}
    coverage={}
    for pair in PAIRS:
        f=fs[pair]
        for key in KEYS: payload[f"{pair}__{key}"]=f[key]
        coverage[pair]={"fresh_quote_fraction":float(f["fresh"].mean()),
                        "ready_feature_fraction":float(f["ready"].mean()),
                        "long_gap_samples":int(f["long_gap"].sum()),
                        "median_fresh_event_age_ms":float(np.median(f["age"][f["fresh"]])*1000) if f["fresh"].any() else None}
    out=Path(x.out); out.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(out,**payload)
    out.with_suffix(".coverage.json").write_text(json.dumps({"source":source,"pairs":coverage},indent=2),encoding="utf-8")
    print(json.dumps({"feature_cache":str(out),"pairs":len(PAIRS),"rows":len(t),
      "freshness_source":"last_ts age to 2-second bin end","coverage":coverage},default=str),flush=True)
if __name__=="__main__": main()
