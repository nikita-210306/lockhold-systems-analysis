PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS cells(id TEXT PRIMARY KEY);
INSERT OR IGNORE INTO cells VALUES ('A-01'),('A-02');
CREATE TABLE IF NOT EXISTS reservations(
 id TEXT PRIMARY KEY, cell_id TEXT NOT NULL REFERENCES cells(id),
 order_id TEXT NOT NULL, expires_at INTEGER NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('HELD','CANCELLED','EXPIRED'))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_cell ON reservations(cell_id) WHERE status='HELD';
CREATE UNIQUE INDEX IF NOT EXISTS one_order ON reservations(order_id) WHERE status='HELD';
CREATE TABLE IF NOT EXISTS requests(key TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, reservation_id TEXT NOT NULL REFERENCES reservations(id), response TEXT NOT NULL);
