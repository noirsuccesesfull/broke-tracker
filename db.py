import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any
import json

DB_PATH = Path(__file__).parent / "fonbet_tracker.db"

def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            bet_date TEXT NOT NULL,
            sport TEXT,
            league TEXT,
            event_name TEXT NOT NULL,
            market TEXT,
            selection TEXT,
            odds REAL NOT NULL,
            stake REAL NOT NULL,
            currency TEXT DEFAULT 'RUB',
            bet_type TEXT DEFAULT 'single',  -- single, express, system
            result TEXT DEFAULT 'pending',   -- pending, win, lose, void, cashout, half_win, half_lose
            profit REAL DEFAULT 0.0,
            cashout_amount REAL,
            tags TEXT,                      -- JSON list
            comment TEXT,
            bookmaker TEXT DEFAULT 'Fonbet',
            is_live INTEGER DEFAULT 0,
            source TEXT DEFAULT 'manual',
            external_id TEXT,
            notes TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS line_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_at TEXT NOT NULL,
            event_id TEXT,
            sport TEXT,
            league TEXT,
            event_name TEXT,
            market TEXT,
            selection TEXT,
            odds REAL,
            raw_json TEXT
        )
    """)

    # Default settings
    defaults = {
        "default_currency": "RUB",
        "default_bookmaker": "Fonbet",
        "boss_name": "Босс",
        "report_title": "Отчёт по ставкам Fonbet",
        "company_name": ""
    }
    for k, v in defaults.items():
        cursor.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            (k, v)
        )

    conn.commit()
    conn.close()


def add_bet(data: Dict[str, Any]) -> int:
    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()

    tags = data.get("tags")
    if isinstance(tags, list):
        tags = json.dumps(tags, ensure_ascii=False)

    cursor.execute("""
        INSERT INTO bets (
            created_at, updated_at, bet_date, sport, league, event_name,
            market, selection, odds, stake, currency, bet_type, result,
            profit, cashout_amount, tags, comment, bookmaker, is_live,
            source, external_id, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        now, now,
        data.get("bet_date"),
        data.get("sport"),
        data.get("league"),
        data.get("event_name"),
        data.get("market"),
        data.get("selection"),
        data.get("odds"),
        data.get("stake"),
        data.get("currency", "RUB"),
        data.get("bet_type", "single"),
        data.get("result", "pending"),
        data.get("profit", 0.0),
        data.get("cashout_amount"),
        tags,
        data.get("comment"),
        data.get("bookmaker", "Fonbet"),
        1 if data.get("is_live") else 0,
        data.get("source", "manual"),
        data.get("external_id"),
        data.get("notes")
    ))
    bet_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return bet_id


def update_bet(bet_id: int, data: Dict[str, Any]):
    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()

    tags = data.get("tags")
    if isinstance(tags, list):
        tags = json.dumps(tags, ensure_ascii=False)

    fields = []
    values = []
    for key in [
        "bet_date", "sport", "league", "event_name", "market", "selection",
        "odds", "stake", "currency", "bet_type", "result", "profit",
        "cashout_amount", "tags", "comment", "bookmaker", "is_live",
        "source", "external_id", "notes"
    ]:
        if key in data:
            fields.append(f"{key} = ?")
            val = data[key]
            if key == "tags" and isinstance(val, list):
                val = json.dumps(val, ensure_ascii=False)
            if key == "is_live":
                val = 1 if val else 0
            values.append(val)

    fields.append("updated_at = ?")
    values.append(now)
    values.append(bet_id)

    sql = f"UPDATE bets SET {', '.join(fields)} WHERE id = ?"
    cursor.execute(sql, values)
    conn.commit()
    conn.close()


