CREATE TABLE vessels (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    last_ping TEXT NOT NULL
);

INSERT INTO vessels VALUES
    (101, 'SS Declusor Horizon', 'ACTIVE', '2026-10-18 20:15:00'),
    (102, 'MV Northern Star', 'DOCKED', '2026-10-18 19:50:12'),
    (103, 'SV Atlantic Vector', 'TRANSIT', '2026-10-18 20:12:44');

CREATE TABLE service_accounts (
    username TEXT NOT NULL,
    role TEXT NOT NULL,
    password_hint TEXT NOT NULL,
    api_token TEXT NOT NULL
);

INSERT INTO service_accounts VALUES (
    'svc_telemetry',
    'telemetry-operator',
    'Password passed to telemetry_daemon.py via ENV and cached in local Redis',
    'tok_live_99a8b7c6d5e4f3g2h1'
);

CREATE TABLE maintenance_logs (
    id INTEGER PRIMARY KEY,
    vessel_id INTEGER NOT NULL,
    operator TEXT NOT NULL,
    note TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);

INSERT INTO maintenance_logs VALUES
    (1, 101, 'svc_telemetry', 'Rotated Redis cache keys; verify /etc/draftsman/telemetry.conf', '2026-10-17 09:10:00'),
    (2, 102, 'ops_admin', 'Healthcheck binary restricted to group telemetry (/usr/local/bin/healthcheck)', '2026-10-18 11:45:00');
