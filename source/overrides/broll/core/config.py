# -*- coding: utf-8 -*-
"""Configuração persistente, pastas do app e chave de IA protegida pelo Windows (DPAPI).

`ai_session()` revalida o modelo em tempo real contra a API oficial do provedor:
se o provedor atualizar/descontinuar modelos, o app re-sincroniza automaticamente.
"""
from __future__ import annotations

import copy
import ctypes
import json
import os
import threading
from pathlib import Path

from .. import APP_VERSION
from . import winutil

APP_SLUG = "BrollStudio"


def _env_path(var: str, fallback: Path) -> Path:
    raw = os.environ.get(var)
    return Path(raw) if raw else fallback


APPDATA_DIR = _env_path("APPDATA", Path.home() / "AppData" / "Roaming") / APP_SLUG
LOCAL_DIR = _env_path("LOCALAPPDATA", Path.home() / "AppData" / "Local") / APP_SLUG
CONFIG_PATH = APPDATA_DIR / "config.json"
HISTORY_PATH = APPDATA_DIR / "history.json"
LOG_DIR = LOCAL_DIR / "logs"
THUMB_DIR = LOCAL_DIR / "thumbs"
CACHE_DIR = LOCAL_DIR / "cache"
TEMP_DIR = LOCAL_DIR / "temp"


def _default_output() -> Path:
    home = Path.home()
    for name in ("Videos", "Vídeos", "Videos", "Documents"):
        p = home / name
        if p.is_dir():
            return p / "B-Roll Studio"
    return home / "B-Roll Studio"


def detect_language() -> str:
    try:
        if os.name == "nt":
            lang = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
            return {0x16: "pt", 0x09: "en", 0x0A: "es"}.get(lang, "en")
        raw = (os.environ.get("LANG") or "").lower()
        if raw.startswith("pt"):
            return "pt"
        if raw.startswith("es"):
            return "es"
        if raw.startswith("en"):
            return "en"
    except Exception:
        pass
    return "en"


def detect_provider(key: str):
    try:
        from .ai import detect_provider as _dp
        return _dp(key)
    except Exception:
        return None


DEFAULTS = {
    "version": APP_VERSION,
    "language": "",
    "output_dir": str(_default_output()),
    "open_when_done": False,
    "notify_done": True,
    "video_height": 1080,
    "video_duration": 600,
    "ai_expand": True,
    "search": {"media": "videos", "qty": 3, "lang_terms": "same"},
    "script": {"media": "auto", "qty": 2, "lang_terms": "same"},
    "ai": {"provider": "", "model": "", "key": ""},
    "window": {"width": 1180, "height": 760, "maximized": False},
    "first_run": True,
}


def _merge(base: dict, incoming: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (incoming or {}).items():
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


class Config:
    def __init__(self) -> None:
        self.path = CONFIG_PATH
        self._lock = threading.RLock()
        self.data = copy.deepcopy(DEFAULTS)
        for d in (APPDATA_DIR, LOCAL_DIR, LOG_DIR, THUMB_DIR, CACHE_DIR, TEMP_DIR):
            try:
                d.mkdir(parents=True, exist_ok=True)
            except Exception:
                pass
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.data = _merge(DEFAULTS, raw)
        except Exception:
            self.data = copy.deepcopy(DEFAULTS)
        if not self.data.get("language"):
            self.data["language"] = detect_language()

    def save(self) -> None:
        with self._lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
                os.replace(tmp, self.path)
            except Exception:
                pass

    def get(self, key: str, default=None):
        cur = self.data
        for part in key.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return default
        return cur

    def set(self, key: str, value, save: bool = True) -> None:
        with self._lock:
            parts = key.split(".")
            cur = self.data
            for part in parts[:-1]:
                if part not in cur or not isinstance(cur[part], dict):
                    cur[part] = {}
                cur = cur[part]
            cur[parts[-1]] = value
        if save:
            self.save()

    def reset(self) -> None:
        with self._lock:
            self.data = copy.deepcopy(DEFAULTS)
        self.save()

    @property
    def language(self) -> str:
        return self.data.get("language") or "en"

    @language.setter
    def language(self, value: str) -> None:
        self.data["language"] = value
        self.save()

    @property
    def output_dir(self) -> Path:
        try:
            return Path(self.data.get("output_dir") or _default_output()).expanduser()
        except Exception:
            return _default_output()

    def ensure_output(self) -> Path:
        folder = self.output_dir
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except Exception:
            folder = _default_output()
            folder.mkdir(parents=True, exist_ok=True)
            self.set("output_dir", str(folder))
        return folder

    @property
    def api_key(self) -> str:
        stored = self.data.get("ai", {}).get("key") or ""
        key = winutil.dpapi_unprotect(stored) if stored else ""
        if key:
            return key
        for var in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
            value = os.environ.get(var, "").strip()
            if value:
                return value
        return ""

    @api_key.setter
    def api_key(self, value: str) -> None:
        token = winutil.dpapi_protect(value.strip()) if value.strip() else ""
        self.set("ai.key", token)

    @property
    def provider(self) -> str:
        return (self.data.get("ai", {}).get("provider") or "").strip()

    @property
    def model(self) -> str:
        return (self.data.get("ai", {}).get("model") or "").strip()

    def ai_session(self, refresh: bool = True) -> dict | None:
        key = self.api_key
        if not key:
            return None

        from . import ai as ai_module

        provider = self.provider or ai_module.detect_provider(key) or ""
        model = self.model

        # Identificar provedor automaticamente se ainda não houver.
        if not provider:
            try:
                detected = ai_module.detect_session(key)
                if detected:
                    provider = detected["provider"]
                    model = model or detected.get("model") or ""
                    self.set("ai.provider", provider, save=False)
                    if detected.get("model"):
                        self.set("ai.model", detected["model"], save=False)
                    self.save()
            except Exception:
                pass

        if not provider:
            return None

        # Revalidar o modelo em TEMPO REAL contra a API oficial do provedor.
        if refresh:
            try:
                models, recommended = ai_module.list_models(provider, key)
                if models:
                    if not model or model not in models:
                        model = recommended or models[0]
                        self.set("ai.model", model, save=True)
            except Exception:
                pass

        if not model:
            # último recurso: modelo recomendado/fallback
            try:
                model = ai_module.default_model(provider) or model
            except Exception:
                model = model
            if model:
                self.set("ai.model", model, save=True)

        if not provider or not model:
            return None

        return {"provider": provider, "key": key, "model": model}
