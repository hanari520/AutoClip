# -*- coding: utf-8 -*-
"""ASR Correction Pending Queue Manager.

Stores LLM-suggested ASR corrections from Step 3 into ``configs/asr_dict_pending.json``
with strict guardrails, allowing the user to review and promote each candidate to either
the streamer-specific ``asr_dict`` or the global ``configs/asr_dict.txt``.
"""

import json
import os
import re
import threading
from datetime import datetime
from typing import Dict, List

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PENDING_PATH = os.path.join(PROJECT_ROOT, "configs", "asr_dict_pending.json")
GLOBAL_DICT_PATH = os.path.join(PROJECT_ROOT, "configs", "asr_dict.txt")
STREAMER_DIR = os.path.join(PROJECT_ROOT, "configs", "streamers")

_LOCK = threading.Lock()
_PUNCT_OR_DIGIT_RE = re.compile(r"^[\d\s\W_]+$", re.UNICODE)


def _load_global_keys() -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    if not os.path.exists(GLOBAL_DICT_PATH):
        return mapping
    with open(GLOBAL_DICT_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(maxsplit=1)
            if len(parts) == 2:
                mapping[parts[0].replace("_", " ")] = parts[1].replace("_", " ")
    return mapping


def _load_streamer_keys(streamer: str) -> Dict[str, str]:
    if not streamer:
        return {}
    path = os.path.join(STREAMER_DIR, f"{streamer}.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            cfg = json.load(f)
        d = cfg.get("asr_dict")
        return {str(k): str(v) for k, v in d.items()} if isinstance(d, dict) else {}
    except Exception:
        return {}


def load_pending() -> List[dict]:
    with _LOCK:
        if not os.path.exists(PENDING_PATH):
            return []
        try:
            with open(PENDING_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception:
            return []


def _save_pending_unlocked(items: List[dict]) -> None:
    os.makedirs(os.path.dirname(PENDING_PATH), exist_ok=True)
    with open(PENDING_PATH, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
        f.write("\n")


def add_candidates(corrections: List[dict], streamer: str = "") -> int:
    """Validate and merge LLM-proposed ASR corrections into the pending queue."""
    if not corrections or not isinstance(corrections, list):
        return 0

    streamer = (streamer or "").strip()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    with _LOCK:
        global_keys = _load_global_keys()
        streamer_keys = _load_streamer_keys(streamer)
        existing: List[dict] = []
        if os.path.exists(PENDING_PATH):
            try:
                with open(PENDING_PATH, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, list):
                    existing = loaded
            except Exception:
                existing = []

        index = {(it.get("wrong", ""), it.get("right", "")): it for it in existing}
        added_or_updated = 0

        for item in corrections:
            if not isinstance(item, dict):
                continue
            wrong = str(item.get("wrong", "")).strip()
            right = str(item.get("right", "")).strip()
            context = str(item.get("context", "")).strip()[:80]
            # Guardrails: skip empty, single-char, identical, multiline, or pure digits/punct
            if not wrong or not right or wrong == right:
                continue
            if len(wrong) < 2 or len(wrong) > 20 or len(right) > 20:
                continue
            if "\n" in wrong or "\n" in right or "\t" in wrong or "\t" in right:
                continue
            if _PUNCT_OR_DIGIT_RE.match(wrong):
                continue
            # Already covered in global or streamer dictionary
            if wrong in global_keys or wrong in streamer_keys:
                continue

            key = (wrong, right)
            if key in index:
                entry = index[key]
                entry["count"] = int(entry.get("count", 1)) + 1
                entry["last_seen"] = now_str
                if context and not entry.get("context"):
                    entry["context"] = context
                if streamer and not entry.get("streamer"):
                    entry["streamer"] = streamer
            else:
                entry = {
                    "wrong": wrong,
                    "right": right,
                    "streamer": streamer,
                    "context": context,
                    "count": 1,
                    "last_seen": now_str,
                }
                existing.append(entry)
                index[key] = entry
            added_or_updated += 1

        if added_or_updated:
            existing.sort(key=lambda x: (-int(x.get("count", 1)), x.get("wrong", "")))
            _save_pending_unlocked(existing)
        return added_or_updated


def _remove_pending_unlocked(wrong: str, right: str) -> bool:
    if not os.path.exists(PENDING_PATH):
        return False
    try:
        with open(PENDING_PATH, "r", encoding="utf-8") as f:
            items = json.load(f)
    except Exception:
        return False
    new_items = [it for it in items if not (it.get("wrong") == wrong and it.get("right") == right)]
    if len(new_items) == len(items):
        return False
    _save_pending_unlocked(new_items)
    return True


def ignore_candidate(wrong: str, right: str) -> bool:
    with _LOCK:
        return _remove_pending_unlocked(wrong, right)


def accept_to_global(wrong: str, right: str) -> bool:
    wrong = wrong.strip()
    right = right.strip()
    if not wrong or not right or wrong == right:
        return False
    with _LOCK:
        global_keys = _load_global_keys()
        if wrong not in global_keys:
            w_tok = wrong.replace(" ", "_")
            r_tok = right.replace(" ", "_")
            need_newline = False
            if os.path.exists(GLOBAL_DICT_PATH) and os.path.getsize(GLOBAL_DICT_PATH) > 0:
                with open(GLOBAL_DICT_PATH, "rb") as rf:
                    rf.seek(-1, os.SEEK_END)
                    need_newline = rf.read(1) != b"\n"
            with open(GLOBAL_DICT_PATH, "a", encoding="utf-8") as af:
                if need_newline:
                    af.write("\n")
                af.write(f"{w_tok} {r_tok}\n")
        _remove_pending_unlocked(wrong, right)
        return True


def accept_to_streamer(wrong: str, right: str, streamer: str) -> bool:
    wrong = wrong.strip()
    right = right.strip()
    streamer = (streamer or "").strip()
    if not wrong or not right or wrong == right or not streamer:
        return False
    cfg_path = os.path.join(STREAMER_DIR, f"{streamer}.json")
    if not os.path.exists(cfg_path):
        return False
    with _LOCK:
        with open(cfg_path, "r", encoding="utf-8-sig") as f:
            cfg = json.load(f)
        s_dict = cfg.get("asr_dict")
        if not isinstance(s_dict, dict):
            s_dict = {}
        s_dict[wrong] = right
        cfg["asr_dict"] = s_dict
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
            f.write("\n")
        _remove_pending_unlocked(wrong, right)
        return True
