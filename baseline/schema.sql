-- Data model for WiFi CSI presence detection (Week 2).
-- One receiver records CSI packets from up to 3 senders. A recording session has one label.
-- The baseline splits each session into fixed time windows, scores every sender in the
-- window and stores one decision per window.

PRAGMA foreign_keys = ON;

-- ESP32-S3 boards (3 senders + 1 receiver)
CREATE TABLE IF NOT EXISTS device (
    device_id    TEXT PRIMARY KEY,                 -- MAC address, e.g. 1a:00:00:00:00:01
    role         TEXT NOT NULL CHECK (role IN ('sender', 'receiver')),
    name         TEXT NOT NULL,                    -- S1, S2, S3, R
    position_x_m REAL,                             -- position in the room (metres), NULL if unknown
    position_y_m REAL
);

-- One recording = one CSV file = one label
CREATE TABLE IF NOT EXISTS session (
    session_id   TEXT PRIMARY KEY,                 -- e.g. syn_03_person
    recorded_at  TEXT NOT NULL,                    -- ISO date-time of the first packet
    location     TEXT NOT NULL,
    label        TEXT NOT NULL CHECK (label IN ('empty', 'person', 'fidget')),
    is_person    INTEGER NOT NULL CHECK (is_person IN (0, 1)),  -- 0 = empty, 1 = person/fidget
    receiver_id  TEXT NOT NULL REFERENCES device(device_id),
    is_synthetic INTEGER NOT NULL DEFAULT 1 CHECK (is_synthetic IN (0, 1)),
    n_rows_read     INTEGER NOT NULL DEFAULT 0,    -- data rows in the file
    n_rows_rejected INTEGER NOT NULL DEFAULT 0,    -- malformed rows not loaded
    n_duplicates    INTEGER NOT NULL DEFAULT 0,    -- repeated packets not loaded
    notes        TEXT
);

-- One received WiFi packet with its CSI
CREATE TABLE IF NOT EXISTS packet (
    session_id  TEXT    NOT NULL REFERENCES session(session_id),
    sender_id   TEXT    NOT NULL REFERENCES device(device_id),
    seq         INTEGER NOT NULL,                  -- sender's packet counter
    t_s         REAL    NOT NULL,                  -- seconds since the session started
    rssi        INTEGER,                           -- dBm, NULL if missing
    channel     INTEGER NOT NULL,
    csi_len     INTEGER NOT NULL,                  -- number of CSI bytes (2 per subcarrier)
    csi         TEXT    NOT NULL,                  -- space-separated (imaginary, real) pairs
    PRIMARY KEY (session_id, sender_id, seq)       -- a repeated packet is a duplicate
);

-- Fixed time window of a session (2 s, no overlap)
CREATE TABLE IF NOT EXISTS window (
    window_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES session(session_id),
    start_s    REAL NOT NULL,
    end_s      REAL NOT NULL,
    n_packets  INTEGER NOT NULL,                   -- all senders together
    UNIQUE (session_id, start_s)
);

-- Baseline score of one sender inside one window
CREATE TABLE IF NOT EXISTS window_score (
    window_id         INTEGER NOT NULL REFERENCES window(window_id),
    sender_id         TEXT    NOT NULL REFERENCES device(device_id),
    n_packets         INTEGER NOT NULL,
    n_active_subcarriers INTEGER NOT NULL,
    variation_score   REAL,                        -- NULL if too few packets or no signal
    status            TEXT NOT NULL CHECK (status IN ('OK', 'INSUFFICIENT_DATA', 'NO_SIGNAL')),
    PRIMARY KEY (window_id, sender_id)
);

-- Decision for the whole zone in one window
CREATE TABLE IF NOT EXISTS prediction (
    window_id    INTEGER NOT NULL REFERENCES window(window_id),
    method       TEXT    NOT NULL,                 -- 'threshold_baseline' (later: AI models)
    zone_score   REAL,                             -- mean of the senders' variation scores
    decision     TEXT    NOT NULL CHECK (decision IN ('EMPTY', 'PERSON', 'INSUFFICIENT_DATA', 'NO_SIGNAL', 'NO_DATA')),
    ground_truth TEXT    NOT NULL CHECK (ground_truth IN ('EMPTY', 'PERSON')),
    PRIMARY KEY (window_id, method)
);
