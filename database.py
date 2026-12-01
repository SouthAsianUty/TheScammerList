import os
import sqlite3
import json
from datetime import datetime
from typing import Optional, List, Dict, Any

DB_NAME = os.getenv("DB_PATH", "scammers.db")


def get_connection(db_path: str = DB_NAME) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db(db_path: str = DB_NAME) -> None:
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        
        # Table of confirmed / approved scammers
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS scammers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                identifier TEXT UNIQUE NOT NULL,          -- Telegram username / ID / wallet / phone
                deal_type TEXT DEFAULT 'General',         -- What was being purchased/dealt
                payment_method TEXT DEFAULT 'Unknown',    -- Binance, Crypto, UPI, Bank Transfer, PayPal, etc.
                payment_address TEXT DEFAULT '',          -- Scammer's UPI / Wallet / Binance ID / Account
                amount TEXT DEFAULT '0',                  -- Amount lost
                reason TEXT NOT NULL,                     -- Description of the scam
                proof_images TEXT DEFAULT '[]',           -- JSON array of proof image filenames
                proof_video TEXT DEFAULT '',              -- Video URL or details
                added_by TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        # Table of scam reports (submitted by users via Web or Telegram Bot)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target TEXT NOT NULL,
                deal_type TEXT DEFAULT 'General',
                payment_method TEXT DEFAULT 'Unknown',
                payment_address TEXT DEFAULT '',
                amount TEXT DEFAULT '0',
                reason TEXT NOT NULL,
                proof_images TEXT DEFAULT '[]',           -- JSON array of proof image filenames
                proof_video TEXT DEFAULT '',
                reporter_id TEXT DEFAULT '',
                reported_by_id TEXT DEFAULT '',
                reported_by_name TEXT DEFAULT 'Web User',
                reporter_contact TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',            -- pending, approved, rejected
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TIMESTAMP,
                reviewed_by TEXT
            )
            """
        )

        # Table for tracking user username & name changes
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS user_history (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


def normalize_identifier(identifier: str) -> str:
    cleaned = identifier.strip().lower()
    if cleaned.startswith("@"):
        cleaned = cleaned[1:]
    return cleaned


def add_scammer(
    identifier: str,
    reason: str,
    added_by: str,
    deal_type: str = "General",
    payment_method: str = "Unknown",
    payment_address: str = "",
    amount: str = "0",
    proof_images: Optional[List[str]] = None,
    proof_video: str = "",
    db_path: str = DB_NAME,
) -> bool:
    norm = normalize_identifier(identifier)
    images_json = json.dumps(proof_images or [])
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO scammers (
                identifier, deal_type, payment_method, payment_address,
                amount, reason, proof_images, proof_video, added_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(identifier) DO UPDATE SET
                deal_type = excluded.deal_type,
                payment_method = excluded.payment_method,
                payment_address = excluded.payment_address,
                amount = excluded.amount,
                reason = excluded.reason,
                proof_images = excluded.proof_images,
                proof_video = excluded.proof_video,
                added_by = excluded.added_by,
                created_at = CURRENT_TIMESTAMP
            """,
            (
                norm,
                deal_type,
                payment_method,
                payment_address,
                amount,
                reason,
                images_json,
                proof_video,
                added_by,
            ),
        )
        conn.commit()
        return True


def remove_scammer(identifier: str, db_path: str = DB_NAME) -> bool:
    norm = normalize_identifier(identifier)
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM scammers WHERE identifier = ?", (norm,))
        deleted = cursor.rowcount > 0
        conn.commit()
        return deleted


def get_scammer_by_id(scammer_id: int, db_path: str = DB_NAME) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM scammers WHERE id = ?", (scammer_id,))
        row = cursor.fetchone()
        if not row:
            return None
        res = dict(row)
        res["proof_images"] = json.loads(res.get("proof_images") or "[]")
        return res


