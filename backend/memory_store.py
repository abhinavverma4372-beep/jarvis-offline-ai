"""100% Offline SQLite Vector-Style Memory, Personalization, Workspaces & Reminders."""

from __future__ import annotations

import contextlib
import datetime
import json
import math
import os
import re
import sqlite3
import threading
import time
from collections import Counter
from typing import Any, Callable, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEMORY_DB_PATH = os.path.join(BASE_DIR, "jarvis_memory.db")
REMINDERS_DB_PATH = os.path.join(BASE_DIR, "reminders.db")
PERSONALIZATION_PATH = os.path.join(BASE_DIR, "personalization.json")
WORKSPACES_PATH = os.path.join(BASE_DIR, "my_workspaces.json")

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "to", "of", "and", "or",
    "in", "on", "at", "for", "with", "my", "me", "i", "you", "your", "it", "this",
    "that", "what", "who", "where", "when", "why", "how", "about", "remember",
    "do", "did", "does", "please", "jarvis", "tell", "know",
}


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [t for t in tokens if t not in _STOPWORDS and len(t) >= 2]


class MemoryStore:
    """Persistent local SQLite memory + TF-IDF semantic retrieval + conversation ledger."""

    def __init__(
        self,
        db_path: str = MEMORY_DB_PATH,
        personalization_path: str = PERSONALIZATION_PATH,
        workspaces_path: str = WORKSPACES_PATH,
    ) -> None:
        self.db_path = db_path
        self.personalization_path = personalization_path
        self.workspaces_path = workspaces_path
        self._lock = threading.RLock()
        self._init_db()
        self.personalization = self._load_json(
            self.personalization_path,
            {
                "user_name": "Sir",
                "assistant_name": "J.A.R.V.I.S.",
                "wake_word_only": False,
                "auto_listen_on_start": True,
                "brain_mode": "auto",  # "auto" | "offline_only" | "ollama"
                "ollama_model": "",
                "everyday_model": "",
                "heavy_model": "",
                "ollama_url": "http://127.0.0.1:11434",
                "tts_voice": "",
                "tts_rate": 178,
                "youtube_handle": "@jarvis_ai_spark",
                "clap_wake": False,
                "stt_model": "auto",
                "stt_language": "auto",
                "stt_sensitivity": "balanced",
                "stt_device": "",
                "stt_barge_in": False,
            },
        )
        self.workspaces: dict[str, dict[str, Any]] = self._load_json(
            self.workspaces_path,
            {
                "jarvis": {"path": BASE_DIR, "app": "code"},
                "test": {
                    "apps": ["notepad.exe", "calc.exe"],
                    "urls": ["https://github.com/abhinavverma4372-beep/jarvis-offline-ai"],
                    "paths": [BASE_DIR],
                },
            },
        )

    @contextlib.contextmanager
    def _db(self):
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._lock, self._db() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'fact',
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_text TEXT NOT NULL,
                    assistant_text TEXT NOT NULL,
                    intent TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    action TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'hud'
                )
                """
            )
            cols = {r[1] for r in conn.execute("PRAGMA table_info(chat_turns)").fetchall()}
            if "action" not in cols:
                conn.execute("ALTER TABLE chat_turns ADD COLUMN action TEXT NOT NULL DEFAULT ''")
            if "source" not in cols:
                conn.execute("ALTER TABLE chat_turns ADD COLUMN source TEXT NOT NULL DEFAULT 'hud'")
            conn.commit()

    def _load_json(self, path: str, default: dict[str, Any]) -> dict[str, Any]:
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    merged = dict(default)
                    merged.update(data)
                    return merged
            except Exception:
                pass
        return dict(default)

    def _save_json(self, path: str, data: dict[str, Any]) -> None:
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def update_personalization(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            for k, v in patch.items():
                if v is not None:
                    self.personalization[k] = v
            self._save_json(self.personalization_path, self.personalization)
            return dict(self.personalization)

    def add_memory(self, content: str, category: str = "fact") -> dict[str, Any]:
        clean = content.strip()
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock, self._db() as conn:
            # Avoid exact duplicate lines
            existing = conn.execute(
                "SELECT id, content, category, created_at FROM memories WHERE lower(content) = lower(?)",
                (clean,),
            ).fetchone()
            if existing:
                return dict(existing)
            cur = conn.execute(
                "INSERT INTO memories (content, category, created_at) VALUES (?, ?, ?)",
                (clean, category, now_str),
            )
            conn.commit()
            return {
                "id": cur.lastrowid,
                "content": clean,
                "category": category,
                "created_at": now_str,
            }

    def list_memories(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock, self._db() as conn:
            rows = conn.execute(
                "SELECT id, content, category, created_at FROM memories ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_memory(self, memory_id: int) -> bool:
        with self._lock, self._db() as conn:
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            conn.commit()
            return cur.rowcount > 0

    def forget_matching(self, query: str) -> int:
        q = query.strip().lower()
        if not q:
            return 0
        with self._lock, self._db() as conn:
            cur = conn.execute("DELETE FROM memories WHERE lower(content) LIKE ?", (f"%{q}%",))
            conn.commit()
            return cur.rowcount

    def search_memories(self, query: str, top_k: int = 4) -> list[dict[str, Any]]:
        """Offline TF-IDF cosine + substring relevance ranking over local SQLite memories."""
        rows = self.list_memories(limit=300)
        if not rows:
            return []

        q_tokens = _tokenize(query)
        q_low = query.lower().strip()
        if not q_tokens:
            return rows[:top_k]

        doc_tokens = [_tokenize(r["content"]) for r in rows]
        n_docs = len(rows)
        df: Counter[str] = Counter()
        for toks in doc_tokens:
            for t in set(toks):
                df[t] += 1

        q_tf = Counter(q_tokens)
        q_vec = {t: (1 + math.log(c)) * math.log((n_docs + 1) / (df[t] + 1) + 1) for t, c in q_tf.items()}
        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0

        scored: list[tuple[float, dict[str, Any]]] = []
        for row, toks in zip(rows, doc_tokens):
            d_tf = Counter(toks)
            d_vec = {t: (1 + math.log(c)) * math.log((n_docs + 1) / (df[t] + 1) + 1) for t, c in d_tf.items()}
            d_norm = math.sqrt(sum(v * v for v in d_vec.values())) or 1.0
            dot = sum(q_vec[t] * d_vec[t] for t in q_vec if t in d_vec)
            score = dot / (q_norm * d_norm)
            if q_low and any(tok in row["content"].lower() for tok in q_tokens):
                score += 0.15
            if score > 0.12:
                item = dict(row)
                item["score"] = round(score, 3)
                scored.append((score, item))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:top_k]]

    def log_turn(
        self,
        user_text: str,
        assistant_text: str,
        intent: str,
        action: str = "",
        source: str = "hud",
    ) -> None:
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock, self._db() as conn:
            conn.execute(
                "INSERT INTO chat_turns (user_text, assistant_text, intent, created_at, action, source) VALUES (?, ?, ?, ?, ?, ?)",
                (user_text, assistant_text, intent, now_str, action, source),
            )
            conn.commit()

    def recent_turns(self, limit: int = 6) -> list[dict[str, Any]]:
        with self._lock, self._db() as conn:
            rows = conn.execute(
                "SELECT id, user_text, assistant_text, intent, created_at, action, source FROM chat_turns ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]

    def maybe_capture_personal_fact(self, text: str) -> Optional[dict[str, Any]]:
        """Passively remember clear personal facts the user shares in conversation."""
        clean = text.strip()
        if len(clean) < 10 or len(clean) > 220 or clean.endswith("?"):
            return None
        patterns = (
            r"^(?:i live in|i am from|i work (?:as|at)|i study|i prefer|my birthday is)\s+.+$",
            r"^my\s+(?:favorite|sister|brother|friend|mom|dad|project|goal|email|college)\s+(?:name\s+)?(?:is|are)\s+.+$",
        )
        low = clean.lower()
        if any(re.match(pat, low) for pat in patterns):
            return self.add_memory(clean, category="personal")
        return None

    def save_workspace(self, name: str, path: str, app: str = "code") -> dict[str, str]:
        key = name.strip().lower()
        entry = {"path": path.strip(), "app": app.strip() or "code"}
        with self._lock:
            self.workspaces[key] = entry
            self._save_json(self.workspaces_path, self.workspaces)
        return entry

    def get_workspace(self, name: str) -> Optional[dict[str, Any]]:
        key = name.strip().lower()
        with self._lock:
            if key in self.workspaces:
                return dict(self.workspaces[key])
            for k, v in self.workspaces.items():
                if key in k or k in key:
                    return dict(v)
        return None


def parse_reminder_phrase(raw_text: str, now_ts: Optional[float] = None) -> Optional[tuple[str, float]]:
    """Parse English & Hinglish reminder/alarm commands into (task_text, due_timestamp)."""
    now = now_ts if now_ts is not None else time.time()
    text = raw_text.strip()
    low = text.lower()

    # Pattern 0: Hinglish "X second/minute ke baad alarm lagao"
    m_hi = re.search(
        r"\b(\d+(?:\.\d+)?)\s*(sec|secs|second|seconds|min|mins|minute|minutes|hr|hrs|hour|hours)\s*(?:ke\s*)?(?:baad|bad|after)\b",
        low,
    )
    if m_hi:
        val = float(m_hi.group(1))
        unit = m_hi.group(2)
        mult = 1.0 if unit.startswith("sec") else (60.0 if unit.startswith("min") else 3600.0)
        due_ts = now + val * mult
        task = re.sub(r"\b\d+(?:\.\d+)?\s*(?:sec|secs|second|seconds|min|mins|minute|minutes|hr|hrs|hour|hours)\s*(?:ke\s*)?(?:baad|bad|after)\b", "", text, flags=re.IGNORECASE)
        task = re.sub(r"\b(?:ka|ki|ke|alarm|reminder|lagao|laga\s+do|set\s+karo)\b", "", task, flags=re.IGNORECASE).strip(" .,-")
        return (task or "Scheduled alarm"), due_ts

    # Pattern 1: "in X seconds/minutes/hours"
    m_rel = re.search(
        r"\bin\s+(\d+(?:\.\d+)?)\s*(sec|secs|second|seconds|min|mins|minute|minutes|hr|hrs|hour|hours)\b",
        low,
    )
    if m_rel:
        val = float(m_rel.group(1))
        unit = m_rel.group(2)
        mult = 1.0 if unit.startswith("sec") else (60.0 if unit.startswith("min") else 3600.0)
        due_ts = now + val * mult
        task = re.sub(
            r"^(?:remind\s+me|set\s+(?:a\s+)?reminder|set\s+(?:an\s+)?alarm)\s*",
            "",
            text,
            flags=re.IGNORECASE,
        )
        task = re.sub(
            r"\bin\s+\d+(?:\.\d+)?\s*(?:sec|secs|second|seconds|min|mins|minute|minutes|hr|hrs|hour|hours)\b",
            "",
            task,
            flags=re.IGNORECASE,
        )
        task = re.sub(r"^(?:to|for|about)\s+", "", task.strip(), flags=re.IGNORECASE).strip(" .,-")
        return (task or "Reminder alert"), due_ts

    # Pattern 2: "at HH[:MM] [am/pm]" or "for HH[:MM] [am/pm]"
    m_clk = re.search(r"\b(?:at|for)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", low)
    if m_clk:
        hr = int(m_clk.group(1))
        mn = int(m_clk.group(2) or 0)
        ampm = m_clk.group(3)
        if ampm == "pm" and hr < 12:
            hr += 12
        elif ampm == "am" and hr == 12:
            hr = 0
        if 0 <= hr <= 23 and 0 <= mn <= 59:
            dt_now = datetime.datetime.fromtimestamp(now)
            dt_due = dt_now.replace(hour=hr, minute=mn, second=0, microsecond=0)
            if dt_due.timestamp() <= now:
                dt_due += datetime.timedelta(days=1)
            task = re.sub(
                r"^(?:remind\s+me|set\s+(?:a\s+)?reminder|set\s+(?:an\s+)?alarm)\s*",
                "",
                text,
                flags=re.IGNORECASE,
            )
            task = re.sub(r"\b(?:at|for)\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b", "", task, flags=re.IGNORECASE)
            task = re.sub(r"^(?:to|for|about)\s+", "", task.strip(), flags=re.IGNORECASE).strip(" .,-")
            return (task or "Scheduled alarm"), dt_due.timestamp()

    return None


class ReminderStore:
    """SQLite-backed offline reminders & background alarm scheduler (reminders.db)."""

    def __init__(
        self,
        db_path: str = REMINDERS_DB_PATH,
        on_due: Optional[Callable[[dict[str, Any]], None]] = None,
    ) -> None:
        self.db_path = db_path
        self._on_due = on_due
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._init_db()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    @contextlib.contextmanager
    def _db(self):
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def _init_db(self) -> None:
        with self._lock, self._db() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    due_ts REAL NOT NULL,
                    due_display TEXT NOT NULL,
                    triggered INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.commit()

    def add_reminder(self, text: str, due_ts: float) -> dict[str, Any]:
        due_disp = datetime.datetime.fromtimestamp(due_ts).strftime("%I:%M:%S %p · %b %d")
        with self._lock, self._db() as conn:
            cur = conn.execute(
                "INSERT INTO reminders (text, due_ts, due_display, triggered) VALUES (?, ?, ?, 0)",
                (text.strip(), float(due_ts), due_disp),
            )
            conn.commit()
            return {
                "id": cur.lastrowid,
                "text": text.strip(),
                "due_ts": float(due_ts),
                "due_display": due_disp,
                "triggered": 0,
            }

    def list_reminders(self, include_triggered: bool = False) -> list[dict[str, Any]]:
        with self._lock, self._db() as conn:
            if include_triggered:
                rows = conn.execute("SELECT * FROM reminders ORDER BY due_ts ASC").fetchall()
            else:
                rows = conn.execute("SELECT * FROM reminders WHERE triggered = 0 ORDER BY due_ts ASC").fetchall()
            return [dict(r) for r in rows]

    def delete_reminder(self, reminder_id: int) -> bool:
        with self._lock, self._db() as conn:
            cur = conn.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
            conn.commit()
            return cur.rowcount > 0

    def check_due(self, now_ts: Optional[float] = None) -> list[dict[str, Any]]:
        now = now_ts if now_ts is not None else time.time()
        fired: list[dict[str, Any]] = []
        with self._lock, self._db() as conn:
            rows = conn.execute(
                "SELECT * FROM reminders WHERE triggered = 0 AND due_ts <= ? ORDER BY due_ts ASC",
                (now,),
            ).fetchall()
            for r in rows:
                conn.execute("UPDATE reminders SET triggered = 1 WHERE id = ?", (r["id"],))
                fired.append(dict(r))
            if fired:
                conn.commit()
        for item in fired:
            if self._on_due:
                try:
                    self._on_due(item)
                except Exception:
                    pass
        return fired

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.check_due()
            except Exception:
                pass
            time.sleep(0.25)
