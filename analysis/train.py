"""Train and compare the presence models, testing on recordings the model never saw.

Models
------
- Threshold baseline: alarm when the signal varies more than X times the
  empty-room baseline (X is chosen on the training sessions). No learning.
- Random Forest: main model.
- SVM (RBF kernel): comparison.

Evaluation: leave-one-session-out. Each recording session is held out once
and the models are trained on all the others, so overlapping windows from the
same recording never end up in both training and test data.

Examples
--------
My own recordings (files from logger/csi_logger.py):
    python analysis/train.py --data "data/raw/*.csv"

Practice on the IALR recordings (clone github.com/IALR/csi-motion-detection first):
    python analysis/train.py --ialr data/external/csi-motion-detection
"""

import argparse
import glob
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

import csi_pipeline as cp

HERE = Path(__file__).resolve().parent


def load_sessions(args):
    if args.ialr:
        folders = sorted(p for p in Path(args.ialr).glob("*_data") if (p / "all_csi_data.csv").exists())
        return [cp.load_ialr_folder(f) for f in folders]
    files = sorted(glob.glob(args.data))
    return [cp.load_logger_csv(f) for f in files]


def features_for(sess, sessions, args):
    """Calibrate every recording on a *different* empty-room recording, as the
    real system will work: calibrate once, then watch.

    - A recording that holds both labels (e.g. the IALR sessions) calibrates on
      its own first empty seconds.
    - Otherwise (my one-label files) it uses the other empty recording of the
      same day made closest before it, or the closest after it if none came
      before. File names start with the date: 2026-11-10_empty_01.
    """
    if sess.y.min() == 0 and sess.y.max() == 1:
        return cp.session_features(sess, args.window, args.step)
    day = sess.name[:10]
    empties = [o for o in sessions
               if o is not sess and o.name[:10] == day and (o.y == 0).sum() >= 10]
    if not empties:
        raise SystemExit(f"{sess.name}: no other empty-room recording from the same day to calibrate with. "
                         "Record at least two 'empty' sessions on every recording day.")
    before = [o for o in empties if o.start <= sess.start]
    ref = max(before, key=lambda o: o.start) if before else min(empties, key=lambda o: o.start)
    print(f"  {sess.name}: calibrated with {ref.name}")
    return cp.session_features(sess, args.window, args.step, baselines=cp.session_baselines(ref))


def metrics(y, p):
    y, p = np.asarray(y), np.asarray(p)
    empty, person = y == 0, y == 1
    return {
        "accuracy": accuracy_score(y, p),
        "f1": f1_score(y, p, zero_division=0),
        "detection_rate": p[person].mean() if person.any() else np.nan,
        "false_alarm_rate": p[empty].mean() if empty.any() else np.nan,
    }


class ThresholdBaseline:
    """One rule on one feature: alarm if the variation ratio is above a threshold."""

    def __init__(self, column):
        self.column = column

    def fit(self, X, y):
        x = X[self.column].to_numpy()
        best = (-1, 1.0)
        for thr in np.quantile(x, np.linspace(0.01, 0.99, 197)):
            p = (x > thr).astype(int)
            bal = 0.5 * (p[y == 1].mean() + (1 - p[y == 0]).mean())
            best = max(best, (bal, thr))
        self.threshold = best[1]
        return self

    def predict(self, X):
        return (X[self.column].to_numpy() > self.threshold).astype(int)


