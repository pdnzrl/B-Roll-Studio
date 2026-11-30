# -*- coding: utf-8 -*-
"""Interface escura minimalista com blur — 3 abas: Busca específica, Busca completa, Ajustes.

Primeira tela ao entrar: verificação de dependências.
- Faltando dependências obrigatórias: informa e solicita instalação (instala por ali mesmo).
- Nada faltando: segue direto para a home.
"""
from __future__ import annotations

import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .. import APP_BUILD, APP_NAME, APP_VERSION, CHANNEL_URL, CREDIT
from ..core import ai, config, deps, media, winutil
from ..core.resources import resource_path
from .theme import P, Palette, Theme

try:
    from PIL import Image, ImageTk
except Exception:  # pragma: no cover
    Image = None
    ImageTk = None


APP_TITLE = f"{APP_NAME} {APP_VERSION}"

PROVIDER_ICON_FILES = {
    "gemini": "provider_icons/gemini.png",
    "openai": "provider_icons/openai.png",
    "claude": "provider_icons/claude.png",
}


def _asset(rel: str) -> str:
    try:
        return resource_path(os.path.join("assets", rel))
    except Exception:
        return os.path.join(os.path.dirname(__file__), "..", "..", "_internal", "assets", rel)


def _rounded(widget, **kw):
    try:
        widget.configure(**kw)
    except Exception:
        pass


def apply_window_blur(root: tk.Tk) -> None:
    """Melhor esforço para 'blur' real do SO (acrílico/Mica no Windows 11)."""
    try:
        hwnd = winutil.hwnd_of(root)
    except Exception:
        hwnd = None
    if not hwnd or os.name != "nt":
        return
    try:
        import ctypes
        import ctypes.wintypes

        class ACCENTPOLICY(ctypes.Structure):
            _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                        ("GradientColor", ctypes.c_int), ("AnimationId", ctypes.c_int)]

        class WINCOMPATTRDATA(ctypes.Structure):
            _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.POINTER(ACCENTPOLICY)),
                        ("SizeOfData", ctypes.c_size_t)]

        accent = ACCENTPOLICY(4, 0, 0xCC0D0B11, 0)  # ACCENT_ENABLE_ACRYLICBLURBEHIND (ARGB)
        data = WINCOMPATTRDATA(19, ctypes.pointer(accent), ctypes.sizeof(accent))  # WCA_ACCENT_POLICY
        ctypes.windll.user32.SetWindowCompositionAttribute(ctypes.wintypes.HWND(hwnd), ctypes.byref(data))
    except Exception:
        try:
            import ctypes
            import ctypes.wintypes
            # DWMWA_SYSTEMBACKDROP_TYPE = 38 ; DWMSBT_TRANSIENTWINDOW = 3 (Mica/Acrylic)
            val = ctypes.c_int(3)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.wintypes.HWND(hwnd), 38, ctypes.byref(val), ctypes.sizeof(val))
        except Exception:
            pass


class RoundedButton(tk.Canvas):
    """Botão minimalista com cantos arredondados e hover."""

    def __init__(self, parent, text, command=None, *, primary=False, width=None, height=40,
                 bg=None, fg=None, font=("Segoe UI", 10, "bold"), radius=12, icon_img=None):
        super().__init__(parent, highlightthickness=0, bd=0, bg=_surface_of(parent), height=height)
        self.text = text
        self.command = command
        self.primary = primary
        self.radius = radius
        self.icon_img = icon_img
        self.font = font
        self._bg = bg or (Palette.ACCENT if primary else Palette.SURFACE_2)
        self._fg = fg or ("#ffffff" if primary else Palette.TEXT)
        self._hover = Palette.ACCENT_2 if primary else Palette.SURFACE
        self._fixed_w = width
        if width:
            self.configure(width=width)
        self.bind("<Enter>", lambda e: self._draw(self._hover))
        self.bind("<Leave>", lambda e: self._draw(self._bg))
        self.bind("<Button-1>", self._click)
        self.bind("<Configure>", lambda e: self._draw(self._bg))
        self._draw(self._bg)

    def _click(self, _e):
        if self.command:
            try:
                self.command()
            except Exception as exc:  # nunca deixar a UI crashar
                messagebox.showerror("Erro", str(exc))

    def _draw(self, fill):
        self.delete("all")
        w = self.winfo_width() or self._fixed_w or 120
        h = self.winfo_height() or int(self.cget("height") or 40)
        r = self.radius
        # rounded rect via smooth polygon
        pts = [r, 0, w - r, 0, w, 0, w, r, w, h - r, w, h, w - r, h, r, h, 0, h, 0, h - r, 0, r, 0, 0]
        self.create_polygon(pts, smooth=True, fill=fill, outline=Palette.BORDER, width=1)
        x = w / 2
        if self.icon_img is not None:
            self.create_image(x - 4, h / 2, image=self.icon_img, anchor="e")
            self.create_text(x + 8, h / 2, text=self.text, fill=self._fg, font=self.font, anchor="w")
        else:
            self.create_text(x, h / 2, text=self.text, fill=self._fg, font=self.font)

    def set_text(self, text):
        self.text = text
        self._draw(self._bg)


