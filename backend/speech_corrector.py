"""Phonetic, Wake-Word, Contact & Domain Transcript Post-Processor for J.A.R.V.I.S. ASR."""

from __future__ import annotations

import difflib
import re
from typing import Iterable, Optional

# Common single/leading misrecognitions of "Jarvis" across Whisper and Windows SAPI5
_WAKE_MISHEARINGS = (
    "jar vis",
    "jar-vis",
    "jervis",
    "javis",
    "jarves",
    "jarvish",
    "jarvas",
    "garvis",
    "charvis",
    "tarvis",
    "jarviss",
    "jarvis.",
    "j.a.r.v.i.s.",
    "j.a.r.v.i.s",
    "j a r v i s",
)

# Mishearings that only mean "Jarvis" when paired with a wake greeting ("hey/hi/ok/yo ...")
_GREETING_WAKE_MISHEARINGS = ("service", "travis", "javiers", "jar office", "java", "drivers", "jar is")

# Whole-phrase/substring phonetic corrections (ordered longest/most specific first)
_PHRASE_CORRECTIONS: tuple[tuple[str, str], ...] = (
    ("jio hot star", "jiohotstar"),
    ("geo hot star", "jiohotstar"),
    ("geo word star", "jiohotstar"),
    ("geo hot start", "jiohotstar"),
    ("jio hot start", "jiohotstar"),
    ("jiyo hotstar", "jiohotstar"),
    ("geo hotstar", "jiohotstar"),
    ("go hot star", "jiohotstar"),
    ("go hotstar", "jiohotstar"),
    ("opengo hot star", "open jiohotstar"),
    ("open go hot star", "open jiohotstar"),
    ("jiohot start", "jiohotstar"),
    ("what's app", "whatsapp"),
    ("whats app", "whatsapp"),
    ("watsapp", "whatsapp"),
    ("what app", "whatsapp"),
    ("youtube shots", "youtube shorts"),
    ("u tube shorts", "youtube shorts"),
    ("utube shorts", "youtube shorts"),
    ("u-tube shorts", "youtube shorts"),
    ("chat gpt", "chatgpt"),
    ("chat g p t", "chatgpt"),
    ("mark eighty five", "mark 85"),
    ("mark eighty-five", "mark 85"),
    ("mark at five", "mark 85"),
    ("mark 80 five", "mark 85"),
    ("hulk buster", "hulkbuster"),
    ("hulk master", "hulkbuster"),
    ("ark reactor", "arc reactor"),
    ("arc creator", "arc reactor"),
    ("repulse her", "repulsor"),
    ("repulse our", "repulsor"),
    ("repulser", "repulsor"),
    ("houseparty protocol", "house party protocol"),
    ("bear hands", "barehands"),
    ("bare hand mode", "barehands mode"),
    ("bare hand camera", "barehands camera"),
    ("suit hood", "suit hud"),
    ("suit head", "suit hud"),
    ("ring night", "ring light"),
    ("bring light", "ring light"),
    ("ring lights", "ring light"),
    ("auto schooling", "auto scrolling"),
    ("auto-scrolling", "auto scrolling"),
    ("auto scroll in", "auto scrolling"),
    ("three d hologram", "3d hologram"),
    ("3 d hologram", "3d hologram"),
    ("three d model", "3d model"),
    ("3 d model", "3d model"),
    ("3d hollow gram", "3d hologram"),
    ("hollow gram", "hologram"),
    ("hollowgram", "hologram"),
    ("clap weak", "clap wake"),
    ("clap fake", "clap wake"),
    ("palm o doro", "pomodoro"),
    ("pomo doro", "pomodoro"),
    ("v s code", "vs code"),
    ("visual studio code", "vs code"),
)

_LEADING_FILLER_RE = re.compile(r"^(?:uh+|um+|erm+|ah+|hmm+|you know|actually|basically)[\s,]+", re.IGNORECASE)


def _consonant_skeleton(word: str) -> str:
    cleaned = re.sub(r"[^a-z]", "", word.lower())
    if not cleaned:
        return ""
    # Normalize common phonetic equivalents (ph->f, c/k->k, j/g->j, v/w->v)
    cleaned = cleaned.replace("ph", "f").replace("v", "w").replace("z", "s")
    first = cleaned[0]
    rest = re.sub(r"[aeiouyh]", "", cleaned[1:])
    # Collapse consecutive duplicates
    out = [first]
    for ch in rest:
        if ch != out[-1]:
            out.append(ch)
    return "".join(out)


