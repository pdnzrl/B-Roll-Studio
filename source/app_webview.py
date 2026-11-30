# -*- coding: utf-8 -*-
"""B-Roll Studio — app webview (Dark Glassmorphism, `backdrop-filter` real)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import threading
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import webview  # noqa

from broll import APP_BUILD, APP_NAME, APP_VERSION, CHANNEL_URL, CREDIT
from broll.core import ai, config, deps, media, script, winutil
from broll.core.resources import resource_path

PROVIDER_ICON_FILES = {"gemini": "provider_icons/gemini.png", "openai": "provider_icons/openai.png", "claude": "provider_icons/claude.png"}


def _asset(rel: str) -> str:
    try:
        return str(resource_path(os.path.join("assets", rel)))
    except Exception:
        return str(os.path.join(os.path.dirname(__file__), "_internal", "assets", rel))


def _web_dir() -> str:
    try:
        return str(resource_path("web"))
    except Exception:
        return str(os.path.join(os.path.dirname(__file__), "web"))


def _to_data_uri(path: str, mime: str = "image/png") -> str:
    """Converte arquivo em data: URI base64 (ícone sempre carrega + sempre serializável)."""
    try:
        import base64
        p = str(path)
        if not p or not os.path.exists(p):
            return ""
        with open(p, "rb") as f:
            data = base64.b64encode(f.read()).decode("ascii")
        if p.lower().endswith((".jpg", ".jpeg")):
            mime = "image/jpeg"
        elif p.lower().endswith(".svg"):
            mime = "image/svg+xml"
        elif p.lower().endswith(".ico"):
            mime = "image/x-icon"
        return f"data:{mime};base64,{data}"
    except Exception:
        return ""


def _icon_url(provider: str) -> str:
    provider = (provider or "").strip().lower()
    rel = PROVIDER_ICON_FILES.get(provider)
    if not rel:
        return ""
    return _to_data_uri(_asset(rel))


class Api:
    def __init__(self):
        self.cfg = config.Config()
        self.env = None
        self._cancel = False
        self._cancel_event = threading.Event()
        self._window = None

    # ---- meta ----
    def get_meta(self):
        logo = _to_data_uri(_asset("logo.png"))
        return {
            "app": APP_NAME, "version": APP_VERSION, "build": APP_BUILD,
            "credit": CREDIT, "channel": CHANNEL_URL,
            "logo": logo,
        }

    # ---- IA ----
    def _icon(self, provider):
        return _icon_url(provider)

    def detect_session(self, key):
        try:
            r = ai.detect_session((key or "").strip())
        except Exception as e:
            return None
        if not r:
            return None
        r = dict(r)
        r["icon"] = self._icon(r.get("provider"))
        return r

    def test_connection(self, key):
        key = (key or "").strip()
        session = None
        try:
            session = ai.detect_session(key)
        except Exception:
            session = None
        if not session:
            provider = self.cfg.provider
            model = self.cfg.model
            if provider and model:
                session = {"provider": provider, "key": key, "model": model}
        if not session:
            return {"ok": False, "msg": "Não foi possível identificar provedor/modelo."}
        ok, msg = ai.safe_test_connection(session)
        if ok:
            try:
                self.cfg.set("ai.provider", session["provider"], save=False)
                self.cfg.set("ai.model", session.get("model") or "", save=False)
                self.cfg.api_key = key
                self.cfg.save()
            except Exception:
                pass
        info = ai.provider_info(session.get("provider"))
        return {"ok": ok, "msg": msg, "session": session, "label": info.get("label"), "icon": self._icon(session.get("provider"))}

    def save_ai(self, key, provider, model):
        try:
            self.cfg.api_key = key
            self.cfg.set("ai.provider", provider, save=False)
            self.cfg.set("ai.model", model, save=True)
        except Exception:
            pass
        return True

    def get_ai(self):
        try:
            key = self.cfg.api_key
            provider = self.cfg.provider
            model = self.cfg.model
        except Exception:
            key, provider, model = "", "", ""
        info = ai.provider_info(provider)
        return {"key": key, "key_set": bool(key), "provider": provider, "model": model,
                "label": info.get("label") or provider, "icon": self._icon(provider)}

    def ai_session(self):
        try:
            s = self.cfg.ai_session()
        except Exception:
            s = None
        if s:
            s = dict(s)
            s["label"] = ai.provider_label(s["provider"])
        return s

    def list_models(self, provider, key):
        try:
            models, recommended = ai.list_models(provider, key)
            return {"models": models, "recommended": recommended}
        except Exception as e:
            return {"models": [], "recommended": None, "error": str(e)}

    # ---- ajustes ----
    def get_settings(self):
        c = self.cfg
        return {
            "output_dir": str(c.output_dir), "video_height": c.get("video_height", 1080),
            "video_duration": c.get("video_duration", 600), "ai_expand": c.get("ai_expand", True),
            "open_when_done": c.get("open_when_done", False), "notify_done": c.get("notify_done", True),
            "language": c.language,
        }

    def save_settings(self, data):
        try:
            data = data or {}
            for k in ("video_height", "video_duration"):
                if k in data:
                    v = data[k]
                    if v is None or v == "none" or v == "max" or v == "":
                        self.cfg.set(k, None, save=False)
                    else:
                        self.cfg.set(k, int(v), save=False)
            for k in ("output_dir", "language"):
                if k in data and data[k] is not None:
                    self.cfg.set(k, data[k], save=False)
            for k in ("ai_expand", "open_when_done", "notify_done"):
                if k in data:
                    self.cfg.set(k, bool(data[k]), save=False)
            self.cfg.save()
        except Exception:
            pass
        return True

    def pick_folder(self):
        try:
            res = self._window.create_file_dialog(webview.FOLDER_DIALOG)
            if res and len(res):
                return str(res[0])
        except Exception:
            pass
        return None

    def cancel(self):
        self._cancel = True
        try:
            self._cancel_event.set()
        except Exception:
            pass
        return True

    # ---- dependências ----
    def deps_detect(self):
        try:
            env = deps.detect()
            self.env = env
        except Exception as e:
            return {"tools": [], "all_ok": False, "error": str(e)}
        tools = []
        for t in env.tools.values():
            tools.append({"key": t.key, "name_key": t.name_key, "ok": bool(t.ok), "version": t.version or "",
                          "required": bool(t.required), "install_kind": t.install_kind or "", "install_id": t.install_id or "",
                          "bundled": bool(getattr(t, "bundled", False))})
        return {"tools": tools, "all_ok": env.all_ok, "essential_ok": env.essential_ok,
                "ffmpeg_path": env.ffmpeg_path, "js_name": env.js_name}

    def deps_install(self, key):
        try:
            env = self.env or deps.detect()
            tool = env.tools.get(key)
            if not tool:
                return {"ok": False, "msg": "tool não encontrada"}
            logs = []
            ok, msg = deps.install_tool(tool, emit=lambda m: logs.append(str(m)), cancel=lambda: self._cancel_event.is_set())
            self.env = deps.detect()
            return {"ok": bool(ok), "msg": msg, "logs": logs}
        except Exception as e:
            return {"ok": False, "msg": str(e)}

    # ---- trabalho ----
    def _emit(self, target, msg):
        try:
            js = f"window.onAppLog({json.dumps(target)}, {json.dumps(str(msg))})"
            self._window.evaluate_js(js)
        except Exception:
            pass

    def _reporter(self, target):
        def emit(event):
            try:
                etype = event.get("type")
                if etype == "log":
                    self._emit(target, str(event.get("text") or ""))
                elif etype in ("stage", "stage_raw"):
                    self._emit(target, str(event.get("text") or event.get("key") or ""))
                elif etype == "item":
                    item = event.get("item") or {}
                    self._emit(target, "• " + str(item.get("termo") or item.get("title") or item.get("name") or "item"))
            except Exception:
                pass
        return media.Reporter(emit=emit, t=lambda k: k, cancel=self._cancel_event)

    def _media_settings(self):
        ms = media.MediaSettings()
        try:
            h = self.cfg.get("video_height", 1080)
            ms.height = None if h in (None, "", "max", "máxima", "maxima", "qualidade máxima", "qualidade maxima") else int(h or 1080)
        except Exception:
            ms.height = 1080
        try:
            d = self.cfg.get("video_duration", 600)
            ms.duration = None if d in (None, "", "max", "ilimitado", "sem limite", "nolimit", "no_limit", -1, 0) else int(d or 600)
        except Exception:
            ms.duration = 600
        try:
            ms.ffmpeg = getattr(self.env, "ffmpeg_path", "") or ""
        except Exception:
            ms.ffmpeg = ""
        try:
            js = getattr(self.env, "js_runtimes", None)
            ms.js_runtimes = js() if callable(js) else js
        except Exception:
            ms.js_runtimes = None
        return ms

    def run_search(self, data):
        threading.Thread(target=self._search_worker, args=(data,), daemon=True).start()
        return True

    def _search_worker(self, data):
        target = data.get("target") or "log-search"
        try:
            self._cancel = False
            try:
                self._cancel_event.clear()
            except Exception:
                pass
            term = (data.get("term") or "").strip()
            qty = int(data.get("qty") or 3)
            folder = Path(data.get("folder") or self.cfg.ensure_output()).expanduser()
            os.makedirs(folder, exist_ok=True)
            media_mode = (data.get("media") or "video").lower()
            lang = data.get("lang") or "same"
            settings = self._media_settings()
            rep = self._reporter(target)
            self._emit(target, "Buscando: " + term)
            extra = None
            if data.get("ai_expand", True):
                session = self.cfg.ai_session()
                if session:
                    try:
                        extra = ai.generate_queries(session, term, count=3, lang=lang)
                        if extra:
                            self._emit(target, "Termos extras (IA): " + "; ".join(extra))
                    except Exception:
                        extra = None
            want_video = media_mode in ("video", "videos", "ambos", "auto", "automatico", "automático", "both", "all")
            want_image = media_mode in ("imagem", "imagens", "image", "ambos", "auto", "automatico", "automático", "both", "all")
            if want_video:
                media.download_videos(term, folder, qty, settings, rep, extra_queries=extra or None)
            if want_image:
                media.download_images(term, folder, qty, rep, extra_queries=extra or None)
            self._emit(target, "Concluído.")
            if self.cfg.get("open_when_done", False):
                try:
                    winutil.open_path(folder)
                except Exception:
                    pass
        except media.DownloadCancelled:
            self._emit(target, "Cancelado.")
        except Exception as e:
            self._emit(target, "Erro: " + str(e))

    def run_full(self, data):
        threading.Thread(target=self._full_worker, args=(data,), daemon=True).start()
        return True

    def _full_worker(self, data):
        target = data.get("target") or "log-full"
        try:
            self._cancel = False
            try:
                self._cancel_event.clear()
            except Exception:
                pass
            text = data.get("text") or ""
            folder = Path(data.get("folder") or self.cfg.ensure_output()).expanduser()
            os.makedirs(folder, exist_ok=True)
            qty = int(data.get("qty") or 2)
            media_mode = data.get("media") or "auto"
            session = self.cfg.ai_session()
            settings = self._media_settings()
            rep = self._reporter(target)
            blocks = script.split_script(text)
            self._emit(target, "Identificando itens com a IA…")
            items = None
            try:
                items = script.extract_items(session, blocks, "same", rep)
            except Exception as e:
                self._emit(target, "IA: " + str(e) + "; usando extração simples.")
                items = None
            if not items:
                items = [{"tipo": "video", "termo": b[:60], "trecho": b[:80], "imgs": 0, "vids": 0} for b in blocks[:8]]
            self._emit(target, f"{len(items)} itens encontrados. Baixando…")
            try:
                script.download_items(items, folder, media_mode, qty, settings, rep)
            except Exception as e:
                self._emit(target, "Erro no download: " + str(e))
            self._emit(target, "Concluído.")
        except Exception as e:
            self._emit(target, "Erro: " + str(e))


def main() -> int:
    try:
        winutil.enable_dpi_awareness()
        winutil.set_app_user_model_id("PerebinhaEdits.BrollStudio.3")
    except Exception:
        pass

    api = Api()
    web = _web_dir()
    index = os.path.join(web, "index.html")
    if not os.path.exists(index):
        index = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp", "index.html")

    window = webview.create_window(
        f"{APP_NAME} {APP_VERSION}",
        url=index,
        js_api=api,
        width=1240, height=840, min_size=(960, 660),
        background_color="#080A10",
    )
    api._window = window

    def _blur():
        try:
            hwnd = winutil.hwnd_of(window.native)
            if hwnd and os.name == "nt":
                import ctypes, ctypes.wintypes
                val = ctypes.c_int(3)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.wintypes.HWND(hwnd), 38, ctypes.byref(val), ctypes.sizeof(val))
                class ACCENTPOLICY(ctypes.Structure):
                    _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int), ("GradientColor", ctypes.c_int), ("AnimationId", ctypes.c_int)]
                class WINCOMPATTRDATA(ctypes.Structure):
                    _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.POINTER(ACCENTPOLICY)), ("SizeOfData", ctypes.c_size_t)]
                accent = ACCENTPOLICY(4, 0, 0xCC080A10, 0)
                data2 = WINCOMPATTRDATA(19, ctypes.pointer(accent), ctypes.sizeof(accent))
                ctypes.windll.user32.SetWindowCompositionAttribute(ctypes.wintypes.HWND(hwnd), ctypes.byref(data2))
        except Exception:
            pass

    try:
        webview.start(_blur, debug=False)
    except Exception:
        _write_log("ERRO webview.start:\n" + traceback.format_exc())
        raise
    return 0


def _write_log(text):
    try:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "BrollStudio", "logs")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "startup.log"), "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        _write_log("FALHA AO INICIAR:\n" + traceback.format_exc())
        # fallback Tkinter se webview falhar
        try:
            sys.argv = [sys.argv[0]]
            from broll.ui.app import main as tk_main
            tk_main()
        except Exception:
            _write_log("FALHA FALLBACK TK:\n" + traceback.format_exc())
            raise
