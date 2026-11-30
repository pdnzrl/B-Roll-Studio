# -*- coding: utf-8 -*-
"""Detecção e instalação das dependências externas (FFmpeg, Deno/Node, yt-dlp, ddgs, winget).

Versão robusta. `detect()` nunca levanta exceção. Instalação: winget (Windows) e pip.
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def prep_path(force: bool = False) -> None:
    """Garante que ffmpeg/node/deno no WinGet e C:\\ffmpeg\\bin estejam no PATH."""
    extra = [r"C:\ffmpeg\bin"]
    home = os.path.expanduser("~")
    winget_pkgs = os.path.join(home, "AppData", "Local", "Microsoft", "WinGet", "Packages")
    if os.path.isdir(winget_pkgs):
        try:
            for pkg in os.listdir(winget_pkgs):
                root = os.path.join(winget_pkgs, pkg)
                if not os.path.isdir(root):
                    continue
                for dirpath, _dirs, files in os.walk(root):
                    if any(f.lower() in ("ffmpeg.exe", "node.exe", "deno.exe") for f in files):
                        extra.append(dirpath)
        except Exception:
            pass
    cur = os.environ.get("PATH", "")
    parts = cur.split(os.pathsep) if cur else []
    changed = False
    for p in extra:
        if p and os.path.isdir(p) and p not in parts:
            parts.insert(0, p)
            changed = True
    if changed or force:
        os.environ["PATH"] = os.pathsep.join(parts)


def _run_version(cmd: list, pattern: str) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                              errors="ignore", timeout=20, creationflags=CREATE_NO_WINDOW)
        out = (proc.stdout or "") + (proc.stderr or "")
        m = re.search(pattern, out)
        return m.group(1) if m else (out.strip().splitlines()[0][:60] if out.strip() else "")
    except Exception:
        return ""


def _module_ok(name: str) -> bool:
    try:
        if importlib.util.find_spec(name) is None:
            return False
        importlib.import_module(name)
        return True
    except Exception:
        return False


@dataclass
class Tool:
    key: str
    name_key: str
    ok: bool = False
    version: str = ""
    path: str = ""
    required: bool = False
    bundled: bool = False
    install_id: str = ""
    install_kind: str = ""
    desc_key: str = ""
    detail: str = ""


@dataclass
class Environment:
    tools: dict = field(default_factory=dict)
    ffmpeg_path: str = ""
    js_name: str = ""
    winget_ok: bool = False

    def get(self, key: str):
        return self.tools.get(key)

    @property
    def ytdlp_ok(self) -> bool:
        return bool(self.get("ytdlp") and self.get("ytdlp").ok)

    @property
    def ddgs_ok(self) -> bool:
        return bool(self.get("ddgs") and self.get("ddgs").ok)

    @property
    def essential_ok(self) -> bool:
        return self.ytdlp_ok and self.ddgs_ok

    @property
    def all_ok(self) -> bool:
        return all(t.ok for t in self.tools.values())

    @property
    def pending(self) -> int:
        return sum(1 for t in self.tools.values() if t.required and not t.ok)

    def js_runtimes(self):
        if self.js_name == "deno":
            return {"deno": {}}
        if self.js_name == "node":
            return {"node": {}}
        return None


def _find_ffmpeg() -> str:
    for cand in (shutil.which("ffmpeg"), shutil.which("ffmpeg.exe"),
                 r"C:\ffmpeg\bin\ffmpeg.exe"):
        if cand and os.path.exists(cand):
            return cand
    return shutil.which("ffmpeg") or ""


def detect() -> Environment:
    prep_path()
    env = Environment()
    tools = env.tools

    # FFmpeg (opcional, instalável via winget)
    ffmpeg_path = _find_ffmpeg()
    env.ffmpeg_path = ffmpeg_path or ""
    ffmpeg_ok = bool(ffmpeg_path) and bool(_run_version([ffmpeg_path, "-version"], r"ffmpeg version (\S+)") or ffmpeg_path)
    tools["ffmpeg"] = Tool(
        key="ffmpeg", name_key="tool_ffmpeg", ok=ffmpeg_ok,
        version=_run_version([ffmpeg_path, "-version"], r"ffmpeg version (\S+)") if ffmpeg_path else "",
        path=ffmpeg_path or "", required=False, bundled=False,
        install_id="Gyan.FFmpeg", install_kind="winget", desc_key="settings_ffmpeg_desc",
    )

    # JS runtime: deno ou node (opcional, instalável via winget)
    deno = shutil.which("deno") or shutil.which("deno.exe") or ""
    node = shutil.which("node") or shutil.which("node.exe") or ""
    if deno:
        js_name, js_path = "deno", deno
        js_version = _run_version([deno, "--version"], r"deno (\S+)")
    elif node:
        js_name, js_path = "node", node
        js_version = _run_version([node, "--version"], r"v?(\S+)")
    else:
        js_name, js_path, js_version = "", "", ""
    env.js_name = js_name
    tools["js"] = Tool(
        key="js", name_key="tool_js", ok=bool(js_path), version=js_version, path=js_path,
        required=False, bundled=False, install_id="DenoLand.Deno", install_kind="winget",
        desc_key="settings_js_desc", detail=js_name,
    )

    # yt-dlp (obrigatório; empacotado no app)
    yt_ok = _module_ok("yt_dlp")
    yt_version = ""
    if yt_ok:
        try:
            import yt_dlp  # noqa
            yt_version = str(getattr(getattr(yt_dlp, "version", None), "__version__", "") or "")
        except Exception:
            yt_ok = False
    tools["ytdlp"] = Tool(key="ytdlp", name_key="tool_ytdlp", ok=yt_ok, version=yt_version,
                          path="", required=True, bundled=True, desc_key="settings_ytdlp_desc")

    # ddgs (obrigatório; empacotado)
    ddgs_ok = _module_ok("ddgs")
    tools["ddgs"] = Tool(key="ddgs", name_key="tool_ddgs", ok=ddgs_ok, version="", path="",
                         required=True, bundled=True, desc_key="settings_ddgs_desc")

    # yt-dlp-ejs (opcional; empacotado)
    ejs_ok = _module_ok("yt_dlp_ejs")
    tools["ejs"] = Tool(key="ejs", name_key="tool_ejs", ok=ejs_ok, version="", path="",
                        required=False, bundled=True, desc_key="")

    # Pillow (opcional; empacotado)
    pillow_ok = _module_ok("PIL")
    tools["pillow"] = Tool(key="pillow", name_key="tool_pillow", ok=pillow_ok, version="", path="",
                           required=False, bundled=True, desc_key="")

    # winget (opcional; só Windows)
    winget = shutil.which("winget") or shutil.which("winget.exe") or ""
    env.winget_ok = bool(winget)
    tools["winget"] = Tool(key="winget", name_key="tool_winget", ok=bool(winget),
                           version="", path=winget or "", required=False, bundled=False)

    return env


def _clean_line(line: str) -> str:
    return (line or "").strip()


def install_winget(package_id: str, emit, cancel) -> tuple[bool, str]:
    winget = shutil.which("winget") or shutil.which("winget.exe")
    if not winget:
        return False, "winget não disponível"
    cmd = [winget, "install", "--id", package_id, "-e", "--source", "winget",
           "--accept-package-agreements", "--accept-source-agreements", "--silent"]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="ignore", creationflags=CREATE_NO_WINDOW)
    except Exception as e:
        return False, str(e)
    assert proc.stdout is not None
    for line in proc.stdout:
        if cancel and cancel():
            try:
                proc.terminate()
            except Exception:
                pass
            return False, "cancelado"
        line = _clean_line(line)
        if line:
            try:
                emit(line)
            except Exception:
                pass
    code = proc.wait()
    prep_path(force=True)
    return (code == 0), ("ok" if code == 0 else f"winget retornou {code}")


def pip_install(spec: str, emit) -> tuple[bool, str]:
    # em app empacotado (frozen) não há pip interno; usa python do sistema se existir
    python = shutil.which("python") or shutil.which("python3") or sys.executable
    if getattr(sys, "frozen", False) and (not python or python.endswith((".exe",)) and os.path.basename(python).lower().startswith("brollstudio")):
        python = shutil.which("python") or shutil.which("python3") or python
    try:
        proc = subprocess.run([python, "-m", "pip", "install", "-U", "--disable-pip-version-check", spec],
                              capture_output=True, text=True, encoding="utf-8", errors="ignore",
                              creationflags=CREATE_NO_WINDOW)
        out = (proc.stdout or "") + (proc.stderr or "")
        for line in out.splitlines():
            try:
                emit(line)
            except Exception:
                pass
        return (proc.returncode == 0), ("ok" if proc.returncode == 0 else "pip falhou")
    except Exception as e:
        return False, str(e)


def install_tool(tool: Tool, emit, cancel) -> tuple[bool, str]:
    kind = (getattr(tool, "install_kind", "") or "").lower()
    install_id = getattr(tool, "install_id", "") or ""
    try:
        emit(f"Instalando {getattr(tool, 'key', '') or install_id}…")
    except Exception:
        pass
    if kind == "winget" and install_id:
        return install_winget(install_id, emit, cancel)
    if kind == "pip" and install_id:
        return pip_install(install_id, emit)
    # nada a instalar
    return True, "nada a instalar"
