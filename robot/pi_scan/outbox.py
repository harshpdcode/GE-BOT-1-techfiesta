"""Durable local package store. A record is committed before any network call."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


class ScanOutbox:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS scans (
                id TEXT PRIMARY KEY,
                captured_at TEXT NOT NULL,
                image_path TEXT NOT NULL,
                model_json TEXT NOT NULL,
                sensor_json TEXT NOT NULL,
                gps_json TEXT NOT NULL DEFAULT '{}',
                lat REAL,
                lon REAL,
                upload_state TEXT NOT NULL DEFAULT 'pending',
                server_scan_id TEXT,
                last_error TEXT
            )"""
        )
        columns = {str(row[1]) for row in self.db.execute("PRAGMA table_info(scans)").fetchall()}
        if "gps_json" not in columns:
            self.db.execute("ALTER TABLE scans ADD COLUMN gps_json TEXT NOT NULL DEFAULT '{}'")
        self.db.commit()

    def add(self, scan_id: str, captured_at: str, image_path: Path, model: dict[str, Any], sensor: dict[str, Any], gps: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT INTO scans (id,captured_at,image_path,model_json,sensor_json,gps_json,lat,lon) VALUES (?,?,?,?,?,?,?,?)",
            (scan_id, captured_at, str(image_path), json.dumps(model), json.dumps(sensor), json.dumps(gps), gps.get("lat"), gps.get("lon")),
        )
        self.db.commit()

    def pending(self, limit: int = 20) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM scans WHERE upload_state='pending' ORDER BY captured_at LIMIT ?", (limit,)).fetchall()

    def uploaded(self, scan_id: str, server_scan_id: str, complete: bool = True) -> None:
        state = "uploaded" if complete else "partial_no_gps"
        self.db.execute("UPDATE scans SET upload_state=?, server_scan_id=?, last_error=NULL WHERE id=?", (state, server_scan_id, scan_id))
        self.db.commit()

    def failed(self, scan_id: str, reason: str) -> None:
        self.db.execute("UPDATE scans SET last_error=? WHERE id=?", (reason[:500], scan_id))
        self.db.commit()

    def close(self) -> None:
        self.db.close()