def _surface_of(widget):
    try:
        return widget.cget("bg")
    except Exception:
        return Palette.BG


class ScrollFrame(tk.Frame):
    def __init__(self, parent, bg=Palette.BG):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scroll = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scroll.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", self._wheel)

    def _wheel(self, e):
        try:
            self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        except Exception:
            pass


class BrollApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg = config.Config()
        self.env = None
        self._cancel = False
        self._ai_icons: dict[str, object] = {}
        self._current_ai_icon = None
        self._active_tab = "search"

        self.theme = Theme(self)
        self.title(APP_TITLE)
        self.geometry("1180x760")
        self.minsize(900, 620)
        self.configure(bg=Palette.BG)

        # erros de thread nunca derrubam o app
        try:
            self.tk.report_callback_exception = self._report_exception
        except Exception:
            pass
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        try:
            self._setup_icon()
        except Exception:
            pass
        try:
            self._apply_dark()
        except Exception:
            pass
        try:
            self.show_dependencies()
        except Exception:
            # nunca deixar a app falhar ao abrir: tenta direto a home
            try:
                self.show_home()
            except Exception:
                pass

    # ---------------- infra ----------------
    def _setup_icon(self):
        try:
            icon = _asset("icon.ico")
            if os.path.exists(icon):
                self.iconbitmap(icon)
        except Exception:
            pass

    def _apply_dark(self):
        try:
            winutil.set_dark_titlebar(self)
        except Exception:
            pass
        try:
            winutil.set_titlebar_color(self, Palette.BG)
        except Exception:
            pass
        try:
            style = ttk.Style(self)
            style.theme_use("clam")
            style.configure("TNotebook", background=Palette.BG, borderwidth=0)
            style.configure("TNotebook.Tab", background=Palette.SURFACE, foreground=Palette.MUTED,
                            padding=(18, 8), borderwidth=0)
            style.map("TNotebook.Tab", background=[("selected", Palette.ACCENT)],
                      foreground=[("selected", "#ffffff")])
            style.configure("Vertical.TScrollbar", background=Palette.SURFACE_2, troughcolor=Palette.BG,
                            borderwidth=0, arrowcolor=Palette.MUTED)
            style.configure("TProgressbar", background=Palette.ACCENT, troughcolor=Palette.SURFACE_2, borderwidth=0)
        except Exception:
            pass
        try:
            apply_window_blur(self)
        except Exception:
            pass
        self.after(200, self._safe_blur)

    def _safe_blur(self):
        try:
            apply_window_blur(self)
        except Exception:
            pass

    def _report_exception(self, exc, val, tb):
        # robustez: nunca encerrar o app por exceção de callback
        try:
            self._log_line(f"Erro interno: {val}")
        except Exception:
            pass

    def _clear(self):
        for w in self.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass

    # ---------------- tela 1: dependências ----------------
    def show_dependencies(self):
        self._clear()
        self.configure(bg=Palette.BG)
        wrap = tk.Frame(self, bg=Palette.BG)
        wrap.place(relx=0.5, rely=0.5, anchor="center")

        card = tk.Frame(wrap, bg=Palette.SURFACE, padx=44, pady=40, highlightthickness=1,
                        highlightbackground=Palette.BORDER, highlightcolor=Palette.BORDER)
        card.pack()

        self._title_label(card, "Verificando dependências").pack(anchor="w")
        self.dep_status = tk.Label(card, text="Analisando o ambiente…", font=("Segoe UI", 10),
                                   bg=Palette.SURFACE, fg=Palette.MUTED, justify="left")
        self.dep_status.pack(anchor="w", pady=(8, 14))

        self.dep_list = tk.Frame(card, bg=Palette.SURFACE)
        self.dep_list.pack(fill="x")

        self.dep_bar = ttk.Progressbar(card, mode="indeterminate", length=360, style="TProgressbar")
        self.dep_bar.pack(fill="x", pady=(14, 0))
        try:
            self.dep_bar.start(12)
        except Exception:
            pass

        self.dep_actions = tk.Frame(card, bg=Palette.SURFACE)
        self.dep_actions.pack(fill="x", pady=(16, 0))

        self.dep_log = tk.Text(card, height=6, width=58, bg=Palette.ENTRY_BG, fg=Palette.MUTED,
                               relief="flat", bd=0, font=("Consolas", 9), wrap="word",
                               highlightthickness=1, highlightbackground=Palette.BORDER)
        self.dep_log.pack(fill="x", pady=(14, 0))
        self.dep_log.configure(state="disabled")

        # rodapé de versão + créditos
        foot = tk.Frame(card, bg=Palette.SURFACE)
        foot.pack(fill="x", pady=(18, 0))
        tk.Label(foot, text=f"{APP_VERSION} · build {APP_BUILD}", font=("Segoe UI", 8),
                 bg=Palette.SURFACE, fg=Palette.FAINT).pack(side="left")
        self._credit_label(foot, bg=Palette.SURFACE).pack(side="right")

        self._scan_dependencies()

    def _scan_dependencies(self, *_):
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self):
        try:
            env = deps.detect()
        except Exception as e:
            env = None
            self.after(0, self._dep_log, f"Falha ao verificar dependências: {e}")
        self.after(0, self._on_scanned, env)

    def _on_scanned(self, env):
        self.env = env
        try:
            self.dep_bar.stop()
        except Exception:
            pass
        # limpar lista e ações
        for w in self.dep_list.winfo_children():
            w.destroy()
        for w in self.dep_actions.winfo_children():
            w.destroy()

        missing = self._missing_required(env)

        if env is not None:
            for tool in env.tools.values():
                self._render_dep_row(tool)

        if not missing:
            self.dep_status.configure(text="Tudo pronto. Nenhuma dependência faltando.", fg=Palette.SUCCESS)
            self.after(350, self.show_home)
            return

        names = ", ".join(self._tool_name(t) for t in missing)
        self.dep_status.configure(
            text=f"Faltam {len(missing)} dependência(s): {names}.\nInstale pelo botão abaixo para continuar.",
            fg=Palette.WARN)

        RoundedButton(self.dep_actions, "Instalar tudo", command=self._install_all_missing,
                      primary=True, width=150, height=38).pack(side="left")
        RoundedButton(self.dep_actions, "Verificar novamente", command=self._scan_dependencies,
                      width=170, height=38).pack(side="left", padx=8)

    def _render_dep_row(self, tool):
        row = tk.Frame(self.dep_list, bg=Palette.SURFACE)
        row.pack(fill="x", pady=2)
        ok = bool(getattr(tool, "ok", False))
        required = bool(getattr(tool, "required", True))
        dot = Palette.SUCCESS if ok else (Palette.RISK if required else Palette.WARN)
        tk.Label(row, text="●", font=("Segoe UI", 10), bg=Palette.SURFACE, fg=dot).pack(side="left")
        tk.Label(row, text=self._tool_name(tool), font=("Segoe UI", 10, "bold"),
                 bg=Palette.SURFACE, fg=Palette.TEXT).pack(side="left", padx=8)
        version = getattr(tool, "version", "") or ("ok" if ok else "faltando")
        tk.Label(row, text=str(version)[:40], font=("Segoe UI", 8), bg=Palette.SURFACE,
                 fg=Palette.MUTED).pack(side="left")
        if not ok:
            tk.Label(row, text="(obrigatória)" if required else "(opcional)", font=("Segoe UI", 8),
                     bg=Palette.SURFACE, fg=Palette.FAINT).pack(side="left", padx=6)

    def _missing_required(self, env):
        # dependências faltando: obrigatórias + opcionais instaláveis (winget/pip)
        if env is None:
            return []
        tools = getattr(env, "tools", {}) or {}
        out = []
        for t in tools.values():
            if getattr(t, "ok", False):
                continue
            if getattr(t, "required", True):
                out.append(t)
            elif (getattr(t, "install_kind", "") or "") in ("winget", "pip"):
                out.append(t)
        return out

    def _tool_name(self, tool):
        key = getattr(tool, "key", "") or ""
        name_key = getattr(tool, "name_key", "") or ""
        return key or name_key or getattr(tool, "name", "") or "?"

    def _install_all_missing(self):
        missing = self._missing_required(self.env)
        if not missing:
            self._scan_dependencies()
            return
        for w in self.dep_actions.winfo_children():
            w.destroy()
        self.dep_status.configure(text="Instalando dependências…", fg=Palette.ACCENT_2)
        threading.Thread(target=self._install_worker, args=(missing,), daemon=True).start()

    def _install_worker(self, tools):
        cancel = lambda: self._cancel
        for tool in tools:
            self.after(0, self._dep_log, f"→ Instalando {self._tool_name(tool)}…")
            try:
                deps.install_tool(tool, emit=lambda msg, t=self._tool_name(tool): self.after(0, self._dep_log, msg), cancel=cancel)
                self.after(0, self._dep_log, f"✓ {self._tool_name(tool)} instalada.")
            except Exception as e:
                self.after(0, self._dep_log, f"✗ {self._tool_name(tool)}: {e}")
        # re-verificar
        self.after(0, self._scan_dependencies)

    def _dep_log(self, msg):
        try:
            self.dep_log.configure(state="normal")
            self.dep_log.insert("end", str(msg) + "\n")
            self.dep_log.see("end")
            self.dep_log.configure(state="disabled")
        except Exception:
            pass

    # ---------------- home (3 abas) ----------------
    def show_home(self):
        self._clear()
        self.configure(bg=Palette.BG)
        root = tk.Frame(self, bg=Palette.BG)
        root.pack(fill="both", expand=True)

        # header
        header = tk.Frame(root, bg=Palette.BG, padx=24, pady=14)
        header.pack(fill="x")
        left = tk.Frame(header, bg=Palette.BG)
        left.pack(side="left")
        try:
            logo = _asset("logo.png")
            if Image is not None and ImageTk is not None and os.path.exists(logo):
                im = Image.open(logo).convert("RGBA")
                im.thumbnail((34, 34))
                self._logo_img = ImageTk.PhotoImage(im)
                tk.Label(left, image=self._logo_img, bg=Palette.BG).pack(side="left", padx=(0, 10))
        except Exception:
            pass
        self._title_label(left, APP_NAME, size=18).pack(side="left")
        tk.Label(left, text=f"  {APP_VERSION}", font=("Segoe UI", 9), bg=Palette.BG,
                 fg=Palette.MUTED).pack(side="left", pady=(6, 0))

        self._credit_label(header, bg=Palette.BG).pack(side="right", pady=(4, 0))

        # barra de abas minimalista (3 abas)
        tabs = tk.Frame(root, bg=Palette.BG, padx=24)
        tabs.pack(fill="x")
        self._tab_buttons = {}
        self.content = tk.Frame(root, bg=Palette.BG, padx=24, pady=16)
        self.content.pack(fill="both", expand=True)

        self._add_tab(tabs, "search", "Busca específica", self._show_search)
        self._add_tab(tabs, "full", "Busca completa", self._show_full)
        self._add_tab(tabs, "settings", "Ajustes", self._show_settings)

        # rodapé
        footer = tk.Frame(root, bg=Palette.BG, padx=24, pady=8)
        footer.pack(fill="x", side="bottom")
        tk.Label(footer, text=f"{APP_VERSION} · build {APP_BUILD}", font=("Segoe UI", 8),
                 bg=Palette.BG, fg=Palette.FAINT).pack(side="left")
        self.ai_badge = tk.Label(footer, text="IA: nenhuma chave conectada", font=("Segoe UI", 8),
                                 bg=Palette.BG, fg=Palette.MUTED)
        self.ai_badge.pack(side="right")
        self._refresh_ai_badge()

        self._select_tab("search")

    def _add_tab(self, parent, key, label, command):
        btn = RoundedButton(parent, label, command=lambda k=key: self._select_tab(k),
                            width=200, height=40, font=("Segoe UI", 10, "bold"))
        btn.pack(side="left", padx=(0, 10), pady=(4, 10))
        self._tab_buttons[key] = btn

    def _select_tab(self, key):
        self._active_tab = key
        for k, btn in self._tab_buttons.items():
            try:
                btn._bg = Palette.ACCENT if k == key else Palette.SURFACE_2
                btn._fg = "#ffffff" if k == key else Palette.TEXT
                btn._draw(btn._bg)
            except Exception:
                pass
        cmd = {"search": self._show_search, "full": self._show_full, "settings": self._show_settings}[key]
        cmd()

    def _clear_content(self):
        for w in self.content.winfo_children():
            w.destroy()

    # ---------------- aba: busca específica ----------------
    def _show_search(self):
        self._clear_content()
        f = tk.Frame(self.content, bg=Palette.BG)
        f.pack(fill="both", expand=True)

        tk.Label(f, text="Busca específica", font=("Segoe UI", 16, "bold"), bg=Palette.BG,
                 fg=Palette.TEXT).pack(anchor="w")
        tk.Label(f, text="Digite o que procurar e baixe b-roll automaticamente.", font=("Segoe UI", 9),
                 bg=Palette.BG, fg=Palette.MUTED).pack(anchor="w", pady=(2, 12))

        card = tk.Frame(f, bg=Palette.SURFACE, padx=18, pady=16, highlightthickness=1,
                        highlightbackground=Palette.BORDER)
        card.pack(fill="x")

        self.q_entry = self._entry(card, "Ex.: cidade à noite, natureza, pessoas…")
        self.q_entry.pack(fill="x", pady=(0, 10))

        opts = tk.Frame(card, bg=Palette.SURFACE)
        opts.pack(fill="x", pady=(0, 10))
        tk.Label(opts, text="Quantidade", font=("Segoe UI", 9), bg=Palette.SURFACE, fg=Palette.MUTED).pack(side="left")
        self.qty_var = tk.StringVar(value="3")
        tk.Spinbox(opts, from_=1, to=20, textvariable=self.qty_var, width=5, bg=Palette.ENTRY_BG,
                   fg=Palette.TEXT, relief="flat", buttonbackground=Palette.SURFACE_2,
                   insertbackground=Palette.CURSOR).pack(side="left", padx=8)
        tk.Label(opts, text="Mídia", font=("Segoe UI", 9), bg=Palette.SURFACE, fg=Palette.MUTED).pack(side="left", padx=(12, 4))
        self.media_var = tk.StringVar(value="videos")
        ttk.Combobox(opts, textvariable=self.media_var, values=["videos", "imagens", "ambos"],
                     state="readonly", width=12).pack(side="left")

        out = tk.Frame(card, bg=Palette.SURFACE)
        out.pack(fill="x", pady=(0, 10))
        self.out_var = tk.StringVar(value=str(self.cfg.ensure_output()))
        self._entry(out, "Pasta de saída", var=self.out_var).pack(side="left", fill="x", expand=True)
        RoundedButton(out, "…", command=self._pick_output, width=44, height=34, font=("Segoe UI", 10)).pack(side="left", padx=6)

        self.search_btn = RoundedButton(card, "Buscar e baixar", command=self._run_search, primary=True, height=42)
        self.search_btn.pack(fill="x")

        self._log_box(f)

    def _run_search(self):
        term = (self.q_entry.get() or "").strip()
        if not term:
            messagebox.showwarning("Atenção", "Digite o que deseja buscar.")
            return
        try:
            qty = max(1, int(self.qty_var.get() or "3"))
        except Exception:
            qty = 3
        folder = self.out_var.get() or str(self.cfg.ensure_output())
        media_mode = self.media_var.get()
        self._cancel = False
        self._set_busy(self.search_btn, True, "Buscando…")
        threading.Thread(target=self._search_worker, args=(term, qty, folder, media_mode), daemon=True).start()

    def _search_worker(self, term, qty, folder, media_mode):
        os.makedirs(folder, exist_ok=True)
        settings = self._media_settings()
        rep = self._reporter()
        try:
            self._log_line(f"Buscando: {term}")
            if media_mode in ("videos", "ambos"):
                media.download_videos(term, folder, qty, settings, rep)
            if media_mode in ("imagens", "ambos"):
                media.download_images(term, folder, qty, rep)
            self._log_line("Concluído.")
        except media.DownloadCancelled:
            self._log_line("Cancelado.")
        except Exception as e:
            self._log_line(f"Erro: {e}")
        finally:
            self.after(0, self._set_busy, self.search_btn, False, "Buscar e baixar")

    # ---------------- aba: busca completa ----------------
    def _show_full(self):
        self._clear_content()
        f = tk.Frame(self.content, bg=Palette.BG)
        f.pack(fill="both", expand=True)

        tk.Label(f, text="Busca completa", font=("Segoe UI", 16, "bold"), bg=Palette.BG,
                 fg=Palette.TEXT).pack(anchor="w")
        tk.Label(f, text="Cole um roteiro/texto; a IA conectada identifica os itens e baixa o b-roll.",
                 font=("Segoe UI", 9), bg=Palette.BG, fg=Palette.MUTED).pack(anchor="w", pady=(2, 12))

        card = tk.Frame(f, bg=Palette.SURFACE, padx=18, pady=16, highlightthickness=1,
                        highlightbackground=Palette.BORDER)
        card.pack(fill="x")
        self.script_text = tk.Text(card, height=8, bg=Palette.ENTRY_BG, fg=Palette.TEXT, relief="flat", bd=0,
                                   insertbackground=Palette.CURSOR, wrap="word", font=("Segoe UI", 10),
                                   highlightthickness=1, highlightbackground=Palette.BORDER, padx=10, pady=8)
        self.script_text.pack(fill="x", pady=(0, 10))

        out = tk.Frame(card, bg=Palette.SURFACE)
        out.pack(fill="x", pady=(0, 10))
        self.full_out_var = tk.StringVar(value=str(self.cfg.ensure_output()))
        self._entry(out, "Pasta de saída", var=self.full_out_var).pack(side="left", fill="x", expand=True)
        RoundedButton(out, "…", command=lambda: self._pick_output_var(self.full_out_var),
                      width=44, height=34, font=("Segoe UI", 10)).pack(side="left", padx=6)

        self.full_btn = RoundedButton(card, "Processar com IA", command=self._run_full, primary=True, height=42)
        self.full_btn.pack(fill="x")

        self._log_box(f)

    def _run_full(self):
        text = self.script_text.get("1.0", "end").strip()
        if not text:
            messagebox.showwarning("Atenção", "Cole um roteiro ou texto.")
            return
        session = self.cfg.ai_session()
        if not session:
            messagebox.showwarning("Atenção", "Conecte uma chave de API de IA na aba Ajustes.")
            self._select_tab("settings")
            return
        folder = self.full_out_var.get() or str(self.cfg.ensure_output())
        self._cancel = False
        self._set_busy(self.full_btn, True, "Processando…")
        threading.Thread(target=self._full_worker, args=(text, folder, session), daemon=True).start()

    def _full_worker(self, text, folder, session):
        os.makedirs(folder, exist_ok=True)
        settings = self._media_settings()
        rep = self._reporter()
        try:
            blocks = media_script_split(text)
            self._log_line("Identificando itens com a IA…")
            items = None
            try:
                from ..core import script as script_mod
                items = script_mod.extract_items(session, blocks, "same", rep)
            except Exception as e:
                self._log_line(f"IA: {e}; usando extração simples.")
                items = None
            if not items:
                items = [{"tipo": "video", "termo": b[:60], "trecho": b[:80], "imgs": 0, "vids": 0} for b in blocks[:8]]
            self._log_line(f"{len(items)} itens encontrados. Baixando…")
            try:
                from ..core import script as script_mod
                script_mod.download_items(items, folder, "auto", 2, settings, rep)
            except Exception as e:
                self._log_line(f"Erro no download: {e}")
            self._log_line("Concluído.")
        except Exception as e:
            self._log_line(f"Erro: {e}")
        finally:
            self.after(0, self._set_busy, self.full_btn, False, "Processar com IA")

    # ---------------- aba: ajustes ----------------
    def _show_settings(self):
        self._clear_content()
        outer = ScrollFrame(self.content, bg=Palette.BG)
        outer.pack(fill="both", expand=True)
        f = outer.inner

        tk.Label(f, text="Ajustes", font=("Segoe UI", 16, "bold"), bg=Palette.BG,
                 fg=Palette.TEXT).pack(anchor="w", padx=2)
        tk.Label(f, text="Conecte sua chave de IA. Provedor e modelo são identificados automaticamente.",
                 font=("Segoe UI", 9), bg=Palette.BG, fg=Palette.MUTED).pack(anchor="w", padx=2, pady=(2, 12))

        # --- cartão IA ---
        card = tk.Frame(f, bg=Palette.SURFACE, padx=18, pady=16, highlightthickness=1,
                        highlightbackground=Palette.BORDER)
        card.pack(fill="x", padx=2, pady=(0, 12))

        tk.Label(card, text="Chave de API da sua IA", font=("Segoe UI", 11, "bold"),
                 bg=Palette.SURFACE, fg=Palette.TEXT).pack(anchor="w")
        tk.Label(card, text="Cole a chave — o app detecta provedor e modelo e conecta ao motor de busca.",
                 font=("Segoe UI", 8), bg=Palette.SURFACE, fg=Palette.MUTED).pack(anchor="w", pady=(0, 8))

        self.key_var = tk.StringVar()
        stored = ""
        try:
            stored = self.cfg.api_key or ""
        except Exception:
            stored = ""
        self.key_var.set(stored)
        key_row = tk.Frame(card, bg=Palette.SURFACE)
        key_row.pack(fill="x")
        self.key_entry = self._entry(key_row, "sk-… ou AIza…", var=self.key_var, show="•")
        self.key_entry.pack(side="left", fill="x", expand=True)
        self.key_var.trace_add("write", lambda *a: self._schedule_autodetect())
        RoundedButton(key_row, "Detectar", command=self._autodetect, width=110, height=36,
                      font=("Segoe UI", 9, "bold")).pack(side="left", padx=6)

        # badge de provedor + modelo com ícone oficial
        self.ai_badge_card = tk.Frame(card, bg=Palette.SURFACE_2, padx=12, pady=10, highlightthickness=1,
                                      highlightbackground=Palette.BORDER)
        self.ai_badge_card.pack(fill="x", pady=(12, 8))
        self.ai_icon_lbl = tk.Label(self.ai_badge_card, bg=Palette.SURFACE_2)
        self.ai_icon_lbl.pack(side="left", padx=(0, 10))
        info_col = tk.Frame(self.ai_badge_card, bg=Palette.SURFACE_2)
        info_col.pack(side="left", fill="x", expand=True)
        self.ai_provider_lbl = tk.Label(info_col, text="Provedor: —", font=("Segoe UI", 10, "bold"),
                                        bg=Palette.SURFACE_2, fg=Palette.TEXT)
        self.ai_provider_lbl.pack(anchor="w")
        self.ai_model_lbl = tk.Label(info_col, text="Modelo: —", font=("Segoe UI", 9),
                                     bg=Palette.SURFACE_2, fg=Palette.MUTED)
        self.ai_model_lbl.pack(anchor="w")
        self.ai_status_lbl = tk.Label(self.ai_badge_card, text="", font=("Segoe UI", 8),
                                      bg=Palette.SURFACE_2, fg=Palette.MUTED, justify="right")
        self.ai_status_lbl.pack(side="right")

        self.test_btn = RoundedButton(card, "Testar conexão", command=self._test_connection, width=150, height=38,
                                      font=("Segoe UI", 10, "bold"))
        self.test_btn.pack(anchor="w", pady=(4, 0))

        # restaurar estado atual
        self._show_current_ai()

        # --- cartão saída ---
        card2 = tk.Frame(f, bg=Palette.SURFACE, padx=18, pady=16, highlightthickness=1,
                         highlightbackground=Palette.BORDER)
        card2.pack(fill="x", padx=2, pady=(0, 12))
        tk.Label(card2, text="Pasta de saída padrão", font=("Segoe UI", 11, "bold"),
                 bg=Palette.SURFACE, fg=Palette.TEXT).pack(anchor="w", pady=(0, 6))
        out = tk.Frame(card2, bg=Palette.SURFACE)
        out.pack(fill="x")
        self.set_out_var = tk.StringVar(value=str(self.cfg.output_dir))
        self._entry(out, "Pasta", var=self.set_out_var).pack(side="left", fill="x", expand=True)
        RoundedButton(out, "Selecionar…", command=lambda: self._pick_output_var(self.set_out_var, save=True),
                      width=120, height=34, font=("Segoe UI", 9)).pack(side="left", padx=6)

        # --- créditos destacados ---
        credit_card = tk.Frame(f, bg=Palette.ACCENT_SOFT, padx=16, pady=12, highlightthickness=1,
                               highlightbackground=Palette.ACCENT)
        credit_card.pack(fill="x", padx=2, pady=(4, 4))
        tk.Label(credit_card, text=APP_NAME, font=("Segoe UI", 11, "bold"),
                 bg=Palette.ACCENT_SOFT, fg=Palette.TEXT).pack(anchor="w")
        self._credit_label(credit_card, bg=Palette.ACCENT_SOFT, size=12).pack(anchor="w", pady=(2, 0))
        try:
            tk.Label(credit_card, text=CHANNEL_URL, font=("Segoe UI", 8), bg=Palette.ACCENT_SOFT,
                     fg=Palette.ACCENT_2, cursor="hand2").pack(anchor="w")
        except Exception:
            pass
        tk.Label(credit_card, text=f"{APP_VERSION} · build {APP_BUILD}", font=("Segoe UI", 8),
                 bg=Palette.ACCENT_SOFT, fg=Palette.MUTED).pack(anchor="w", pady=(4, 0))

    # --- AI detection ---
    def _schedule_autodetect(self):
        if getattr(self, "_auto_after", None):
            try:
                self.after_cancel(self._auto_after)
            except Exception:
                pass
        self._auto_after = self.after(700, self._autodetect)

    def _autodetect(self):
        key = (self.key_var.get() or "").strip()
        if not key:
            self._set_ai_status("—")
            return
        self.ai_status_lbl.configure(text="detectando…", fg=Palette.ACCENT_2)
        threading.Thread(target=self._autodetect_worker, args=(key,), daemon=True).start()

    def _autodetect_worker(self, key):
        try:
            result = ai.detect_session(key)
        except Exception as e:
            result = None
            self.after(0, self._set_ai_status, f"falha: {e}")
        self.after(0, self._on_autodetect, key, result)

    def _on_autodetect(self, key, result):
        if not result:
            self.ai_provider_lbl.configure(text="Provedor: não identificado", fg=Palette.RISK)
            self.ai_model_lbl.configure(text="Modelo: —")
            self.ai_status_lbl.configure(text="chave não reconhecida", fg=Palette.RISK)
            return
        provider = result["provider"]
        model = result.get("model") or ""
        # persistir + conectar ao motor de busca
        try:
            self.cfg.api_key = key
            self.cfg.set("ai.provider", provider, save=False)
            self.cfg.set("ai.model", model, save=True)
        except Exception:
            pass
        self._set_ai_card(provider, model, result.get("label"), result.get("verified"))
        self._refresh_ai_badge()
        n = len(result.get("models") or [])
        extra = f" · {n} modelos ao vivo" if n else ""
        self._set_ai_status(("conectado" if result.get("verified") else "detectado") + extra)

    def _set_ai_status(self, text):
        try:
            self.ai_status_lbl.configure(text=text)
        except Exception:
            pass

    def _set_ai_card(self, provider, model, label=None, verified=False):
        label = label or ai.provider_label(provider)
        try:
            self.ai_provider_lbl.configure(text=f"Provedor: {label}", fg=Palette.TEXT)
            self.ai_model_lbl.configure(text=f"Modelo: {model or '—'}")
        except Exception:
            pass
        self._set_provider_icon(provider)

    def _set_provider_icon(self, provider):
        img = self._provider_icon(provider)
        try:
            self.ai_icon_lbl.configure(image=img)
            self.ai_icon_lbl.image = img
        except Exception:
            pass

    def _provider_icon(self, provider):
        provider = (provider or "").strip().lower()
        if provider in self._ai_icons:
            return self._ai_icons[provider]
        img = None
        try:
            if Image is not None and ImageTk is not None:
                rel = PROVIDER_ICON_FILES.get(provider)
                if rel:
                    path = _asset(rel)
                    if os.path.exists(path):
                        im = Image.open(path).convert("RGBA").resize((36, 36))
                        img = ImageTk.PhotoImage(im)
        except Exception:
            img = None
        if img is not None:
            self._ai_icons[provider] = img
        return img

    def _show_current_ai(self):
        try:
            provider = self.cfg.provider
            model = self.cfg.model
            key = self.cfg.api_key
        except Exception:
            provider, model, key = "", "", ""
        if key and provider:
            self._set_ai_card(provider, model, verified=bool(model))
            self._set_ai_status("conectado" if model else "detectado")
        else:
            self.ai_provider_lbl.configure(text="Provedor: —")
            self.ai_model_lbl.configure(text="Modelo: —")

    def _test_connection(self):
        key = (self.key_var.get() or "").strip() if hasattr(self, "key_var") else ""
        if not key:
            try:
                key = self.cfg.api_key or ""
            except Exception:
                key = ""
        if not key:
            messagebox.showwarning("Atenção", "Cole uma chave de API.")
            return
        self._set_ai_status("testando…")
        try:
            self.test_btn.set_text("Testando…")
        except Exception:
            pass
        threading.Thread(target=self._test_worker, args=(key,), daemon=True).start()

    def _test_worker(self, key):
        session = None
        try:
            session = ai.detect_session(key) or None
            if not session:
                # fallback: usar o que já foi detectado
                provider = self.cfg.provider
                model = self.cfg.model
                if provider and model:
                    session = {"provider": provider, "key": key, "model": model}
            if session:
                ok, msg = ai.safe_test_connection(session)
            else:
                ok, msg = False, "Não foi possível identificar provedor/modelo."
        except Exception as e:  # nunca crashar
            ok, msg = False, f"{type(e).__name__}: {e}"
            session = session or None
        self.after(0, self._on_test_done, ok, msg, session)

    def _on_test_done(self, ok, msg, session):
        try:
            self.test_btn.set_text("Testar conexão")
        except Exception:
            pass
        if ok and session:
            try:
                self.cfg.set("ai.provider", session["provider"], save=False)
                self.cfg.set("ai.model", session.get("model") or "", save=True)
            except Exception:
                pass
            self._set_ai_card(session["provider"], session.get("model") or "", verified=True)
            self._set_ai_status("conexão OK")
            self._refresh_ai_badge()
            messagebox.showinfo("Conexão OK", f"Provedor: {ai.provider_label(session['provider'])}\n"
                                              f"Modelo: {session.get('model')}\nResposta: {msg[:120]}")
        else:
            self._set_ai_status("falhou")
            messagebox.showerror("Falha na conexão", str(msg)[:500])

    def _refresh_ai_badge(self):
        try:
            session = self.cfg.ai_session()
        except Exception:
            session = None
        if session:
            label = ai.provider_label(session["provider"])
            self.ai_badge.configure(text=f"IA: {label} · {session['model']}", fg=Palette.SUCCESS)
        else:
            self.ai_badge.configure(text="IA: nenhuma chave conectada", fg=Palette.MUTED)

    # ---------------- helpers ----------------
    def _title_label(self, parent, text, size=18):
        return tk.Label(parent, text=text, font=("Segoe UI", size, "bold"), bg=_surface_of(parent), fg=Palette.TEXT)

    def _credit_label(self, parent, bg=None, size=9):
        bg = bg or _surface_of(parent)
        return tk.Label(parent, text=f"♥  {CREDIT}", font=("Segoe UI", size, "bold"),
                        bg=bg, fg=Palette.ACCENT_2, cursor="hand2")

    def _entry(self, parent, placeholder="", var=None, show=None):
        own = var is None
        var = var or tk.StringVar()
        e = tk.Entry(parent, textvariable=var, font=("Segoe UI", 10), bg=Palette.ENTRY_BG, fg=Palette.TEXT,
                     insertbackground=Palette.CURSOR, relief="flat", bd=0, highlightthickness=1,
                     highlightbackground=Palette.BORDER, highlightcolor=Palette.ACCENT, show=show)
        # placeholder puramente informativo (não toca no valor real)
        if placeholder and not var.get():
            e.configure(fg=Palette.FAINT)
        return e

    def _log_box(self, parent):
        card = tk.Frame(parent, bg=Palette.BG, pady=12)
        card.pack(fill="both", expand=True)
        self.log = tk.Text(card, bg=Palette.ENTRY_BG, fg=Palette.MUTED, relief="flat", bd=0,
                           font=("Consolas", 9), wrap="word", highlightthickness=1,
                           highlightbackground=Palette.BORDER, padx=10, pady=8)
        self.log.pack(fill="both", expand=True)
        self.log.configure(state="disabled")

    def _log_line(self, msg):
        def _do():
            try:
                self.log.configure(state="normal")
                self.log.insert("end", str(msg) + "\n")
                self.log.see("end")
                self.log.configure(state="disabled")
            except Exception:
                pass
        try:
            self.after(0, _do)
        except Exception:
            _do()

    def _set_busy(self, btn, busy, label=None):
        try:
            if label is not None:
                btn.set_text(label)
        except Exception:
            pass

    def _reporter(self):
        def emit(event):
            try:
                etype = event.get("type")
                if etype == "log":
                    self._log_line(str(event.get("text") or ""))
                elif etype == "stage":
                    self._log_line(str(event.get("text") or event.get("key") or ""))
                elif etype == "stage_raw":
                    self._log_line(str(event.get("text") or ""))
                elif etype == "item":
                    item = event.get("item") or {}
                    self._log_line("• " + str(item.get("termo") or item.get("title") or item.get("name") or "item"))
                # progress silencioso
            except Exception:
                pass

        return media.Reporter(emit=emit, t=lambda k: k, cancel=lambda: self._cancel)

    def _media_settings(self):
        ms = media.MediaSettings()
        try:
            ms.height = int(self.cfg.get("video_height", 1080) or 1080)
        except Exception:
            ms.height = 1080
        try:
            ms.duration = int(self.cfg.get("video_duration", 600) or 600)
        except Exception:
            ms.duration = 600
        try:
            env = self.env
            ms.ffmpeg = getattr(env, "ffmpeg_path", "") or ""
        except Exception:
            ms.ffmpeg = ""
        try:
            js = getattr(self.env, "js_runtimes", None)
            ms.js_runtimes = js() if callable(js) else js
        except Exception:
            ms.js_runtimes = None
        return ms

    def _pick_output(self):
        self._pick_output_var(self.out_var)

    def _pick_output_var(self, var, save=False):
        folder = filedialog.askdirectory(title="Selecionar pasta de saída")
        if folder:
            var.set(folder)
            if save:
                try:
                    self.cfg.set("output_dir", folder)
                except Exception:
                    pass

    def _on_close(self):
        self._cancel = True
        try:
            self.destroy()
        except Exception:
            pass


def media_script_split(text: str) -> list[str]:
    try:
        from ..core import script as script_mod
        blocks = script_mod.split_script(text)
        if blocks:
            return blocks
    except Exception:
        pass
    # fallback simples por parágrafos/frases
    parts = [p.strip() for p in text.replace("\r", "").split("\n") if p.strip()]
    return parts or [text]


def main():
    app = BrollApp()
    app.mainloop()
    return 0
