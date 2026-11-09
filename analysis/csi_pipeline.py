"""Shared CSI pipeline: loading, preprocessing, windows and features.

Used by train.py. The same functions will later run on live data, so training
and live detection can never drift apart.

Steps
-----
1. Load a session  -> time (s), amplitude matrix (packets x subcarriers), RSSI, label, link.
2. Preprocess      -> drop dead subcarriers, divide each packet by its mean amplitude
                      (removes the ESP32's automatic gain jumps).
3. Windows         -> 1-2 s windows per link, labelled by majority; the first
                      10 s of each recording are skipped.
4. Features        -> how much the signal moves inside each window, compared with its own noise.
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
    behaviour: str = ""       # label of a one-label recording: person, still, fidget, ...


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
    if len(df) < 50:
        raise ValueError(f"only {len(df)} packets")
    # Packets of one link must all have the same CSI length; keep the most common one.
    df = df[df["len"] == df.groupby("sender_mac")["len"].transform(lambda s: s.mode().iloc[0])]
    amps = np.vstack([
        raw_to_amplitude([int(v) for v in s.split()], bool(int(fw)))
        for s, fw in zip(df["csi"], df["first_word"])
    ])
    t = (_unwrap_us(df["local_timestamp"].to_numpy()) - int(df["local_timestamp"].iloc[0])) / 1e6
    y = (~df["label"].astype(str).isin(EMPTY_LABELS)).astype(int).to_numpy()
    start = float(df["host_time"].iloc[0]) if "host_time" in df else 0.0
    behaviour = str(df["label"].mode().iloc[0])
    return Session(path.stem, df["sender_mac"].to_numpy(), t, amps, df["rssi"].to_numpy(float), y, start,
                   behaviour)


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
#
# Features only look inside each window, and they compare movement with the
# signal's own noise, so they do not depend on how strong the signal is.
#
# History (see docs/decision-log.md):
# 1. Features relative to an empty-room calibration failed: the signal level
#    jumped by up to 13 dB between empty recordings minutes apart.
# 2. Raw variation features (std, packet-to-packet change) mixed up "clean signal"
#    with "person": an empty room with a strong signal looked like someone
#    fidgeting. Movement relative to noise was 0.41-0.43 in all empty rooms.

FEATURE_NAMES = [
    "motion_ratio",      # slow movement / packet-to-packet noise, median over subcarriers
    "motion_ratio_p90",  # same, 90th percentile over subcarriers
    "band_power",        # share of signal energy in 0.5-5 Hz (body movement)
    "rssi_std",          # RSSI spread inside the window
]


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


def window_features(a, rssi, fs):
    """Features of one window: a = normalised amplitudes (packets x subcarriers)."""
    k = 5 if len(a) >= 8 else max(2, len(a) // 2)
    kernel = np.ones(k) / k
    slow = np.apply_along_axis(lambda c: np.convolve(c, kernel, mode="valid"), 0, a).std(axis=0)
    noise = np.abs(np.diff(a, axis=0)).mean(axis=0) + EPS
    ratio = slow / noise
    return [
        float(np.median(ratio)),
        float(np.percentile(ratio, 90)),
        _band_power(a, fs),
        float(rssi.std()),
    ]


def session_features(sess, window_s=1.5, step_s=0.75, skip_start_s=10.0, min_packets=5, purity=0.8):
    """Features for one session: one row per time window, links side by side.

    Returns a DataFrame with columns <link>__<feature>, plus 'session', 't' and 'y'.
    The first `skip_start_s` seconds are dropped (that is when I start the logger
    and leave the room). Windows that mix labels or have too few packets on any
    link are dropped.
    """
    rows = {}
    links = sorted(set(sess.link))
    prepared = {}
    for li in links:
        m = sess.link == li
        t, amp, rssi, y = sess.t[m], sess.amp[m], sess.rssi[m], sess.y[m]
        keep = active_subcarriers(amp)
        fs = (len(t) - 1) / (t[-1] - t[0] + EPS)
        prepared[li] = (t, normalise(amp, keep), rssi, y, fs)

    t_start = max(p[0][0] for p in prepared.values()) + skip_start_s
    t_end = min(p[0][-1] for p in prepared.values())
    for s in np.arange(t_start, t_end - window_s, step_s):
        feats, labels, ok = [], [], True
        for li in links:
            t, a, rssi, y, fs = prepared[li]
            m = (t >= s) & (t < s + window_s)
            if m.sum() < min_packets:
                ok = False
                break
            feats += window_features(a[m], rssi[m], fs)
            labels.append(y[m])
        if not ok:
            continue
        share = np.concatenate(labels).mean()
        if purity > share > 1 - purity:     # window straddles a label change
            continue
        rows[s] = feats + [int(share >= 0.5)]

    cols = [f"{li}__{f}" for li in links for f in FEATURE_NAMES] + ["y"]
    df = pd.DataFrame.from_dict(rows, orient="index", columns=cols)
    df.index.name = "t"
    df = df.reset_index()
    df.insert(0, "session", sess.name)
    # Behaviour per window: "empty", or the recording's label (person, still, fidget ...).
    df["behaviour"] = np.where(df["y"] == 0, "empty", sess.behaviour or "person")
    return df


def smooth_k_of_n(pred, k=2, n=3):
    """Alarm only when at least k of the last n windows say 'person'."""
    pred = np.asarray(pred, dtype=int)
    out = np.zeros_like(pred)
    for i in range(len(pred)):
        out[i] = int(pred[max(0, i - n + 1): i + 1].sum() >= k)
    return out
