"""
txid_burn.py — قائمة سوداء لأرقام العمليات (txid) يديرها الأدمن.
رقم محروق = يُرفض نهائياً عند أي محاولة شحن.

مسار قاعدة البيانات: يُؤخذ بالترتيب من
  1) متغير البيئة BURN_DB_PATH
  2) أول متغير نصي موجود في database.py من: DB_PATH, DB_NAME, DATABASE, DATABASE_PATH, DB_FILE, DB
  3) bot.db
"""
import logging
import os
import sqlite3
import time
from contextlib import closing

_log = logging.getLogger("txid_burn")
_PATH = None


def db_path():
    global _PATH
    if _PATH:
        return _PATH

    path = os.getenv("BURN_DB_PATH", "").strip()

    if not path:
        try:
            import database
            for name in ("DB_PATH", "DB_NAME", "DATABASE", "DATABASE_PATH", "DB_FILE", "DB"):
                value = getattr(database, name, None)
                if isinstance(value, str) and value.strip():
                    path = value.strip()
                    break
        except Exception:
            pass

    _PATH = path or "bot.db"
    return _PATH


def _conn():
    return closing(sqlite3.connect(db_path(), timeout=30))


def init_table():
    with _conn() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS burned_txids (
                   txid       TEXT PRIMARY KEY,
                   method     TEXT,
                   reason     TEXT,
                   burned_by  INTEGER,
                   created_at INTEGER
               )"""
        )
        c.commit()
    print(f"🔥 جدول burned_txids جاهز على القاعدة: {db_path()}")


def norm(txid):
    return str(txid or "").strip().lower()


def is_burned(txid):
    """True إذا الرقم محروق. عند خطأ بالقراءة يرجع False (ويسجّل الخطأ) حتى لا تتعطل عمليات الشحن."""
    try:
        with _conn() as c:
            row = c.execute("SELECT 1 FROM burned_txids WHERE txid=?", (norm(txid),)).fetchone()
        return row is not None
    except Exception:
        _log.exception("is_burned failed")
        return False


def get(txid):
    with _conn() as c:
        cur = c.execute(
            "SELECT txid, method, reason, burned_by, created_at FROM burned_txids WHERE txid=?",
            (norm(txid),),
        )
        row = cur.fetchone()
        return dict(zip([d[0] for d in cur.description], row)) if row else None


def burn(txid, method="", reason="", admin_id=0):
    """True إذا انحرق الآن، False إذا كان محروقاً مسبقاً."""
    with _conn() as c:
        cur = c.execute(
            "INSERT OR IGNORE INTO burned_txids VALUES (?,?,?,?,?)",
            (norm(txid), method or "", reason or "", int(admin_id or 0), int(time.time())),
        )
        c.commit()
        return cur.rowcount == 1


def unburn(txid):
    with _conn() as c:
        cur = c.execute("DELETE FROM burned_txids WHERE txid=?", (norm(txid),))
        c.commit()
        return cur.rowcount == 1


def recent(limit=10):
    with _conn() as c:
        cur = c.execute(
            "SELECT txid, method, reason, burned_by, created_at FROM burned_txids "
            "ORDER BY created_at DESC LIMIT ?",
            (int(limit),),
        )
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