def delete_bet(bet_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM bets WHERE id = ?", (bet_id,))
    conn.commit()
    conn.close()


def get_bets(
    limit: int = 1000,
    offset: int = 0,
    filters: Optional[Dict] = None
) -> List[Dict]:
    conn = get_connection()
    cursor = conn.cursor()

    sql = "SELECT * FROM bets WHERE 1=1"
    params = []

    if filters:
        if filters.get("result"):
            sql += " AND result = ?"
            params.append(filters["result"])
        if filters.get("sport"):
            sql += " AND sport = ?"
            params.append(filters["sport"])
        if filters.get("bet_type"):
            sql += " AND bet_type = ?"
            params.append(filters["bet_type"])
        if filters.get("date_from"):
            sql += " AND bet_date >= ?"
            params.append(filters["date_from"])
        if filters.get("date_to"):
            sql += " AND bet_date <= ?"
            params.append(filters["date_to"])
        if filters.get("search"):
            sql += " AND (event_name LIKE ? OR selection LIKE ? OR comment LIKE ? OR tags LIKE ?)"
            q = f"%{filters['search']}%"
            params.extend([q, q, q, q])

    sql += " ORDER BY bet_date DESC, id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    cursor.execute(sql, params)
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()

    for r in rows:
        if r.get("tags"):
            try:
                r["tags"] = json.loads(r["tags"])
            except Exception:
                r["tags"] = []
        else:
            r["tags"] = []
    return rows


def get_bet(bet_id: int) -> Optional[Dict]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM bets WHERE id = ?", (bet_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    d = dict(row)
    if d.get("tags"):
        try:
            d["tags"] = json.loads(d["tags"])
        except Exception:
            d["tags"] = []
    else:
        d["tags"] = []
    return d


def get_stats(filters: Optional[Dict] = None) -> Dict[str, Any]:
    bets = get_bets(limit=100000, filters=filters)
    if not bets:
        return {
            "total_bets": 0,
            "total_stake": 0.0,
            "total_profit": 0.0,
            "roi": 0.0,
            "winrate": 0.0,
            "avg_odds": 0.0,
            "pending": 0,
            "wins": 0,
            "losses": 0,
            "by_sport": {},
            "by_result": {},
            "by_month": {}
        }

    total_stake = sum(b["stake"] or 0 for b in bets)
    total_profit = sum(b["profit"] or 0 for b in bets)
    settled = [b for b in bets if b["result"] not in ("pending", None)]
    wins = [b for b in settled if b["result"] in ("win", "half_win")]
    losses = [b for b in settled if b["result"] in ("lose", "half_lose")]

    by_sport = {}
    by_result = {}
    by_month = {}

    for b in bets:
        sport = b.get("sport") or "Не указан"
        by_sport.setdefault(sport, {"count": 0, "stake": 0.0, "profit": 0.0})
        by_sport[sport]["count"] += 1
        by_sport[sport]["stake"] += b["stake"] or 0
        by_sport[sport]["profit"] += b["profit"] or 0

        res = b.get("result") or "pending"
        by_result[res] = by_result.get(res, 0) + 1

        month = (b.get("bet_date") or "")[:7]
        if month:
            by_month.setdefault(month, {"count": 0, "stake": 0.0, "profit": 0.0})
            by_month[month]["count"] += 1
            by_month[month]["stake"] += b["stake"] or 0
            by_month[month]["profit"] += b["profit"] or 0

    avg_odds = sum(b["odds"] or 0 for b in bets) / len(bets) if bets else 0
    winrate = (len(wins) / len(settled) * 100) if settled else 0
    roi = (total_profit / total_stake * 100) if total_stake else 0

    return {
        "total_bets": len(bets),
        "total_stake": total_stake,
        "total_profit": total_profit,
        "roi": roi,
        "winrate": winrate,
        "avg_odds": avg_odds,
        "pending": by_result.get("pending", 0),
        "wins": len(wins),
        "losses": len(losses),
        "by_sport": by_sport,
        "by_result": by_result,
        "by_month": by_month,
        "settled_count": len(settled)
    }


def get_setting(key: str, default: str = "") -> str:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.close()
    return row["value"] if row else default


def set_setting(key: str, value: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        (key, value)
    )
    conn.commit()
    conn.close()


# Initialize on import
init_db()
