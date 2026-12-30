# ====================== 影像管理数据库 ======================
"""SQLite 存储病例记录、分割状态与结果元数据。"""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .. import config


def _conn():
    conn = sqlite3.connect(str(config.DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _conn() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            kind TEXT NOT NULL,          -- 2D | 3D
            file_path TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'unsegmented',  -- unsegmented | segmenting | segmented | error
            progress INTEGER DEFAULT 0,
            model_key TEXT,
            model_name TEXT,
            result_mask TEXT,
            result_prob TEXT,
            result_nifti TEXT,
            overlay_png TEXT,
            triplanar_png TEXT,
            render_png TEXT,
            rotation_gif TEXT,
            mesh_json TEXT,
            report_html TEXT,
            report_pdf TEXT,
            metrics_json TEXT,
            error TEXT,
            note TEXT DEFAULT '',
            subject TEXT DEFAULT '',
            created_at TEXT,
            updated_at TEXT
        )""")
        # 兼容旧库：缺列则补齐
        cols = {r["name"] for r in c.execute("PRAGMA table_info(cases)").fetchall()}
        if "mesh_json" not in cols:
            c.execute("ALTER TABLE cases ADD COLUMN mesh_json TEXT")


def add_case(name: str, kind: str, file_path: str, subject: str = "", note: str = "") -> int:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO cases(name,kind,file_path,status,subject,note,created_at,updated_at) "
            "VALUES(?,?,?,'unsegmented',?,?,?,?)",
            (name, kind, file_path, subject, note, now, now))
        return int(cur.lastrowid)


def get_case(case_id: int):
    with _conn() as c:
        r = c.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        return dict(r) if r else None


def list_cases(status: str | None = None, kind: str | None = None):
    sql, args = "SELECT * FROM cases WHERE 1=1", []
    if status:
        sql += " AND status=?"; args.append(status)
    if kind:
        sql += " AND kind=?"; args.append(kind)
    sql += " ORDER BY id DESC"
    with _conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def update_case(case_id: int, **fields):
    if not fields:
        return
    fields["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sets = ",".join(f"{k}=?" for k in fields)
    with _conn() as c:
        c.execute(f"UPDATE cases SET {sets} WHERE id=?", (*fields.values(), case_id))


def delete_case(case_id: int):
    with _conn() as c:
        c.execute("DELETE FROM cases WHERE id=?", (case_id,))


def stats():
    with _conn() as c:
        rows = c.execute("SELECT status, COUNT(*) n FROM cases GROUP BY status").fetchall()
        kinds = c.execute("SELECT kind, COUNT(*) n FROM cases GROUP BY kind").fetchall()
    return {"by_status": {r["status"]: r["n"] for r in rows},
            "by_kind": {r["kind"]: r["n"] for r in kinds}}


init_db()