def matches_wake_word(text: str, assistant_name: str = "jarvis") -> bool:
    """Return True if raw/corrected text contains the wake name (with phonetic tolerance)."""
    low = (text or "").lower().strip()
    if not low:
        return False
    wake_clean = re.sub(r"[^a-z0-9]+", "", (assistant_name or "jarvis").lower()) or "jarvis"
    flat = re.sub(r"[^a-z0-9]+", "", low)
    if "jarvis" in low or wake_clean in low or wake_clean in flat:
        return True
    for alias in _WAKE_MISHEARINGS:
        if alias in low:
            return True
    # Check leading two tokens with fuzzy match
    tokens = re.findall(r"[a-z0-9]+", low)[:4]
    for idx, tok in enumerate(tokens):
        if tok in _GREETING_WAKE_MISHEARINGS and idx > 0 and tokens[idx - 1] in ("hey", "hi", "ok", "yo", "hello"):
            return True
        if len(tok) >= 4 and difflib.SequenceMatcher(None, tok, wake_clean).ratio() >= 0.80:
            return True
        if len(tok) >= 4 and wake_clean == "jarvis" and _consonant_skeleton(tok) in ("jrws", "jrwsj", "jrbs", "jrvs"):
            return True
    return False


def normalize_wake_words(text: str, assistant_name: str = "jarvis") -> str:
    """Repair common phonetic wake-word misrecognitions without altering body nouns unnecessarily."""
    if not text:
        return ""
    out = text.strip()
    out = _LEADING_FILLER_RE.sub("", out).strip()

    # Repair greeting + ambiguous word (e.g. "Hey service, open YouTube" -> "Hey Jarvis, open YouTube")
    greet_alt = "|".join(re.escape(w) for w in _GREETING_WAKE_MISHEARINGS)
    out = re.sub(
        rf"^(hey|hi|hello|ok|yo)\s+(?:{greet_alt})\b",
        r"\1 Jarvis",
        out,
        count=1,
        flags=re.IGNORECASE,
    )

    # Repair unambiguous Jarvis variants anywhere in leading wake zone (first 25 chars)
    for alias in _WAKE_MISHEARINGS:
        out = re.sub(rf"(?i)\b{re.escape(alias)}\b", "Jarvis", out, count=2)

    # Standalone single/double-word near-miss like "jarvis?" -> "Jarvis" or custom wake name fuzzy match
    wake_target = (assistant_name or "Jarvis").strip()
    if wake_target.lower() in ("j.a.r.v.i.s.", "j.a.r.v.i.s", "jarvis"):
        wake_target = "Jarvis"
    tokens = out.split()
    if tokens:
        head_clean = re.sub(r"[^a-zA-Z0-9]", "", tokens[0]).lower()
        if head_clean in ("hey", "hi", "ok", "hello") and len(tokens) >= 2:
            second_clean = re.sub(r"[^a-zA-Z0-9]", "", tokens[1]).lower()
            if (
                len(second_clean) >= 4
                and second_clean != wake_target.lower()
                and difflib.SequenceMatcher(None, second_clean, wake_target.lower()).ratio() >= 0.78
            ):
                punct = tokens[1][len(second_clean) :] if tokens[1].lower().startswith(second_clean) else ""
                tokens[1] = f"{wake_target}{punct}"
                out = " ".join(tokens)
        elif (
            len(head_clean) >= 5
            and head_clean != wake_target.lower()
            and difflib.SequenceMatcher(None, head_clean, wake_target.lower()).ratio() >= 0.80
        ):
            punct = tokens[0][len(head_clean) :] if tokens[0].lower().startswith(head_clean) else ""
            tokens[0] = f"{wake_target}{punct}"
            out = " ".join(tokens)

    return out.strip()


