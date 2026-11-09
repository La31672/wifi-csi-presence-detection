"""Shared CSI pipeline: loading, preprocessing, windows and features.

Used by train.py. The same functions will later run on live data, so training
and live detection can never drift apart.

Steps
-----
1. Load a session  -> time (s), amplitude matrix (packets x subcarriers), RSSI, label, link.
2. Preprocess      -> drop dead subcarriers, divide each packet by its mean amplitude
                      (removes the ESP32's automatic gain jumps).
3. Calibrate       -> per link, the first seconds of "empty" data give the room's
                      normal profile and normal amount of variation.
4. Windows         -> 1-2 s windows per link, labelled by majority.
5. Features        -> how much the signal varies, compared with the empty-room baseline.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

EPS = 1e-6

# Labels used in my recordings. Anything that is not "empty" counts as a person.
EMPTY_LABELS = {"empty", "0", "EMPTY"}


@dataclass
class Session:
    name: str                 # e.g. "2026-11-10_person_01" (used to split train/test)
    link: np.ndarray          # sender MAC per packet (one link = one sender)
    t: np.ndarray             # time in seconds, per packet
    amp: np.ndarray           # amplitude, packets x subcarriers
    rssi: np.ndarray          # dBm, per packet
    y: np.ndarray             # 0 = empty, 1 = person, per packet
    start: float = 0.0        # laptop time of the first packet (orders recordings)


# ---------------------------------------------------------------- loading

def raw_to_amplitude(csi_bytes, first_word_invalid=False):
    """ESP32 CSI bytes come in pairs (imaginary, real) per subcarrier.

    Amplitude = sqrt(real^2 + imaginary^2). When first_word_invalid is set the
    first 4 bytes (2 subcarriers) are garbage, so they are zeroed.
    """
    b = np.asarray(csi_bytes, dtype=float)
    b = b[: len(b) // 2 * 2]
    imag, real = b[0::2], b[1::2]
    amp = np.sqrt(real ** 2 + imag ** 2)
    if first_word_invalid:
        amp[:2] = 0.0
    return amp


def _unwrap_us(ts):
    """The receiver's microsecond timer is 32-bit and wraps after ~71 minutes."""
    ts = np.asarray(ts, dtype=np.int64)
    out = ts.copy()
    wraps = np.cumsum(np.r_[0, np.diff(ts) < -(1 << 31)])
    return out + wraps * (1 << 32)


def load_logger_csv(path):
    """Load one file written by logger/csi_logger.py (my own recordings)."""
    path = Path(path)
    df = pd.read_csv(path, dtype={"sender_mac": str, "label": str, "csi": str})
    # Packets of one link must all have the same CSI length; keep the most common one.
    df = df[df["len"] == df.groupby("sender_mac")["len"].transform(lambda s: s.mode().iloc[0])]
    amps = np.vstack([
        raw_to_amplitude([int(v) for v in s.split()], bool(int(fw)))
        for s, fw in zip(df["csi"], df["first_word"])
    ])
    t = (_unwrap_us(df["local_timestamp"].to_numpy()) - int(df["local_timestamp"].iloc[0])) / 1e6
    y = (~df["label"].astype(str).isin(EMPTY_LABELS)).astype(int).to_numpy()
    start = float(df["host_time"].iloc[0]) if "host_time" in df else 0.0
    return Session(path.stem, df["sender_mac"].to_numpy(), t, amps, df["rssi"].to_numpy(float), y, start)


def load_ialr_folder(folder):
    """Load one recording folder from the IALR csi-motion-detection project (MIT licence).

    Their CSV already holds amplitudes (amp_0..amp_127). Label 0 = empty,
    2 = moving. Rows marked 'settling' (label just changed) are dropped.
    """
    folder = Path(folder)
    df = pd.read_csv(folder / "all_csi_data.csv")
    df = df[df["settling"] == 0].sort_values("host_unix_us")
    amp_cols = [c for c in df.columns if c.startswith("amp_")]
    t = (df["host_unix_us"].to_numpy() - df["host_unix_us"].iloc[0]) / 1e6
    y = (df["label"].to_numpy() != 0).astype(int)
    link = np.full(len(df), "link0", dtype=object)
    return Session(folder.name, link, t, df[amp_cols].to_numpy(float), df["rssi"].to_numpy(float), y)


# ---------------------------------------------------------------- preprocessing

def active_subcarriers(amp, min_mean=0.5):
    """Guard and null subcarriers are always (almost) zero: find the useful ones."""
    return amp.mean(axis=0) > min_mean


def normalise(amp, keep):
    """Keep useful subcarriers and divide each packet by its mean amplitude.

    The ESP32 changes its receiver gain on its own; this removes that jump so
    only the *shape* across subcarriers is left, which is what a person changes.
    """
    a = amp[:, keep]
    return a / (a.mean(axis=1, keepdims=True) + EPS)


# ---------------------------------------------------------------- windows + features

FEATURE_NAMES = [
    "var_ratio_mean",   # temporal std per subcarrier / baseline std, averaged
    "var_ratio_p90",    # same, 90th percentile across subcarriers
    "var_ratio_max",    # same, maximum
    "diff_ratio",       # packet-to-packet change / baseline change
    "profile_dist",     # distance of the window's mean shape from the empty-room shape
    "band_power",       # share of signal energy in 0.5-5 Hz (body movement)
    "rssi_delta",       # mean RSSI minus baseline RSSI
    "rssi_std",         # RSSI spread inside the window
]


