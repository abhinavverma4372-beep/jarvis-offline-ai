"""100% Offline Cognitive Brain with SQLite Vector Memory, Safe Math/Tool Engine & Local Ollama Discovery."""

from __future__ import annotations

import ast
import datetime
import json
import math
import operator
import os
import random
import re
import secrets
import string
import time
import urllib.request
from typing import Any, Optional

from .memory_store import MemoryStore

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

_SAFE_FUNCS = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log10,
    "ln": math.log,
    "abs": abs,
    "round": round,
    "pi": math.pi,
    "e": math.e,
}


def safe_eval_math(expr: str) -> Optional[float]:
    """Safely evaluate arithmetic expressions offline using AST without eval()."""
    cleaned = expr.lower().strip()
    cleaned = re.sub(r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)", r"(\1 / 100.0) * \2", cleaned)
    cleaned = cleaned.replace("^", "**").replace("×", "*").replace("÷", "/")
    cleaned = re.sub(r"\b(?:what is|calculate|compute|solve|evaluate|equals|=|\?)\b", "", cleaned).strip()
    if not cleaned or not re.search(r"\d", cleaned):
        return None
    if not re.fullmatch(r"[0-9a-z\s+\-*/%().,]+", cleaned):
        return None

    def _eval_node(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval_node(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in _SAFE_FUNCS and isinstance(_SAFE_FUNCS[node.id], float):
            return float(_SAFE_FUNCS[node.id])
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
            left = _eval_node(node.left)
            right = _eval_node(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise ValueError("Exponent too large")
            return float(_SAFE_OPS[type(node.op)](left, right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
            return float(_SAFE_OPS[type(node.op)](_eval_node(node.operand)))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
            fn = _SAFE_FUNCS[node.func.id]
            if callable(fn):
                args = [_eval_node(a) for a in node.args]
                return float(fn(*args))
        raise ValueError("Unsupported expression")

    try:
        tree = ast.parse(cleaned, mode="eval")
        val = _eval_node(tree)
        if math.isfinite(val):
            return val
    except Exception:
        return None
    return None


def convert_units(text: str) -> Optional[str]:
    """Offline unit converter for common distance, mass, temperature, storage & time units."""
    m = re.search(
        r"(?:convert\s+)?(-?\d+(?:\.\d+)?)\s*(km|kilometers?|mi|miles?|m|meters?|cm|inch(?:es)?|ft|feet|kg|kilograms?|lbs?|pounds?|c|celsius|f|fahrenheit|gb|mb|tb|hours?|hrs?|minutes?|mins?)\s+(?:to|in|into)\s+(km|kilometers?|mi|miles?|m|meters?|cm|inch(?:es)?|ft|feet|kg|kilograms?|lbs?|pounds?|c|celsius|f|fahrenheit|gb|mb|tb|hours?|hrs?|minutes?|mins?)\b",
        text.lower(),
    )
    if not m:
        return None
    val = float(m.group(1))
    src = m.group(2)
    dst = m.group(3)

    def norm(u: str) -> str:
        if u.startswith("km") or u.startswith("kilometer"): return "km"
        if u in ("mi", "mile", "miles"): return "mi"
        if u in ("m", "meter", "meters"): return "m"
        if u == "cm": return "cm"
        if u.startswith("inch"): return "in"
        if u in ("ft", "feet"): return "ft"
        if u.startswith("kg") or u.startswith("kilogram"): return "kg"
        if u.startswith("lb") or u.startswith("pound"): return "lb"
        if u in ("c", "celsius"): return "c"
        if u in ("f", "fahrenheit"): return "f"
        if u == "tb": return "tb"
        if u == "gb": return "gb"
        if u == "mb": return "mb"
        if u.startswith("hour") or u.startswith("hr"): return "hr"
        if u.startswith("min"): return "min"
        return u

    s, d = norm(src), norm(dst)
    if s == "c" and d == "f":
        return f"{val:g}°C equals {val * 9 / 5 + 32:.2f}°F."
    if s == "f" and d == "c":
        return f"{val:g}°F equals {(val - 32) * 5 / 9:.2f}°C."

    length_m = {"km": 1000.0, "mi": 1609.344, "m": 1.0, "cm": 0.01, "in": 0.0254, "ft": 0.3048}
    mass_kg = {"kg": 1.0, "lb": 0.45359237}
    data_mb = {"mb": 1.0, "gb": 1024.0, "tb": 1024.0 * 1024.0}
    time_min = {"min": 1.0, "hr": 60.0}

    for table in (length_m, mass_kg, data_mb, time_min):
        if s in table and d in table:
            res = val * table[s] / table[d]
            return f"{val:g} {s} equals {res:,.4g} {d}."
    return None


class OfflineBrain:
    """Offline reasoning brain combining SQLite Vector Memory, deterministic tools & local Ollama."""

    def __init__(self, memory: MemoryStore) -> None:
        self.memory = memory
        self._ollama_models: list[str] = []
        self._last_ollama_probe = 0.0

    def discover_ollama(self, force: bool = False) -> list[str]:
        now = time.monotonic()
        if not force and (now - self._last_ollama_probe) < 15.0:
            return self._ollama_models
        self._last_ollama_probe = now
        try:
            req = urllib.request.Request("http://127.0.0.1:11434/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=0.6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                models = [str(m.get("name", "")) for m in data.get("models", []) if m.get("name")]
                self._ollama_models = models
                return models
        except Exception:
            self._ollama_models = []
            return []

    def _pick_ollama_model(self) -> Optional[str]:
        models = self.discover_ollama()
        if not models:
            return None
        preferred = str(self.memory.personalization.get("ollama_model", "")).strip()
        if preferred and preferred in models:
            return preferred
        for hint in ("llama3.2", "qwen2.5", "phi3", "mistral", "gemma", "llama3"):
            for m in models:
                if hint in m.lower():
                    return m
        return models[0]

    def _query_ollama(self, prompt: str, recalled: list[dict[str, Any]], model: str) -> Optional[str]:
        user_name = self.memory.personalization.get("user_name", "Sir")
        mem_block = "\n".join(f"- {m['content']}" for m in recalled) if recalled else "None yet."
        recent = self.memory.recent_turns(limit=4)
        hist_block = "\n".join(f"User: {t['user_text']}\nJARVIS: {t['assistant_text']}" for t in recent)

        system_prompt = (
            f"You are J.A.R.V.I.S. V6.5, an intelligent 100% offline AI desktop and Android phone assistant. "
            f"Address the user respectfully (e.g. {user_name}) in 1-3 crisp, natural sentences.\n"
            f"Relevant Long-Term Memories:\n{mem_block}\n"
        )
        if hist_block:
            system_prompt += f"Recent Conversation:\n{hist_block}\n"

        try:
            payload = json.dumps(
                {
                    "model": model,
                    "prompt": f"{system_prompt}\nUser: {prompt}\nJARVIS:",
                    "stream": False,
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                "http://127.0.0.1:11434/api/generate",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                txt = str(data.get("response", "")).strip()
                return txt or None
        except Exception:
            return None

    def status(self) -> dict[str, Any]:
        mode = str(self.memory.personalization.get("brain_mode", "auto"))
        models = self.discover_ollama()
        active_model = self._pick_ollama_model() if mode != "offline_only" else None
        return {
            "brain_mode": mode,
            "engine": f"local_ollama:{active_model}" if active_model else "offline_neural_core",
            "ollama_available": bool(models),
            "ollama_models": models,
            "active_model": active_model,
            "memory_count": len(self.memory.list_memories(limit=500)),
            "user_name": self.memory.personalization.get("user_name", "Sir"),
        }

    def think(self, text: str) -> dict[str, str]:
        """Process general reasoning, memory, math, tools, or local Ollama queries 100% offline."""
        low = text.lower().strip()
        user_name = str(self.memory.personalization.get("user_name", "Sir"))

        # 1. Personalized greetings & identity
        if re.fullmatch(r"(?:hi|hello|hey|yo|good morning|good afternoon|good evening|namaste)(?:\s+jarvis)?[.!]*", low):
            hr = datetime.datetime.now().hour
            tod = "Good morning" if hr < 12 else ("Good afternoon" if hr < 17 else "Good evening")
            return {
                "intent": "greeting",
                "reply": f"{tod}, {user_name}. All offline neural, phone, and desktop systems are online.",
                "action": "brain:greeting",
            }

        if any(p in low for p in ("how are you", "are you online", "are you ready")):
            st = self.status()
            return {
                "intent": "status_chat",
                "reply": f"Operating at peak efficiency offline, {user_name}. Local memory holds {st['memory_count']} entries.",
                "action": "brain:online",
            }

        if any(p in low for p in ("who are you", "what are you", "what is your name")):
            return {
                "intent": "identity",
                "reply": "I am J.A.R.V.I.S. V6.5, your 100% offline cognitive OS for desktop automation, phone control, and hands-free workflows.",
                "action": "brain:identity",
            }

        if "what is my name" in low or "who am i" in low:
            return {
                "intent": "recall_name",
                "reply": f"You are {user_name}, and I have your profile stored locally.",
                "action": "memory:profile",
            }

        # 2. Offline Unit Conversion & Safe Math
        unit_ans = convert_units(text)
        if unit_ans:
            return {"intent": "unit_convert", "reply": unit_ans, "action": "brain:units"}

        math_ans = safe_eval_math(text)
        if math_ans is not None:
            fmt = f"{int(math_ans)}" if math_ans.is_integer() else f"{math_ans:,.4f}".rstrip("0").rstrip(".")
            return {"intent": "math_eval", "reply": f"The result is {fmt}.", "action": "brain:math"}

        # 3. Offline Utilities (Password, Coin, Dice)
        if "password" in low and any(w in low for w in ("generate", "create", "make", "give")):
            alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
            pwd = "".join(secrets.choice(alphabet) for _ in range(14))
            return {
                "intent": "password_gen",
                "reply": f"Generated offline 14-character password: {pwd}",
                "action": "brain:password",
            }

        if "flip a coin" in low or "toss a coin" in low:
            return {"intent": "coin_flip", "reply": f"It landed on {random.choice(['Heads', 'Tails'])}.", "action": "brain:coin"}

        if "roll a dice" in low or "roll a die" in low:
            return {"intent": "dice_roll", "reply": f"You rolled a {random.randint(1, 6)}.", "action": "brain:dice"}

        # 4. Semantic TF-IDF Memory Recall (works completely offline)
        recalled = self.memory.search_memories(text, top_k=3)
        mode = str(self.memory.personalization.get("brain_mode", "auto"))

        if mode != "offline_only":
            model = self._pick_ollama_model()
            if model:
                llm_reply = self._query_ollama(text, recalled, model)
                if llm_reply:
                    return {"intent": "ollama_chat", "reply": llm_reply, "action": f"ollama:{model}"}

        # 5. Grounded offline response from Vector Memory or built-in offline reasoning
        if recalled and any(
            w in low for w in ("remember", "recall", "who is", "what is", "where is", "when is", "my ", "did i", "tell me")
        ):
            top = recalled[0]
            return {
                "intent": "memory_recall",
                "reply": f"From local memory: {top['content']}",
                "action": f"memory:recall:{top['id']}",
            }

        if recalled:
            return {
                "intent": "offline_grounded",
                "reply": f"Recalling your note: '{recalled[0]['content']}'. Ask me to remember facts, set reminders, calculate, tile windows, or control your phone.",
                "action": "brain:memory_grounded",
            }

        return {
            "intent": "offline_fallback",
            "reply": (
                f"Noted offline, {user_name}. I can unlock or call on your phone, toggle the ring light, tile windows, "
                f"remember facts, set reminders, solve math, or connect to a local Ollama model whenever running."
            ),
            "action": "brain:offline_core",
        }