def make_models(feature_cols):
    # Average the variation ratio over all links for the one-feature baseline.
    return {
        "Threshold baseline": lambda: ThresholdBaseline("var_ratio_mean__all"),
        "Random Forest": lambda: RandomForestClassifier(
            n_estimators=300, min_samples_leaf=2, class_weight="balanced", random_state=0, n_jobs=-1),
        "SVM": lambda: make_pipeline(StandardScaler(), SVC(kernel="rbf", C=1.0, class_weight="balanced")),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--data", help='glob of my recordings, e.g. "data/raw/*.csv"')
    src.add_argument("--ialr", help="folder of the cloned IALR csi-motion-detection repository")
    ap.add_argument("--window", type=float, default=1.5, help="window length in seconds")
    ap.add_argument("--step", type=float, default=0.75, help="step between windows in seconds")
    ap.add_argument("--report", default=None, help="markdown file for the results")
    args = ap.parse_args()

    sessions = load_sessions(args)
    if len(sessions) < 2:
        raise SystemExit("Need at least 2 recording sessions to test on unseen data.")
    feats = pd.concat([features_for(s, sessions, args) for s in sessions], ignore_index=True)
    if feats["y"].nunique() < 2:
        raise SystemExit("After calibration there are test windows of only one class. Record longer "
                         "sessions (the first 10 s of empty data are used for calibration) with both "
                         "'empty' and 'person' recordings.")
    feature_cols = [c for c in feats.columns if "__" in c]
    if feats[feature_cols].isna().any().any():
        raise SystemExit("Sessions have different links (sender MACs); use the same senders in every recording.")
    feats["var_ratio_mean__all"] = feats[[c for c in feature_cols if c.endswith("__var_ratio_mean")]].mean(axis=1)

    print(f"{len(sessions)} sessions, {len(feats)} windows "
          f"({int((feats.y == 0).sum())} empty, {int((feats.y == 1).sum())} person), "
          f"{len(feature_cols)} features")

    models = make_models(feature_cols)
    preds = {name: np.zeros(len(feats), dtype=int) for name in models}
    for held_out in feats["session"].unique():
        test = feats["session"] == held_out
        Xtr, ytr = feats.loc[~test], feats.loc[~test, "y"].to_numpy()
        Xte = feats.loc[test]
        for name, make in models.items():
            cols = ["var_ratio_mean__all"] if name == "Threshold baseline" else feature_cols
            m = make().fit(Xtr[cols], ytr)
            preds[name][test.to_numpy()] = m.predict(Xte[cols])

    # Smoothing: alarm only if 2 of the last 3 windows agree (per session, in time order).
    smooth = np.zeros(len(feats), dtype=int)
    for sname, idx in feats.groupby("session").groups.items():
        order = feats.loc[idx].sort_values("t").index
        smooth[order] = cp.smooth_k_of_n(preds["Random Forest"][order])
    preds["Random Forest + 2-of-3 smoothing"] = smooth

    y = feats["y"].to_numpy()
    summary = pd.DataFrame({name: metrics(y, p) for name, p in preds.items()}).T
    per_session = pd.DataFrame({
        s: {name: accuracy_score(y[feats.session == s], p[feats.session == s]) for name, p in preds.items()}
        for s in feats["session"].unique()
    }).T

    rf = models["Random Forest"]().fit(feats[feature_cols], y)
    importance = pd.Series(rf.feature_importances_, index=feature_cols).sort_values(ascending=False)

    pd.set_option("display.float_format", lambda v: f"{v:.3f}")
    print("\nLeave-one-session-out results (all windows):")
    print(summary)
    print("\nAccuracy per held-out session:")
    print(per_session)
    print("\nRandom Forest feature importance:")
    print(importance.head(10))

    if args.report:
        out = Path(args.report)
        out.parent.mkdir(parents=True, exist_ok=True)
        src_name = f"IALR recordings ({args.ialr})" if args.ialr else f"my recordings ({args.data})"
        out.write_text(
            f"# Results: {src_name}\n\n"
            f"{len(sessions)} sessions, {len(feats)} windows of {args.window} s "
            f"({int((y == 0).sum())} empty, {int((y == 1).sum())} person). "
            "Leave-one-session-out: every session is tested by a model that never saw it.\n\n"
            "## Overall\n\n" + summary.to_markdown(floatfmt=".3f") +
            "\n\n## Accuracy per held-out session\n\n" + per_session.to_markdown(floatfmt=".3f") +
            "\n\n## Random Forest feature importance\n\n" + importance.to_frame("importance").to_markdown(floatfmt=".3f") + "\n"
        )
        print(f"\nReport written to {out}")


if __name__ == "__main__":
    main()
