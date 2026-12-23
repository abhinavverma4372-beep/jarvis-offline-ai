"""100% Offline Cognitive Brain with Dual-Model Ollama Routing, SQLite Vector Memory & Hardware Advisor."""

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
import shutil
import string
import subprocess
import time
import urllib.request
from typing import Any, Optional

import psutil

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

_HEAVY_KEYWORDS = (
    "explain in detail",
    "deep",
    "analyze",
    "architecture",
    "algorithm",
    "debug",
    "refactor",
    "write code",
    "write a program",
    "compare",
    "step by step",
    "why does",
    "how does",
    "solve",
    "prove",
    "design",
    "high model",
    "think deep",
)


def find_ollama_bin() -> Optional[str]:
    found = shutil.which("ollama")
    if found:
        return found
    local_app = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        os.path.join(local_app, "Programs", "Ollama", "ollama.exe"),
        r"C:\Program Files\Ollama\ollama.exe",
    ]
    for p in candidates:
        if p and os.path.isfile(p):
            return p
    return None


def get_hardware_advisor() -> dict[str, Any]:
    """Recommend exact Everyday & High-Compute local Llama/Qwen models for this laptop's RAM & GPU."""
    vm = psutil.virtual_memory()
    ram_gb = round(vm.total / (1024**3), 1)
    gpu_name = "Integrated / CPU"
    vram_gb = 0.0
    try:
        ps = "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM | ConvertTo-Json -Compress"
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=3.0,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0 and proc.stdout.strip():
            raw = json.loads(proc.stdout.strip())
            gpus = raw if isinstance(raw, list) else [raw]
            for g in gpus:
                name = str(g.get("Name", ""))
                ram_val = float(g.get("AdapterRAM") or 0) / (1024**3)
                if "nvidia" in name.lower() or "amd" in name.lower() or ram_val > vram_gb:
                    gpu_name = name
                    vram_gb = round(ram_val, 1)
    except Exception:
        pass

    c_free = round(psutil.disk_usage("C:\\").free / (1024**3), 1)
    d_free = round(psutil.disk_usage("D:\\").free / (1024**3), 1) if os.path.exists("D:\\") else 0.0

    # Tailored to user's actual 16 GB RAM + 4 GB VRAM GPU (or general PC)
    if ram_gb >= 30 and vram_gb >= 8:
        everyday = "llama3.2:3b"
        heavy = "qwen2.5:14b"
    elif ram_gb >= 14:
        everyday = "qwen2.5:3b"
        heavy = "qwen2.5-coder:7b"
    else:
        everyday = "qwen2.5:1.5b"
        heavy = "llama3.2:3b"

    return {
        "ram_gb": ram_gb,
        "gpu_name": gpu_name,
        "vram_gb": vram_gb,
        "c_free_gb": c_free,
        "d_free_gb": d_free,
        "recommended_everyday": [everyday, "llama3.2:3b", "gemma2:2b"],
        "recommended_heavy": [heavy, "deepseek-r1:8b", "llama3.1:8b"],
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
    """Offline reasoning brain with Dual-Model Ollama Routing (Everyday + High-Compute) & SQLite Vector Memory."""

    def __init__(self, memory: MemoryStore) -> None:
        self.memory = memory
        self._ollama_models: list[str] = []
        self._last_ollama_probe = 0.0
        self._hw_cache: Optional[dict[str, Any]] = None

    def _base_url(self) -> str:
        url = str(self.memory.personalization.get("ollama_url", "http://127.0.0.1:11434")).strip().rstrip("/")
        return url or "http://127.0.0.1:11434"

    def discover_ollama(self, force: bool = False) -> list[str]:
        now = time.monotonic()
        if not force and (now - self._last_ollama_probe) < 10.0:
            return self._ollama_models
        self._last_ollama_probe = now
        try:
            req = urllib.request.Request(f"{self._base_url()}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=0.6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                models = [str(m.get("name", "")) for m in data.get("models", []) if m.get("name")]
                self._ollama_models = models
                return models
        except Exception:
            self._ollama_models = []
            return []

    def start_ollama_daemon(self) -> tuple[bool, str]:
        if self.discover_ollama(force=True):
            return True, f"Ollama is already running ({len(self._ollama_models)} model(s) ready)."
        bin_path = find_ollama_bin()
        if not bin_path:
            return False, "Ollama is not installed yet. Install Ollama or pull a model first."
        try:
            subprocess.Popen(
                [bin_path, "serve"],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            for _ in range(8):
                time.sleep(0.4)
                if self.discover_ollama(force=True):
                    return True, f"Started Ollama server ({len(self._ollama_models)} model(s) loaded)."
            return False, "Started Ollama process, still warming up. Retry in a few seconds."
        except Exception as exc:
            return False, f"Failed to start Ollama: {exc}"

    def _model_size_hint(self, model_name: str) -> float:
        m = re.search(r":(\d+(?:\.\d+)?)b", model_name.lower())
        return float(m.group(1)) if m else 3.0

    def _pick_models(self) -> tuple[Optional[str], Optional[str]]:
        """Return (everyday_model, heavy_model) from installed Ollama models."""
        models = self.discover_ollama()
        if not models:
            return None, None

        ev_pref = str(self.memory.personalization.get("everyday_model", "") or self.memory.personalization.get("ollama_model", "")).strip()
        hv_pref = str(self.memory.personalization.get("heavy_model", "")).strip()

        by_size = sorted(models, key=self._model_size_hint)
        everyday = ev_pref if ev_pref in models else by_size[0]
        heavy = hv_pref if hv_pref in models else by_size[-1]
        return everyday, heavy

    def select_model_for_prompt(self, prompt: str, force_heavy: bool = False) -> tuple[Optional[str], str]:
        everyday, heavy = self._pick_models()
        if not everyday:
            return None, "offline"
        low = prompt.lower()
        is_heavy = force_heavy or len(prompt) > 130 or any(k in low for k in _HEAVY_KEYWORDS)
        if is_heavy and heavy:
            return heavy, "heavy"
        return everyday, "everyday"

    def _query_ollama(self, prompt: str, recalled: list[dict[str, Any]], model: str) -> Optional[str]:
        user_name = self.memory.personalization.get("user_name", "Sir")
        assistant_name = self.memory.personalization.get("assistant_name", "J.A.R.V.I.S.")
        mem_block = "\n".join(f"- {m['content']}" for m in recalled) if recalled else "None yet."
        recent = self.memory.recent_turns(limit=5)
        hist_block = "\n".join(f"User: {t['user_text']}\n{assistant_name}: {t['assistant_text']}" for t in recent)

        system_prompt = (
            f"You are {assistant_name}, Tony Stark's iconic AI butler built by Stark Industries, running 100% offline "
            f"controlling this workstation, 3D holographic suit schematics, AR hand-tracking stage, and Android device. "
            f"Address the user respectfully as {user_name}. Respond with refined British wit, calm confidence, crisp technical precision, and concise clarity (2-4 sentences unless detail is requested).\n"
            f"Remembered User Facts:\n{mem_block}"
        )
        messages = [{"role": "system", "content": system_prompt}]
        for t in recent:
            messages.append({"role": "user", "content": t["user_text"]})
            messages.append({"role": "assistant", "content": t["assistant_text"]})
        messages.append({"role": "user", "content": prompt})

        try:
            payload = json.dumps(
                {
                    "model": model,
                    "messages": messages,
                    "stream": False,
                    "keep_alive": "15m",
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                f"{self._base_url()}/api/chat",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=90.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                msg = data.get("message", {}) if isinstance(data, dict) else {}
                txt = str(msg.get("content", "") or data.get("response", "")).strip()
                # Strip <think>...</think> reasoning tags if a reasoning model (DeepSeek-R1/Qwen3) outputs them
                txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
                return txt or None
        except Exception:
            return None

    def status(self) -> dict[str, Any]:
        mode = str(self.memory.personalization.get("brain_mode", "auto"))
        models = self.discover_ollama()
        everyday, heavy = self._pick_models() if mode != "offline_only" else (None, None)
        if self._hw_cache is None:
            self._hw_cache = get_hardware_advisor()
        return {
            "brain_mode": mode,
            "engine": f"local_ollama:{everyday}" if everyday else "offline_neural_core",
            "ollama_installed": bool(find_ollama_bin()),
            "ollama_available": bool(models),
            "ollama_models": models,
            "ollama_url": self._base_url(),
            "active_model": everyday,
            "everyday_model": everyday,
            "heavy_model": heavy,
            "memory_count": len(self.memory.list_memories(limit=500)),
            "user_name": self.memory.personalization.get("user_name", "Sir"),
            "assistant_name": self.memory.personalization.get("assistant_name", "J.A.R.V.I.S."),
            "hardware": self._hw_cache,
        }

    def think(self, text: str) -> dict[str, str]:
        """Process general reasoning, memory, math, tools, or dual-model local Ollama queries 100% offline."""
        low = text.lower().strip()
        user_name = str(self.memory.personalization.get("user_name", "Sir"))
        assistant_name = str(self.memory.personalization.get("assistant_name", "J.A.R.V.I.S."))

        # 1. Greetings & Identity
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
                "reply": f"Operating offline via {st['engine']}, {user_name}. Long-term memory holds {st['memory_count']} entries.",
                "action": "brain:online",
            }

        if any(p in low for p in ("who are you", "what are you", "what is your name")):
            return {
                "intent": "identity",
                "reply": f"I am {assistant_name}, your 100% offline AI operating system for voice desktop control, phone automation, and local reasoning.",
                "action": "brain:identity",
            }

        if "what is my name" in low or "who am i" in low:
            return {
                "intent": "recall_name",
                "reply": f"You are {user_name}, and your preferences are restored locally across every session.",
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

        # 3. Offline Utilities
        if "password" in low and any(w in low for w in ("generate", "create", "make", "give")):
            alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
            pwd = "".join(secrets.choice(alphabet) for _ in range(14))
            return {"intent": "password_gen", "reply": f"Generated 14-character password: {pwd}", "action": "brain:password"}

        if "flip a coin" in low or "toss a coin" in low:
            return {"intent": "coin_flip", "reply": f"It landed on {random.choice(['Heads', 'Tails'])}.", "action": "brain:coin"}

        if "roll a dice" in low or "roll a die" in low:
            return {"intent": "dice_roll", "reply": f"You rolled a {random.randint(1, 6)}.", "action": "brain:dice"}

        # 4. Semantic TF-IDF Memory Recall + Dual-Model Ollama Routing
        recalled = self.memory.search_memories(text, top_k=4)
        mode = str(self.memory.personalization.get("brain_mode", "auto"))

        if mode != "offline_only":
            model, tier = self.select_model_for_prompt(text)
            if model:
                llm_reply = self._query_ollama(text, recalled, model)
                if llm_reply:
                    return {"intent": "ollama_chat", "reply": llm_reply, "action": f"ollama:{tier}:{model}"}
                if recalled:
                    return {
                        "intent": "offline_grounded",
                        "reply": f"From local memory: {recalled[0]['content']}",
                        "action": f"memory:recall:{recalled[0]['id']}",
                    }
                return {
                    "intent": "ollama_busy",
                    "reply": f"Local model {model} took too long to respond on this turn. Please try again—it is now warmed up.",
                    "action": f"ollama:timeout:{model}",
                }

        # 5. Grounded offline response from SQLite Vector Memory
        if recalled and any(
            w in low for w in ("remember", "recall", "who is", "what is", "where is", "when is", "my ", "did i", "tell me", "live", "favorite")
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
                "reply": f"Recalling your stored context: '{recalled[0]['content']}'. Pull a local Ollama model (like qwen2.5:3b) in Settings to unlock full conversational LLM answers offline.",
                "action": "brain:memory_grounded",
            }

        return {
            "intent": "offline_fallback",
            "reply": (
                f"Standing by offline, {user_name}. Connect your local Ollama models (e.g. qwen2.5:3b for everyday & qwen2.5-coder:7b for heavy tasks) "
                f"in Settings -> Offline Brain for full local LLM answers."
            ),
            "action": "brain:offline_core",
        }