def update_scammer(
    scammer_id: int,
    identifier: str,
    reason: str,
    deal_type: str = "General",
    payment_method: str = "Unknown",
    payment_address: str = "",
    amount: str = "0",
    proof_video: str = "",
    db_path: str = DB_NAME,
) -> bool:
    norm = normalize_identifier(identifier)
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE scammers
            SET identifier = ?, deal_type = ?, payment_method = ?,
                payment_address = ?, amount = ?, reason = ?, proof_video = ?
            WHERE id = ?
            """,
            (
                norm,
                deal_type,
                payment_method,
                payment_address,
                amount,
                reason,
                proof_video,
                scammer_id,
            ),
        )
        updated = cursor.rowcount > 0
        conn.commit()
        return updated


def remove_scammer_by_id(scammer_id: int, db_path: str = DB_NAME) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM scammers WHERE id = ?", (scammer_id,))
        row = cursor.fetchone()
        if not row:
            return None
        cursor.execute("DELETE FROM scammers WHERE id = ?", (scammer_id,))
        conn.commit()
        res = dict(row)
        res["proof_images"] = json.loads(res.get("proof_images") or "[]")
        return res


def find_scammer(query: str, db_path: str = DB_NAME) -> Optional[Dict[str, Any]]:
    norm = normalize_identifier(query)
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM scammers WHERE identifier = ?", (norm,))
        row = cursor.fetchone()
        if row:
            res = dict(row)
            res["proof_images"] = json.loads(res.get("proof_images") or "[]")
            return res

        # Search across payment address as well (e.g., search by Binance ID, UPI ID, or Wallet)
        cursor.execute(
            """
            SELECT * FROM scammers 
            WHERE identifier LIKE ? OR payment_address LIKE ? 
            LIMIT 1
            """,
            (f"%{norm}%", f"%{norm}%"),
        )
        row = cursor.fetchone()
        if row:
            res = dict(row)
            res["proof_images"] = json.loads(res.get("proof_images") or "[]")
            return res
        return None


def list_scammers(
    limit: int = 50,
    offset: int = 0,
    search: str = "",
    payment_method: str = "",
    db_path: str = DB_NAME,
) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        query = "SELECT * FROM scammers WHERE 1=1"
        params: List[Any] = []

        if search:
            s_norm = f"%{search.strip().lower()}%"
            query += " AND (identifier LIKE ? OR payment_address LIKE ? OR reason LIKE ? OR deal_type LIKE ?)"
            params.extend([s_norm, s_norm, s_norm, s_norm])

        if payment_method and payment_method != "all":
            query += " AND payment_method = ?"
            params.append(payment_method)

        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        cursor.execute(query, params)
        rows = cursor.fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["proof_images"] = json.loads(d.get("proof_images") or "[]")
            result.append(d)
        return result


def count_scammers(db_path: str = DB_NAME) -> int:
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM scammers")
        return cursor.fetchone()[0]


def add_report(
    target: str,
    reason: str,
    deal_type: str = "General",
    payment_method: str = "Unknown",
    payment_address: str = "",
    amount: str = "0",
    proof_images: Optional[List[str]] = None,
    proof_video: str = "",
    reported_by_id: str = "",
    reported_by_name: str = "Web User",
    reporter_contact: str = "",
    db_path: str = DB_NAME,
) -> int:
    norm = normalize_identifier(target)
    images_json = json.dumps(proof_images or [])
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO reports (
                target, deal_type, payment_method, payment_address,
                amount, reason, proof_images, proof_video,
                reporter_id, reported_by_id, reported_by_name, reporter_contact
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                norm,
                deal_type,
                payment_method,
                payment_address,
                amount,
                reason,
                images_json,
                proof_video,
                str(reported_by_id),
                str(reported_by_id),
                reported_by_name,
                reporter_contact,
            ),
        )
        conn.commit()
        return cursor.lastrowid


def get_pending_reports(db_path: str = DB_NAME) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM reports WHERE status = 'pending' ORDER BY created_at DESC")
        result = []
        for r in cursor.fetchall():
            d = dict(r)
            d["proof_images"] = json.loads(d.get("proof_images") or "[]")
            result.append(d)
        return result


def get_report_by_id(report_id: int, db_path: str = DB_NAME) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM reports WHERE id = ?", (report_id,))
        row = cursor.fetchone()
        if not row:
            return None
        d = dict(row)
        d["proof_images"] = json.loads(d.get("proof_images") or "[]")
        return d


def resolve_report(
    report_id: int,
    status: str,
    reviewed_by: str = "Admin",
    db_path: str = DB_NAME,
) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM reports WHERE id = ?", (report_id,))
        row = cursor.fetchone()
        if not row:
            return None

        cursor.execute(
            """
            UPDATE reports 
            SET status = ?, reviewed_at = CURRENT_TIMESTAMP, reviewed_by = ? 
            WHERE id = ?
            """,
            (status, reviewed_by, report_id),
        )
        conn.commit()

        d = dict(row)
        d["proof_images"] = json.loads(d.get("proof_images") or "[]")
        return d


def check_and_update_user_history(
    user_id: int,
    username: Optional[str],
    full_name: str,
    db_path: str = DB_NAME,
) -> Optional[Dict[str, Any]]:
    """Checks if a user's @username or display name has changed and updates history"""
    current_username = username.strip().lower() if username else None
    current_name = full_name.strip()

    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM user_history WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()

        if not row:
            # First time user is seen, record them
            cursor.execute(
                """
                INSERT INTO user_history (user_id, username, full_name)
                VALUES (?, ?, ?)
                """,
                (user_id, current_username, current_name),
            )
            conn.commit()
            return None

        old_username = row["username"]
        old_name = row["full_name"]

        username_changed = False
        name_changed = False

        # Compare usernames (handle None vs string)
        if (old_username or "").lower() != (current_username or "").lower():
            username_changed = True

        # Compare display names
        if (old_name or "") != current_name:
            name_changed = True

        if username_changed or name_changed:
            cursor.execute(
                """
                UPDATE user_history 
                SET username = ?, full_name = ?, updated_at = CURRENT_TIMESTAMP
                WHERE user_id = ?
                """,
                (current_username, current_name, user_id),
            )
            conn.commit()
            return {
                "user_id": user_id,
                "username_changed": username_changed,
                "old_username": old_username,
                "new_username": current_username,
                "name_changed": name_changed,
                "old_name": old_name,
                "new_name": current_name,
            }

        return None


# Auto-initialize database tables
init_db()