def resolve_contact_mentions(text: str, contacts: Optional[Iterable[str]]) -> str:
    """Fuzzy-match misheard contact names after Call / WhatsApp / Message verbs against real contacts."""
    if not text or not contacts:
        return text
    valid_contacts = [c.strip() for c in contacts if c and c.strip()]
    if not valid_contacts:
        return text

    m = re.search(
        r"\b(call|dial|ring|whatsapp(?:\s+to)?|message|msg|text)\s+(?:my\s+)?([a-zA-Z][a-zA-Z\s]{1,28}?)(?=\s+(?:on|in|saying|that|:|$)|\s*$)",
        text,
        flags=re.IGNORECASE,
    )
    if not m:
        return text
    spoken = m.group(2).strip()
    spoken_low = spoken.lower()
    # Skip if already exact match or common generic noun
    if spoken_low in {c.lower() for c in valid_contacts} or spoken_low in ("my", "on", "in", "whatsapp", "phone"):
        return text

    best_contact = ""
    best_score = 0.0
    spoken_skel = _consonant_skeleton(spoken_low)
    for c in valid_contacts:
        cl = c.lower()
        seq_ratio = difflib.SequenceMatcher(None, spoken_low, cl).ratio()
        skel_ratio = difflib.SequenceMatcher(None, spoken_skel, _consonant_skeleton(cl)).ratio() if spoken_skel else 0.0
        score = max(seq_ratio, 0.55 * seq_ratio + 0.45 * skel_ratio)
        if score > best_score:
            best_score = score
            best_contact = c

    if best_contact and best_score >= 0.74:
        start, end = m.span(2)
        return text[:start] + best_contact + text[end:]
    return text


def correct_transcript(
    raw_text: str,
    assistant_name: str = "Jarvis",
    contacts: Optional[Iterable[str]] = None,
) -> str:
    """Full ASR transcript normalization: fillers -> wake words -> domain lexicon -> contact fuzzy match."""
    if not raw_text:
        return ""
    txt = re.sub(r"\s+", " ", raw_text).strip()
    txt = normalize_wake_words(txt, assistant_name=assistant_name)

    low = txt.lower()
    # Whole-word phonetic replacements
    for bad, good in _PHRASE_CORRECTIONS:
        if bad in low:
            txt = re.sub(rf"(?i)\b{re.escape(bad)}\b", good, txt)
            low = txt.lower()

    # "hotstar" solo or "hot star" -> "jiohotstar" when paired with open/phone/launch
    if "jiohotstar" not in low and re.search(r"\b(?:open|launch|start)\s+hot\s+star\b", low):
        txt = re.sub(r"(?i)\bhot\s+star\b", "JioHotstar", txt)

    txt = resolve_contact_mentions(txt, contacts)
    return re.sub(r"\s+", " ", txt).strip()


def build_whisper_context(
    assistant_name: str = "Jarvis",
    user_name: str = "Sir",
    contacts: Optional[Iterable[str]] = None,
    workspaces: Optional[Iterable[str]] = None,
) -> tuple[str, str]:
    """Generate adaptive Whisper initial_prompt and hotwords tuned to user's personal commands."""
    wake = (assistant_name or "Jarvis").strip()
    if wake.lower() in ("j.a.r.v.i.s.", "j.a.r.v.i.s"):
        wake = "Jarvis"
    contact_terms = [c.strip() for c in (contacts or []) if c and c.strip()][:8]
    ws_terms = [w.strip() for w in (workspaces or []) if w and w.strip()][:5]

    hotword_items = [
        wake,
        "Hey Jarvis",
        "JioHotstar",
        "WhatsApp",
        "YouTube Shorts",
        "Mark 85",
        "Hulkbuster",
        "Arc Reactor",
        "Quantum Core",
        "Barehands",
        "House Party Protocol",
        "Repulsor",
        "Suit HUD",
        "Ring Light",
        "Pomodoro",
        "alarm lagao",
        *contact_terms,
        *ws_terms,
    ]
    # Deduplicate cleanly preserving order
    seen: set[str] = set()
    unique_hotwords: list[str] = []
    for item in hotword_items:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            unique_hotwords.append(item)

    hotwords = ", ".join(unique_hotwords)
    contacts_part = f" Contacts: {', '.join(contact_terms)}." if contact_terms else ""
    prompt = (
        f"Voice command to offline AI assistant {wake} by {user_name}. "
        f"Examples: Hey {wake}, open YouTube Shorts, unlock my phone, open JioHotstar in my phone, "
        f"send WhatsApp message, generate 3D model of Iron Man Mark 85, house party protocol, "
        f"engage suit HUD, scan my screen, alarm lagao, mere dost ko call karo.{contacts_part}"
    )
    return prompt, hotwords