@dataclass
class Baseline:
    keep: np.ndarray
    profile: np.ndarray
    std: np.ndarray
    diff: float
    dist: float
    rssi: float


def make_baseline(t, amp, rssi, y, seconds=10.0):
    """Empty-room reference from the first `seconds` of empty data on this link."""
    empty = np.where(y == 0)[0]
    if len(empty) < 10:
        raise ValueError("need at least some empty-room packets to calibrate")
    t_empty = t[empty]
    sel = empty[t_empty <= t_empty[0] + seconds]
    keep = active_subcarriers(amp[sel])
    a = normalise(amp[sel], keep)
    profile = a.mean(axis=0)
    std = a.std(axis=0) + EPS
    diff = float(np.abs(np.diff(a, axis=0)).mean()) + EPS
    dist = float(np.linalg.norm(a - profile, axis=1).mean()) + EPS
    return Baseline(keep, profile, std, diff, dist, float(rssi[sel].mean())), sel


def _band_power(a, fs):
    """Share of energy between 0.5 and 5 Hz in the mean-removed signal."""
    x = a - a.mean(axis=0)
    if len(x) < 8 or fs <= 1:
        return 0.0
    spec = np.abs(np.fft.rfft(x, axis=0)) ** 2
    f = np.fft.rfftfreq(len(x), d=1 / fs)
    total = spec[f > 0].sum() + EPS
    band = spec[(f >= 0.5) & (f <= min(5.0, fs / 2))].sum()
    return float(band / total)


def window_features(a, rssi, base, fs):
    std = a.std(axis=0)
    ratio = std / base.std
    return [
        float(ratio.mean()),
        float(np.percentile(ratio, 90)),
        float(ratio.max()),
        float(np.abs(np.diff(a, axis=0)).mean() / base.diff) if len(a) > 1 else 0.0,
        float(np.linalg.norm(a.mean(axis=0) - base.profile) / base.dist),
        _band_power(a, fs),
        float(rssi.mean() - base.rssi),
        float(rssi.std()),
    ]


def session_baselines(sess, calib_s=10.0):
    """Empty-room baseline for every link of a session that contains empty data."""
    out = {}
    for li in sorted(set(sess.link)):
        m = sess.link == li
        base, sel = make_baseline(sess.t[m], sess.amp[m], sess.rssi[m], sess.y[m], calib_s)
        out[li] = (base, (sess.t[m][sel].min(), sess.t[m][sel].max()))
    return out


def session_features(sess, window_s=1.5, step_s=0.75, calib_s=10.0, min_packets=5, purity=0.8,
                     baselines=None):
    """Features for one session: one row per time window, links side by side.

    Returns a DataFrame with columns <link>__<feature>, plus 'session', 't' and 'y'.
    Windows that overlap the calibration period, mix labels, or have too few
    packets on any link are dropped.

    `baselines` (from session_baselines of an empty-room recording) is used for a
    session that has no empty data of its own, e.g. a "person" recording.
    """
    rows = {}
    links = sorted(set(sess.link))
    calib = []          # (start, end) of each link's calibration data
    prepared = {}
    own = baselines is None
    for li in links:
        m = sess.link == li
        t, amp, rssi, y = sess.t[m], sess.amp[m], sess.rssi[m], sess.y[m]
        if own:
            base, sel = make_baseline(t, amp, rssi, y, calib_s)
            calib.append((t[sel].min(), t[sel].max()))
        else:
            if li not in baselines:
                raise ValueError(f"no empty-room baseline for sender {li}")
            base = baselines[li][0]
        fs = (len(t) - 1) / (t[-1] - t[0] + EPS)
        prepared[li] = (t, normalise(amp, base.keep), rssi, y, base, fs)

    t_start = max(p[0][0] for p in prepared.values())
    t_end = min(p[0][-1] for p in prepared.values())
    starts = np.arange(t_start, t_end - window_s, step_s)
    for s in starts:
        # The calibration data is the reference itself: never test on it.
        if any(s < c1 and s + window_s > c0 for c0, c1 in calib):
            continue
        feats, labels, ok = [], [], True
        for li in links:
            t, a, rssi, y, base, fs = prepared[li]
            m = (t >= s) & (t < s + window_s)
            if m.sum() < min_packets:
                ok = False
                break
            feats += window_features(a[m], rssi[m], base, fs)
            labels.append(y[m])
        if not ok:
            continue
        lab = np.concatenate(labels)
        share = lab.mean()
        if purity > share > 1 - purity:     # window straddles a label change
            continue
        rows[s] = feats + [int(share >= 0.5)]

    cols = [f"{li}__{f}" for li in links for f in FEATURE_NAMES] + ["y"]
    df = pd.DataFrame.from_dict(rows, orient="index", columns=cols)
    df.index.name = "t"
    df = df.reset_index()
    df.insert(0, "session", sess.name)
    return df


def smooth_k_of_n(pred, k=2, n=3):
    """Alarm only when at least k of the last n windows say 'person'."""
    pred = np.asarray(pred, dtype=int)
    out = np.zeros_like(pred)
    for i in range(len(pred)):
        out[i] = int(pred[max(0, i - n + 1): i + 1].sum() >= k)
    return out
