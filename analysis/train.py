"""Train and compare the presence models, testing on recordings the model never saw.

Models
------
- Threshold baseline: alarm when the movement-vs-noise ratio is above X
  (X is chosen on the training sessions). No learning.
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
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

import csi_pipeline as cp

HERE = Path(__file__).resolve().parent


def load_sessions(args):
    if args.ialr:
        folders = sorted(p for p in Path(args.ialr).glob("*_data") if (p / "all_csi_data.csv").exists())
        return [cp.load_ialr_folder(f) for f in folders]
    sessions = []
    for f in sorted(glob.glob(args.data)):
        try:
            sessions.append(cp.load_logger_csv(f))
        except Exception as e:          # an empty or broken recording must not stop training
            print(f"  skipped {Path(f).name}: {e}")
    return sessions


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
        "Threshold baseline": lambda: ThresholdBaseline("motion_ratio__all"),
        "Random Forest": lambda: RandomForestClassifier(
            n_estimators=300, min_samples_leaf=2, class_weight="balanced", random_state=0, n_jobs=-1),
        "SVM": lambda: make_pipeline(StandardScaler(), SVC(kernel="rbf", C=1.0, class_weight="balanced")),
        "Logistic Regression": lambda: make_pipeline(StandardScaler(),
                                                     LogisticRegression(class_weight="balanced", max_iter=1000)),
        "Gradient Boosting": lambda: HistGradientBoostingClassifier(
            max_iter=200, learning_rate=0.05, class_weight="balanced", random_state=0),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--data", help='glob of my recordings, e.g. "data/raw/*.csv"')
    src.add_argument("--ialr", help="folder of the cloned IALR csi-motion-detection repository")
    ap.add_argument("--window", type=float, default=1.5, help="window length in seconds")
    ap.add_argument("--step", type=float, default=0.75, help="step between windows in seconds")
    ap.add_argument("--skip-start", type=float, default=10.0,
                    help="seconds dropped at the start of every recording (leaving the room)")
    ap.add_argument("--report", default=None, help="markdown file for the results")
    ap.add_argument("--save-model", default=None,
                    help="save the Random Forest trained on all sessions, e.g. analysis/models/presence_rf.joblib")
    args = ap.parse_args()

    sessions = load_sessions(args)
    if len(sessions) < 2:
        raise SystemExit("Need at least 2 recording sessions to test on unseen data.")
    feats = pd.concat([cp.session_features(s, args.window, args.step, args.skip_start) for s in sessions],
                      ignore_index=True)
    if feats["y"].nunique() < 2:
        raise SystemExit("Only one class in the data: record both 'empty' and 'person' sessions.")
    feature_cols = [c for c in feats.columns if "__" in c]
    if feats[feature_cols].isna().any().any():
        raise SystemExit("Sessions have different links (sender MACs); use the same senders in every recording.")
    feats["motion_ratio__all"] = feats[[c for c in feature_cols if c.endswith("__motion_ratio")]].mean(axis=1)

    print(f"{len(sessions)} sessions, {len(feats)} windows "
          f"({int((feats.y == 0).sum())} empty, {int((feats.y == 1).sum())} person), "
          f"{len(feature_cols)} features")

    models = make_models(feature_cols)
    preds = {name: np.zeros(len(feats), dtype=int) for name in models}
    scores = {name: np.zeros(len(feats)) for name in models}   # for AUC and equal-false-alarm comparison
    for held_out in feats["session"].unique():
        test = feats["session"] == held_out
        Xtr, ytr = feats.loc[~test], feats.loc[~test, "y"].to_numpy()
        Xte = feats.loc[test]
        for name, make in models.items():
            cols = ["motion_ratio__all"] if name == "Threshold baseline" else feature_cols
            m = make().fit(Xtr[cols], ytr)
            preds[name][test.to_numpy()] = m.predict(Xte[cols])
            if name == "Threshold baseline":
                sc = Xte[cols[0]].to_numpy()
            elif hasattr(m, "predict_proba"):
                sc = m.predict_proba(Xte[cols])[:, 1]
            else:                                   # SVM: distance from the decision boundary
                sc = m.decision_function(Xte[cols])
            scores[name][test.to_numpy()] = sc

    # Smoothing: alarm only if 2 of the last 3 windows agree (per session, in time order).
    smooth = np.zeros(len(feats), dtype=int)
    for sname, idx in feats.groupby("session").groups.items():
        order = feats.loc[idx].sort_values("t").index
        smooth[order] = cp.smooth_k_of_n(preds["Random Forest"][order])
    preds["Random Forest + 2-of-3 smoothing"] = smooth

    y = feats["y"].to_numpy()
    summary = pd.DataFrame({name: metrics(y, p) for name, p in preds.items()}).T
    # Threshold-free comparison: AUC, and detection when every model is set to the same 10% false alarms.
    for name, sc in scores.items():
        summary.loc[name, "auc"] = roc_auc_score(y, sc)
        summary.loc[name, "detection_at_10%_false_alarms"] = (sc[y == 1] > np.quantile(sc[y == 0], 0.90)).mean()
    per_session = pd.DataFrame({
        s: {name: accuracy_score(y[feats.session == s], p[feats.session == s]) for name, p in preds.items()}
        for s in feats["session"].unique()
    }).T

    # Share of windows called "person", per behaviour: for empty that is the false-alarm
    # rate, for every other behaviour the detection rate.
    per_behaviour = pd.DataFrame({
        b: {name: p[(feats.behaviour == b).to_numpy()].mean() for name, p in preds.items()}
        for b in sorted(feats["behaviour"].unique(), key=lambda b: (b != "empty", b))
    }).T
    per_behaviour.insert(0, "windows", feats["behaviour"].value_counts())

    rf = models["Random Forest"]().fit(feats[feature_cols], y)
    importance = pd.Series(rf.feature_importances_, index=feature_cols).sort_values(ascending=False)

    if args.save_model:
        # The final model is trained on ALL sessions; the scores above come from held-out tests.
        import joblib
        out = Path(args.save_model)
        out.parent.mkdir(parents=True, exist_ok=True)
        links = sorted({c.split("__")[0] for c in feature_cols})
        joblib.dump({"model": rf, "feature_cols": feature_cols, "links": links,
                     "window": args.window, "step": args.step,
                     "trained_on": sorted(feats["session"].unique())}, out)
        print(f"Model saved to {out} (senders: {', '.join(links)})")

    pd.set_option("display.float_format", lambda v: f"{v:.3f}")
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    print("\nLeave-one-session-out results (all windows):")
    print(summary)
    print("\nShare of windows called 'person', per behaviour (empty = false alarms):")
    print(per_behaviour)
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
            "\n\n## Share of windows called 'person', per behaviour\n\n"
            "For `empty` this is the false-alarm rate; for every other behaviour the detection rate.\n\n"
            + per_behaviour.to_markdown(floatfmt=".3f") +
            "\n\n## Accuracy per held-out session\n\n" + per_session.to_markdown(floatfmt=".3f") +
            "\n\n## Random Forest feature importance\n\n" + importance.to_frame("importance").to_markdown(floatfmt=".3f") + "\n"
        )
        print(f"\nReport written to {out}")


if __name__ == "__main__":
    main()
