"""Test a saved model on recordings it has never seen, e.g. a new place.

    python analysis/evaluate.py data/raw/2026-11-11_periodic_01.csv
    python analysis/evaluate.py "data/raw/2026-11-11_*.csv" --model analysis/models/presence_rf.joblib

For every file it prints how many windows the model calls "person" and, because
each recording has one label, how many of those decisions are correct.
"""

import argparse
import glob
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

import csi_pipeline as cp

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", help="logger CSV files or glob patterns")
    ap.add_argument("--model", default=str(HERE / "models" / "presence_rf.joblib"))
    ap.add_argument("--skip-start", type=float, default=10.0)
    args = ap.parse_args()

    bundle = joblib.load(args.model)
    cols = bundle["feature_cols"]
    print(f"Model trained on {len(bundle['trained_on'])} recordings "
          f"({bundle['trained_on'][0][:10]} ... {bundle['trained_on'][-1][:10]}), senders {', '.join(bundle['links'])}\n")

    files = sorted({f for pattern in args.files for f in glob.glob(pattern)})
    rows = []
    for f in files:
        name = Path(f).stem
        if name in bundle["trained_on"]:
            print(f"  {name}: skipped, the model was trained on it")
            continue
        try:
            sess = cp.load_logger_csv(f)
            feats = cp.session_features(sess, bundle["window"], bundle["step"], args.skip_start)
        except Exception as e:
            print(f"  {name}: skipped ({e})")
            continue
        missing = [c for c in cols if c not in feats.columns]
        if missing:
            print(f"  {name}: skipped, sender(s) missing: {', '.join(sorted({c.split('__')[0] for c in missing}))}")
            continue
        prob = bundle["model"].predict_proba(feats[cols])[:, 1]
        pred = (prob >= 0.5).astype(int)
        smooth = cp.smooth_k_of_n(pred)
        truth = int(feats["y"].iloc[0])
        rows.append({
            "recording": name,
            "label": sess.behaviour,
            "minutes": round(sess.t[-1] / 60, 1),
            "windows": len(feats),
            "called person": pred.mean(),
            "correct": (pred == truth).mean(),
            "correct (2-of-3)": (smooth == truth).mean(),
        })

    if not rows:
        raise SystemExit("No recordings to evaluate.")
    df = pd.DataFrame(rows).set_index("recording")
    pd.set_option("display.width", 200)
    print(df.to_string(formatters={c: "{:.1%}".format for c in ["called person", "correct", "correct (2-of-3)"]}))
    print("\nFor an 'empty' recording, 'called person' is the false-alarm rate; "
          "for any other label it is the detection rate.")


if __name__ == "__main__":
    main()
