"""Non-AI baseline: one fixed, hand-chosen threshold on how much the CSI varies.

Rules (all checkable by hand)
-----------------------------
1. Amplitude of a subcarrier = sqrt(imaginary^2 + real^2).
2. A subcarrier is "active" if its mean amplitude in the window is >= 0.5
   (guard/null subcarriers are always 0).
3. Every packet is divided by its own mean amplitude over the active subcarriers
   (removes the ESP32's automatic gain changes).
4. variation score of a sender = mean over active subcarriers of the standard
   deviation over time (population std, ddof = 0) of the normalised amplitude.
5. A sender needs >= MIN_PACKETS packets in the window, else INSUFFICIENT_DATA;
   with no active subcarrier its status is NO_SIGNAL.
6. zone score = mean of the variation scores of the senders whose status is OK.
7. Decision: PERSON if zone score > THRESHOLD, otherwise EMPTY. If no sender is OK:
   NO_SIGNAL when at least one sender had enough packets but no signal, else
   INSUFFICIENT_DATA. A session without packets gives NO_DATA.
"""

import math

THRESHOLD = 0.05      # chosen by hand: midway between syn_01_empty (0.035) and syn_03_person (0.070)
MIN_PACKETS = 10      # per sender per 2 s window (expected: 40)
MIN_AMPLITUDE = 0.5
WINDOW_S = 2.0


def parse_csi(text, expected_len=None):
    """'3 4 9 12 ...' -> list of ints. Returns None for a malformed row."""
    if text is None:
        return None
    parts = str(text).split()
    if not parts or len(parts) % 2:
        return None
    try:
        values = [int(v) for v in parts]
    except ValueError:
        return None
    if expected_len is not None and len(values) != expected_len:
        return None
    if any(v < -128 or v > 127 for v in values):
        return None
    return values


def amplitudes(values):
    """(imaginary, real) pairs -> amplitude per subcarrier."""
    return [math.hypot(values[i], values[i + 1]) for i in range(0, len(values), 2)]


def variation_score(packets):
    """packets: list of amplitude lists (one per packet, same length).

    Returns (score, n_active). score is None if there is no active subcarrier.
    """
    n_sc = len(packets[0])
    means = [sum(p[k] for p in packets) / len(packets) for k in range(n_sc)]
    active = [k for k in range(n_sc) if means[k] >= MIN_AMPLITUDE]
    if not active:
        return None, 0
    normed = []
    for p in packets:
        level = sum(p[k] for k in active) / len(active)
        normed.append([p[k] / level if level > 0 else 0.0 for k in active])
    stds = []
    for j in range(len(active)):
        col = [row[j] for row in normed]
        mu = sum(col) / len(col)
        stds.append(math.sqrt(sum((x - mu) ** 2 for x in col) / len(col)))
    return sum(stds) / len(stds), len(active)


def score_sender(amp_packets):
    """-> (status, score, n_active) for one sender in one window."""
    if len(amp_packets) < MIN_PACKETS:
        return "INSUFFICIENT_DATA", None, 0
    score, n_active = variation_score(amp_packets)
    if score is None:
        return "NO_SIGNAL", None, 0
    return "OK", score, n_active


def decide(sender_results):
    """sender_results: list of (status, score). -> (zone_score, decision)."""
    if not sender_results:
        return None, "NO_DATA"
    ok = [s for st, s in sender_results if st == "OK"]
    if not ok:
        if any(st == "NO_SIGNAL" for st, _ in sender_results):
            return None, "NO_SIGNAL"
        return None, "INSUFFICIENT_DATA"
    zone = sum(ok) / len(ok)
    return zone, ("PERSON" if zone > THRESHOLD else "EMPTY")
