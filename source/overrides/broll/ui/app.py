# -*- coding: utf-8 -*-
"""Dark Glassmorphism — interface premium, rica e interativa.

3 abas: Busca específica, Busca completa, Ajustes.
Primeira tela: verificação de dependências (instala por ali mesmo; senão vai direto pra home).

Nota: Tkinter não suporta CSS `backdrop-filter`. Aplicamos acrílico/blur real do Windows
(`SetWindowCompositionAttribute`/Mica) + superfícies translúcidas + bordas finas + glow + arredondamento.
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


def _surface_of(widget, default=None):
    try:
        return widget.cget("bg")
    except Exception:
        return default or Palette.BG


def _blend(hex1: str, hex2: str, t: float) -> str:
    def _c(h, i):
        h = h.lstrip("#")
        return int(h[i:i + 2], 16)
    try:
        r = int(_c(hex1, 0) + (_c(hex2, 0) - _c(hex1, 0)) * t)
        g = int(_c(hex1, 2) + (_c(hex2, 2) - _c(hex1, 2)) * t)
        b = int(_c(hex1, 4) + (_c(hex2, 4) - _c(hex1, 4)) * t)
        return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        return hex1


def apply_window_blur(root: tk.Tk) -> None:
    """Blur real do SO (acrílico no Win11 + fallback Mica + dark titlebar)."""
    try:
        hwnd = winutil.hwnd_of(root)
    except Exception:
        hwnd = None
    try:
        winutil.set_dark_titlebar(root)
    except Exception:
        pass
    try:
        winutil.set_titlebar_color(root, Palette.BG)
    except Exception:
        pass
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

        accent = ACCENTPOLICY(4, 0, 0xCC080A10, 0)  # ACCENT_ENABLE_ACRYLICBLURBEHIND
        data = WINCOMPATTRDATA(19, ctypes.pointer(accent), ctypes.sizeof(accent))
        ctypes.windll.user32.SetWindowCompositionAttribute(ctypes.wintypes.HWND(hwnd), ctypes.byref(data))
    except Exception:
        try:
            import ctypes
            import ctypes.wintypes
            val = ctypes.c_int(3)  # DWMSBT_TRANSIENTWINDOW
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.wintypes.HWND(hwnd), 38, ctypes.byref(val), ctypes.sizeof(val))
        except Exception:
            pass


class GlassCard(tk.Frame):
    """Cartão de vidro: fundo translúcido, borda fina, cantos arredondados (via highlight)."""

    def __init__(self, parent, *, accent=False, padx=18, pady=16, **kw):
        bg = Palette.GLASS_2 if accent else Palette.GLASS
        border = Palette.ACCENT if accent else Palette.BORDER
        super().__init__(parent, bg=bg, padx=padx, pady=pady,
                         highlightthickness=1, highlightbackground=border, highlightcolor=border,
                         bd=0, relief="flat", **kw)


class RoundedButton(tk.Canvas):
    """Botão: cantos arredondados, hover, gradiente (primary) ou vidro, glow."""

    def __init__(self, parent, text, command=None, *, primary=False, width=None, height=42,
                 font=("Segoe UI", 10, "bold"), radius=12, icon=None):
        super().__init__(parent, highlightthickness=0, bd=0, bg=_surface_of(parent), height=height)
        self.text = text
        self.command = command
        self.primary = primary
        self.radius = radius
        self.font = font
        self.icon = icon
        if primary:
            self._bg = Palette.ACCENT
            self._bg2 = _blend(Palette.ACCENT, Palette.ACCENT_2, 0.6)
            self._fg = "#FFFFFF"
            self._hover = _blend(Palette.ACCENT, "#FFFFFF", 0.15)
        else:
            self._bg = Palette.GLASS_2
            self._bg2 = Palette.GLASS
            self._fg = Palette.TEXT
            self._hover = Palette.SURFACE_2
        self._fixed_w = width
        if width:
            self.configure(width=width)
        self.bind("<Enter>", lambda e: self._draw(self._hover, hover=True))
        self.bind("<Leave>", lambda e: self._draw(self._bg))
        self.bind("<Button-1>", self._click)
        self.bind("<Configure>", lambda e: self._draw(self._bg))
        self._draw(self._bg)

    def _click(self, _e):
        if self.command:
            try:
                self.command()
            except Exception as exc:
                messagebox.showerror("Erro", str(exc))

    def _draw(self, fill, hover=False):
        self.delete("all")
        w = self.winfo_width() or self._fixed_w or 140
        h = self.winfo_height() or int(self.cget("height") or 42)
        r = self.radius
        border = Palette.ACCENT_2 if hover else (Palette.ACCENT if self.primary else Palette.BORDER)
        pts = [r, 0, w - r, 0, w, 0, w, r, w, h - r, w, h, w - r, h, r, h, 0, h, 0, h - r, 0, r, 0, 0]
        # "gradiente": duas passadas levemente deslocadas
        self.create_polygon(pts, smooth=True, fill=self._bg2, outline=border, width=1)
        pts_in = [r + 1, 1, w - r - 1, 1, w - 1, 1, w - 1, r + 1, w - 1, h - 1, w - r - 1, h - 1, r + 1, h - 1, 1, h - 1, 1, r + 1, 1, 1]
        self.create_polygon(pts_in, smooth=True, fill=fill, outline="")
        text = (("✦  " if self.primary else "") + self.text)
        self.create_text(w / 2, h / 2, text=text, fill=self._fg, font=self.font)

    def set_text(self, text):
        self.text = text
        self._draw(self._bg)


class ScrollFrame(tk.Frame):
    def __init__(self, parent, bg=Palette.BG):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scroll = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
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


class Toggle(tk.Frame):
    """Switch interativo."""

    def __init__(self, parent, text, var, bg=Palette.GLASS):
        super().__init__(parent, bg=bg)
        self.var = var
        self.track = tk.Canvas(self, width=42, height=22, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.track.pack(side="left")
        self.track.bind("<Button-1>", self._toggle)
        tk.Label(self, text=text, font=("Segoe UI", 10), bg=bg, fg=Palette.TEXT).pack(side="left", padx=8)
        self._draw()
        try:
            var.trace_add("write", lambda *a: self._draw())
        except Exception:
            pass

    def _toggle(self, _e):
        self.var.set(not bool(self.var.get()))
        self._draw()

    def _draw(self):
        self.track.delete("all")
        on = bool(self.var.get())
        color = Palette.ACCENT if on else Palette.BORDER
        self.track.create_oval(1, 1, 21, 21, fill=Palette.TEXT if on else Palette.MUTED, outline=color, width=1)
        self.track.create_oval(20, 1, 41, 21, fill=Palette.TEXT if on else Palette.MUTED, outline=color, width=1)
        self.track.create_rectangle(11, 1, 31, 21, fill=Palette.TEXT if on else Palette.MUTED, outline="")
        knob_x = 22 if on else 2
        # redesenhar track + knob
        self.track.delete("all")
        self.track.create_oval(1, 1, 41, 21, fill=color, outline="")
        self.track.create_oval(knob_x, 2, knob_x + 18, 20, fill="#FFFFFF", outline="")


class Tooltip:
    """Tooltip leve em dark glass."""

    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip = None
        try:
            widget.bind("<Enter>", self._show)
            widget.bind("<Leave>", self._hide)
            widget.bind("<ButtonPress>", self._hide)
        except Exception:
            pass

    def _show(self, _e=None):
        if self.tip or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            self.tip = tk.Toplevel(self.widget)
            self.tip.wm_overrideredirect(True)
            self.tip.wm_geometry(f"+{x}+{y}")
            self.tip.attributes("-topmost", True)
            lbl = tk.Label(self.tip, text=self.text, font=("Segoe UI", 8), bg=Palette.ENTRY_BG,
                           fg=Palette.TEXT, relief="flat", bd=0, padx=8, pady=4, justify="left", wraplength=320,
                           highlightthickness=1, highlightbackground=Palette.BORDER)
            lbl.pack()
        except Exception:
            self.tip = None

    def _hide(self, _e=None):
        try:
            if self.tip:
                self.tip.destroy()
        except Exception:
            pass
        self.tip = None


def tip(widget, text):
    try:
        Tooltip(widget, text)
    except Exception:
        pass
    return widget


def help_text(parent, text, bg=None, pady=2):
    lbl = tk.Label(parent, text=text, font=("Segoe UI", 8), bg=bg or _surface_of(parent), fg=Palette.FAINT, justify="left", wraplength=700)
    lbl.pack(anchor="w", pady=(0, pady))
    return lbl


class BrollApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg = config.Config()
        self.env = None
        self._cancel = False
        self._ai_icons: dict[str, object] = {}
        self._active_tab = "search"

        self.theme = Theme(self)
        self.title(APP_TITLE)
        self.geometry("1240x820")
        self.minsize(960, 660)
        self.configure(bg=Palette.BG)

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
            try:
                self.show_home()
            except Exception:
                pass

    # ---- infra ----
    def _setup_icon(self):
        icon = _asset("icon.ico")
        if os.path.exists(icon):
            self.iconbitmap(icon)

    def _apply_dark(self):
        try:
            style = ttk.Style(self)
            style.theme_use("clam")
            style.configure("TNotebook", background=Palette.BG, borderwidth=0)
            style.configure("TNotebook.Tab", background=Palette.GLASS, foreground=Palette.MUTED, padding=(18, 8), borderwidth=0)
            style.map("TNotebook.Tab", background=[("selected", Palette.ACCENT)], foreground=[("selected", "#FFFFFF")])
            style.configure("Vertical.TScrollbar", background=Palette.GLASS_2, troughcolor=Palette.BG, borderwidth=0, arrowcolor=Palette.MUTED)
            style.configure("TProgressbar", background=Palette.ACCENT, troughcolor=Palette.GLASS_2, borderwidth=0)
            style.configure("TCombobox", fieldbackground=Palette.ENTRY_BG, background=Palette.GLASS_2, foreground=Palette.TEXT, arrowcolor=Palette.MUTED, borderwidth=0)
            self.option_add("*TCombobox*Listbox.background", Palette.ENTRY_BG)
            self.option_add("*TCombobox*Listbox.foreground", Palette.TEXT)
            self.option_add("*TCombobox*Listbox.selectBackground", Palette.ACCENT)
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

    def _title(self, parent, text, size=18, bg=None):
        return tk.Label(parent, text=text, font=("Segoe UI", size, "bold"), bg=bg or _surface_of(parent), fg=Palette.TEXT)

    def _muted(self, parent, text, size=9, bg=None):
        return tk.Label(parent, text=text, font=("Segoe UI", size), bg=bg or _surface_of(parent), fg=Palette.MUTED, justify="left")

    def _credit_label(self, parent, bg=None, size=10):
        bg = bg or _surface_of(parent)
        return tk.Label(parent, text=f"♥  {CREDIT}", font=("Segoe UI", size, "bold"), bg=bg, fg=Palette.ACCENT_2, cursor="hand2")

    def _entry(self, parent, placeholder="", var=None, show=None, width=None):
        var = var or tk.StringVar()
        kw = {}
        if width:
            kw["width"] = width
        e = tk.Entry(parent, textvariable=var, font=("Segoe UI", 10), bg=Palette.ENTRY_BG, fg=Palette.TEXT,
                     insertbackground=Palette.CURSOR, relief="flat", bd=0, highlightthickness=1,
                     highlightbackground=Palette.BORDER, highlightcolor=Palette.ACCENT, show=show, **kw)
        return e

    # ---- tela 1: dependências ----
    def show_dependencies(self):
        self._clear()
        self.configure(bg=Palette.BG)
        wrap = tk.Frame(self, bg=Palette.BG)
        wrap.place(relx=0.5, rely=0.5, anchor="center")
        card = GlassCard(wrap, padx=46, pady=42, accent=True)
        card.pack()
        self._title(card, "Verificando dependências", bg=Palette.GLASS_2).pack(anchor="w")
        self.dep_status = tk.Label(card, text="Analisando o ambiente…", font=("Segoe UI", 10),
                                   bg=Palette.GLASS_2, fg=Palette.MUTED, justify="left", wraplength=460)
        self.dep_status.pack(anchor="w", pady=(8, 14))
        self.dep_list = tk.Frame(card, bg=Palette.GLASS_2)
        self.dep_list.pack(fill="x")
        self.dep_bar = ttk.Progressbar(card, mode="indeterminate", length=400, style="TProgressbar")
        self.dep_bar.pack(fill="x", pady=(14, 0))
        try:
            self.dep_bar.start(12)
        except Exception:
            pass
        self.dep_actions = tk.Frame(card, bg=Palette.GLASS_2)
        self.dep_actions.pack(fill="x", pady=(16, 0))
        self.dep_log = tk.Text(card, height=6, width=60, bg=Palette.ENTRY_BG, fg=Palette.MUTED, relief="flat", bd=0,
                               font=("Consolas", 9), wrap="word", highlightthickness=1, highlightbackground=Palette.BORDER)
        self.dep_log.pack(fill="x", pady=(14, 0))
        self.dep_log.configure(state="disabled")
        foot = tk.Frame(card, bg=Palette.GLASS_2)
        foot.pack(fill="x", pady=(18, 0))
        tk.Label(foot, text=f"{APP_VERSION} · build {APP_BUILD}", font=("Segoe UI", 8), bg=Palette.GLASS_2, fg=Palette.FAINT).pack(side="left")
        self._credit_label(foot, bg=Palette.GLASS_2).pack(side="right")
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
        self.dep_status.configure(text=f"Faltam {len(missing)} dependência(s): {names}.\nInstale pelo botão abaixo para continuar.", fg=Palette.WARN)
        RoundedButton(self.dep_actions, "Instalar tudo", command=self._install_all_missing, primary=True, width=160, height=40).pack(side="left")
        RoundedButton(self.dep_actions, "Verificar novamente", command=self._scan_dependencies, width=180, height=40).pack(side="left", padx=8)

    def _render_dep_row(self, tool):
        row = tk.Frame(self.dep_list, bg=Palette.GLASS_2)
        row.pack(fill="x", pady=2)
        ok = bool(getattr(tool, "ok", False))
        required = bool(getattr(tool, "required", True))
        dot = Palette.SUCCESS if ok else (Palette.RISK if required else Palette.WARN)
        tk.Label(row, text="●", font=("Segoe UI", 10), bg=Palette.GLASS_2, fg=dot).pack(side="left")
        tk.Label(row, text=self._tool_name(tool), font=("Segoe UI", 10, "bold"), bg=Palette.GLASS_2, fg=Palette.TEXT).pack(side="left", padx=8)
        version = getattr(tool, "version", "") or ("ok" if ok else "faltando")
        tk.Label(row, text=str(version)[:40], font=("Segoe UI", 8), bg=Palette.GLASS_2, fg=Palette.MUTED).pack(side="left")
        if not ok:
            tk.Label(row, text="(obrigatória)" if required else "(opcional)", font=("Segoe UI", 8), bg=Palette.GLASS_2, fg=Palette.FAINT).pack(side="left", padx=6)

    def _missing_required(self, env):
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
        return getattr(tool, "key", "") or getattr(tool, "name_key", "") or getattr(tool, "name", "") or "?"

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
                deps.install_tool(tool, emit=lambda msg: self.after(0, self._dep_log, msg), cancel=cancel)
                self.after(0, self._dep_log, f"✓ {self._tool_name(tool)} instalada.")
            except Exception as e:
                self.after(0, self._dep_log, f"✗ {self._tool_name(tool)}: {e}")
        self.after(0, self._scan_dependencies)

    def _dep_log(self, msg):
        try:
            self.dep_log.configure(state="normal")
            self.dep_log.insert("end", str(msg) + "\n")
            self.dep_log.see("end")
            self.dep_log.configure(state="disabled")
        except Exception:
            pass

    # ---- home ----
    def show_home(self):
        self._clear()
        self.configure(bg=Palette.BG)
        root = tk.Frame(self, bg=Palette.BG)
        root.pack(fill="both", expand=True)

        header = tk.Frame(root, bg=Palette.BG, padx=24, pady=14)
        header.pack(fill="x")
        left = tk.Frame(header, bg=Palette.BG)
        left.pack(side="left")
        try:
            logo = _asset("logo.png")
            if Image is not None and ImageTk is not None and os.path.exists(logo):
                im = Image.open(logo).convert("RGBA")
                im.thumbnail((36, 36))
                self._logo_img = ImageTk.PhotoImage(im)
                tk.Label(left, image=self._logo_img, bg=Palette.BG).pack(side="left", padx=(0, 10))
        except Exception:
            pass
        self._title(left, APP_NAME, size=18, bg=Palette.BG).pack(side="left")
        tk.Label(left, text=f"  {APP_VERSION}", font=("Segoe UI", 9), bg=Palette.BG, fg=Palette.MUTED).pack(side="left", pady=(6, 0))
        self._credit_label(header, bg=Palette.BG, size=11).pack(side="right", pady=(4, 0))

        tabs = tk.Frame(root, bg=Palette.BG, padx=24)
        tabs.pack(fill="x")
        self._tab_buttons = {}
        self.content = tk.Frame(root, bg=Palette.BG, padx=24, pady=16)
        self.content.pack(fill="both", expand=True)
        self._add_tab(tabs, "search", "Busca específica")
        self._add_tab(tabs, "full", "Busca completa")
        self._add_tab(tabs, "settings", "Ajustes")

        footer = tk.Frame(root, bg=Palette.BG, padx=24, pady=8)
        footer.pack(fill="x", side="bottom")
        tk.Label(footer, text=f"{APP_VERSION} · build {APP_BUILD}", font=("Segoe UI", 8), bg=Palette.BG, fg=Palette.FAINT).pack(side="left")
        self.ai_badge = tk.Label(footer, text="IA: nenhuma chave conectada", font=("Segoe UI", 8), bg=Palette.BG, fg=Palette.MUTED)
        self.ai_badge.pack(side="right")
        self._refresh_ai_badge()
        self._select_tab("search")

    def _add_tab(self, parent, key, label):
        btn = RoundedButton(parent, label, command=lambda k=key: self._select_tab(k), width=210, height=42)
        btn.pack(side="left", padx=(0, 10), pady=(4, 10))
        self._tab_buttons[key] = btn

    def _select_tab(self, key):
        self._active_tab = key
        for k, btn in self._tab_buttons.items():
            try:
                if k == key:
                    btn._bg = Palette.ACCENT; btn._bg2 = _blend(Palette.ACCENT, Palette.ACCENT_2, 0.6); btn._fg = "#FFFFFF"
                else:
                    btn._bg = Palette.GLASS_2; btn._bg2 = Palette.GLASS; btn._fg = Palette.TEXT
                btn._draw(btn._bg)
            except Exception:
                pass
        {"search": self._show_search, "full": self._show_full, "settings": self._show_settings}[key]()

    def _clear_content(self):
        for w in self.content.winfo_children():
            w.destroy()

    # ---- busca específica ----
    def _show_search(self):
        self._clear_content()
        f = tk.Frame(self.content, bg=Palette.BG)
        f.pack(fill="both", expand=True)
        self._title(f, "Busca específica", bg=Palette.BG).pack(anchor="w")
        self._muted(f, "Digite o que procurar. B-roll baixado automaticamente; opções avançadas abaixo.", bg=Palette.BG).pack(anchor="w", pady=(2, 12))

        card = GlassCard(f)
        card.pack(fill="x")
        self.q_entry = self._entry(card, "Ex.: cidade à noite, natureza, pessoas…")
        self.q_entry.pack(fill="x", pady=(0, 4), ipady=6)
        self.q_entry.bind("<Return>", lambda e: self._run_search())
        help_text(card, "O termo que será buscado. Enter busca. Ex.: 'cidade à noite'.", bg=Palette.GLASS, pady=8)

        opts = tk.Frame(card, bg=Palette.GLASS)
        opts.pack(fill="x", pady=(0, 10))
        tk.Label(opts, text="Quantidade", font=("Segoe UI", 9), bg=Palette.GLASS, fg=Palette.MUTED).pack(side="left")
        self.qty_var = tk.StringVar(value="3")
        tk.Spinbox(opts, from_=1, to=50, textvariable=self.qty_var, width=5, bg=Palette.ENTRY_BG, fg=Palette.TEXT,
                   relief="flat", buttonbackground=Palette.GLASS_2, insertbackground=Palette.CURSOR).pack(side="left", padx=8)
        tk.Label(opts, text="Mídia", font=("Segoe UI", 9), bg=Palette.GLASS, fg=Palette.MUTED).pack(side="left", padx=(12, 4))
        self.media_var = tk.StringVar(value="videos")
        ttk.Combobox(opts, textvariable=self.media_var, values=["videos", "imagens", "ambos"], state="readonly", width=12).pack(side="left")
        tk.Label(opts, text="Idioma dos termos", font=("Segoe UI", 9), bg=Palette.GLASS, fg=Palette.MUTED).pack(side="left", padx=(12, 4))
        self.lang_var = tk.StringVar(value="same")
        ttk.Combobox(opts, textvariable=self.lang_var, values=["same", "en"], state="readonly", width=8).pack(side="left")

        out = tk.Frame(card, bg=Palette.GLASS)
        out.pack(fill="x", pady=(0, 10))
        self.out_var = tk.StringVar(value=str(self.cfg.ensure_output()))
        self._entry(out, "Pasta de saída", var=self.out_var).pack(side="left", fill="x", expand=True, ipady=5)
        RoundedButton(out, "…", command=self._pick_output, width=44, height=34, font=("Segoe UI", 10)).pack(side="left", padx=6)

        adv = GlassCard(card, padx=14, pady=12)
        adv.pack(fill="x", pady=(0, 10))
        tk.Label(adv, text="Avançado", font=("Segoe UI", 9, "bold"), bg=Palette.GLASS_2, fg=Palette.TEXT).pack(anchor="w")
        row = tk.Frame(adv, bg=Palette.GLASS_2)
        row.pack(fill="x", pady=(8, 4))
        tk.Label(row, text="Resolução (altura)", font=("Segoe UI", 9), bg=Palette.GLASS_2, fg=Palette.MUTED).pack(side="left")
        self.height_var = tk.StringVar(value=str(self.cfg.get("video_height", 1080)))
        ttk.Combobox(row, textvariable=self.height_var, values=["720", "1080", "1440", "2160"], state="readonly", width=8).pack(side="left", padx=8)
        tk.Label(row, text="Duração máx (s)", font=("Segoe UI", 9), bg=Palette.GLASS_2, fg=Palette.MUTED).pack(side="left", padx=(12, 4))
        self.duration_var = tk.StringVar(value=str(self.cfg.get("video_duration", 600)))
        tk.Spinbox(row, from_=10, to=3600, textvariable=self.duration_var, width=7, bg=Palette.ENTRY_BG, fg=Palette.TEXT,
                   relief="flat", buttonbackground=Palette.GLASS_2, insertbackground=Palette.CURSOR).pack(side="left")
        self.ai_expand_var = tk.BooleanVar(value=bool(self.cfg.get("ai_expand", True)))
        Toggle(adv, "Expandir termos com IA", self.ai_expand_var, bg=Palette.GLASS_2).pack(anchor="w", pady=(8, 0))
        help_text(adv, "Quantidade: quantos arquivos baixar. Mídia: vídeos, imagens ou ambos. "
                       "Idioma dos termos: idioma das buscas. Resolução: altura mínima do vídeo. "
                       "Duração máx: ignora vídeos mais longos. Expandir com IA: gera termos extras pela IA conectada.",
                  bg=Palette.GLASS_2, pady=6)

        btnrow = tk.Frame(card, bg=Palette.GLASS)
        btnrow.pack(fill="x")
        self.search_btn = RoundedButton(btnrow, "Buscar e baixar", command=self._run_search, primary=True, height=44)
        self.search_btn.pack(side="left", fill="x", expand=True)
        self.cancel_btn = RoundedButton(btnrow, "Cancelar", command=self._cancel_job, width=120, height=44)
        self.cancel_btn.pack(side="left", padx=8)

        self._log_box(f)

    def _cancel_job(self):
        self._cancel = True
        self._log_line("Cancelando…")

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
        # persistir ajustes
        try:
            self.cfg.set("video_height", int(self.height_var.get() or 1080), save=False)
            self.cfg.set("video_duration", int(self.duration_var.get() or 600), save=False)
            self.cfg.set("ai_expand", bool(self.ai_expand_var.get()), save=True)
        except Exception:
            pass
        self._cancel = False
        self.search_btn.set_text("Buscando…")
        threading.Thread(target=self._search_worker, args=(term, qty, folder, media_mode), daemon=True).start()

    def _search_worker(self, term, qty, folder, media_mode):
        os.makedirs(folder, exist_ok=True)
        settings = self._media_settings()
        rep = self._reporter()
        try:
            self._log_line(f"Buscando: {term}")
            extra = None
            # expansão com IA (opcional, conectada ao motor de busca)
            if bool(self.cfg.get("ai_expand", True)):
                session = self.cfg.ai_session()
                if session:
                    try:
                        extra = ai.generate_queries(session, term, count=3, lang=self.lang_var.get() if hasattr(self, "lang_var") else "same")
                        if extra:
                            self._log_line("Termos extras (IA): " + "; ".join(extra))
                    except Exception:
                        extra = None
            if media_mode in ("videos", "ambos"):
                media.download_videos(term, folder, qty, settings, rep, extra_queries=extra or None)
            if media_mode in ("imagens", "ambos"):
                media.download_images(term, folder, qty, rep, extra_queries=extra or None)
            self._log_line("Concluído.")
            self._open_folder(folder)
        except media.DownloadCancelled:
            self._log_line("Cancelado.")
        except Exception as e:
            self._log_line(f"Erro: {e}")
        finally:
            self.after(0, lambda: self.search_btn.set_text("Buscar e baixar"))

    # ---- busca completa ----
    def _show_full(self):
        self._clear_content()
        f = tk.Frame(self.content, bg=Palette.BG)
        f.pack(fill="both", expand=True)
        self._title(f, "Busca completa", bg=Palette.BG).pack(anchor="w")
        self._muted(f, "Cole um roteiro/texto; a IA conectada identifica os itens e baixa o b-roll.", bg=Palette.BG).pack(anchor="w", pady=(2, 12))

        card = GlassCard(f)
        card.pack(fill="x")
        self.script_text = tk.Text(card, height=8, bg=Palette.ENTRY_BG, fg=Palette.TEXT, relief="flat", bd=0,
                                   insertbackground=Palette.CURSOR, wrap="word", font=("Segoe UI", 10),
                                   highlightthickness=1, highlightbackground=Palette.BORDER, padx=10, pady=8)
        self.script_text.pack(fill="x", pady=(0, 10))

        adv = tk.Frame(card, bg=Palette.GLASS)
        adv.pack(fill="x", pady=(0, 10))
        tk.Label(adv, text="Mídia", font=("Segoe UI", 9), bg=Palette.GLASS, fg=Palette.MUTED).pack(side="left")
        self.full_media_var = tk.StringVar(value="auto")
        ttk.Combobox(adv, textvariable=self.full_media_var, values=["auto", "video", "imagem"], state="readonly", width=10).pack(side="left", padx=8)
        tk.Label(adv, text="Por item", font=("Segoe UI", 9), bg=Palette.GLASS, fg=Palette.MUTED).pack(side="left", padx=(12, 4))
        self.full_qty_var = tk.StringVar(value="2")
        tk.Spinbox(adv, from_=1, to=10, textvariable=self.full_qty_var, width=5, bg=Palette.ENTRY_BG, fg=Palette.TEXT,
                   relief="flat", buttonbackground=Palette.GLASS_2, insertbackground=Palette.CURSOR).pack(side="left")
        help_text(card, "Mídia: tipo por item (auto/video/imagem). Por item: quantos arquivos por item. "
                        "A IA conectada (Ajustes) analisa o roteiro e gera as buscas.", bg=Palette.GLASS, pady=8)

        out = tk.Frame(card, bg=Palette.GLASS)
        out.pack(fill="x", pady=(0, 10))
        self.full_out_var = tk.StringVar(value=str(self.cfg.ensure_output()))
        self._entry(out, "Pasta de saída", var=self.full_out_var).pack(side="left", fill="x", expand=True, ipady=5)
        RoundedButton(out, "…", command=lambda: self._pick_output_var(self.full_out_var), width=44, height=34, font=("Segoe UI", 10)).pack(side="left", padx=6)

        btnrow = tk.Frame(card, bg=Palette.GLASS)
        btnrow.pack(fill="x")
        self.full_btn = RoundedButton(btnrow, "Processar com IA", command=self._run_full, primary=True, height=44)
        self.full_btn.pack(side="left", fill="x", expand=True)
        self.full_cancel_btn = RoundedButton(btnrow, "Cancelar", command=self._cancel_job, width=120, height=44)
        self.full_cancel_btn.pack(side="left", padx=8)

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
        try:
            qty = max(1, int(self.full_qty_var.get() or "2"))
        except Exception:
            qty = 2
        media_mode = self.full_media_var.get()
        self._cancel = False
        self.full_btn.set_text("Processando…")
        threading.Thread(target=self._full_worker, args=(text, folder, session, qty, media_mode), daemon=True).start()

    def _full_worker(self, text, folder, session, qty, media_mode):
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
                script_mod.download_items(items, folder, media_mode, qty, settings, rep)
            except Exception as e:
                self._log_line(f"Erro no download: {e}")
            self._log_line("Concluído.")
            self._open_folder(folder)
        except Exception as e:
            self._log_line(f"Erro: {e}")
        finally:
            self.after(0, lambda: self.full_btn.set_text("Processar com IA"))

    # ---- ajustes ----
    def _show_settings(self):
        self._clear_content()
        outer = ScrollFrame(self.content, bg=Palette.BG)
        outer.pack(fill="both", expand=True)
        f = outer.inner

        self._title(f, "Ajustes", bg=Palette.BG).pack(anchor="w", padx=2)
        self._muted(f, "Conecte sua chave de IA. Provedor e modelo são identificados automaticamente.", bg=Palette.BG).pack(anchor="w", padx=2, pady=(2, 12))

        # IA
        card = GlassCard(f)
        card.pack(fill="x", padx=2, pady=(0, 12))
        tk.Label(card, text="Chave de API da sua IA", font=("Segoe UI", 11, "bold"), bg=Palette.GLASS, fg=Palette.TEXT).pack(anchor="w")
        self._muted(card, "Cole a chave — o app detecta provedor e modelo (ao vivo) e conecta ao motor de busca.", bg=Palette.GLASS).pack(anchor="w", pady=(0, 8))
        self.key_var = tk.StringVar()
        try:
            self.key_var.set(self.cfg.api_key or "")
        except Exception:
            pass
        key_row = tk.Frame(card, bg=Palette.GLASS)
        key_row.pack(fill="x")
        self.key_entry = self._entry(key_row, "sk-… ou AIza…", var=self.key_var, show="•")
        self.key_entry.pack(side="left", fill="x", expand=True, ipady=5)
        self.key_var.trace_add("write", lambda *a: self._schedule_autodetect())
        RoundedButton(key_row, "Detectar", command=self._autodetect, width=110, height=36, font=("Segoe UI", 9, "bold")).pack(side="left", padx=6)

        self.ai_badge_card = GlassCard(card, padx=12, pady=10)
        self.ai_badge_card.pack(fill="x", pady=(12, 8))
        self.ai_icon_lbl = tk.Label(self.ai_badge_card, bg=Palette.GLASS_2)
        self.ai_icon_lbl.pack(side="left", padx=(0, 10))
        info_col = tk.Frame(self.ai_badge_card, bg=Palette.GLASS_2)
        info_col.pack(side="left", fill="x", expand=True)
        self.ai_provider_lbl = tk.Label(info_col, text="Provedor: —", font=("Segoe UI", 10, "bold"), bg=Palette.GLASS_2, fg=Palette.TEXT)
        self.ai_provider_lbl.pack(anchor="w")
        self.ai_model_lbl = tk.Label(info_col, text="Modelo: —", font=("Segoe UI", 9), bg=Palette.GLASS_2, fg=Palette.MUTED)
        self.ai_model_lbl.pack(anchor="w")
        self.ai_status_lbl = tk.Label(self.ai_badge_card, text="", font=("Segoe UI", 8), bg=Palette.GLASS_2, fg=Palette.MUTED, justify="right")
        self.ai_status_lbl.pack(side="right")
        self.test_btn = RoundedButton(card, "Testar conexão", command=self._test_connection, width=160, height=38, font=("Segoe UI", 10, "bold"))
        self.test_btn.pack(anchor="w", pady=(4, 0))
        help_text(card, "Cole a chave da sua IA preferida. Provedor e modelo são identificados automaticamente "
                        "(ao vivo na API oficial). Testar conexão faz uma chamada mínima e não derruba o app.",
                  bg=Palette.GLASS, pady=6)
        self._show_current_ai()

        # saída + vídeo
        card2 = GlassCard(f)
        card2.pack(fill="x", padx=2, pady=(0, 12))
        tk.Label(card2, text="Saída e vídeo", font=("Segoe UI", 11, "bold"), bg=Palette.GLASS, fg=Palette.TEXT).pack(anchor="w", pady=(0, 6))
        out = tk.Frame(card2, bg=Palette.GLASS)
        out.pack(fill="x", pady=(0, 8))
        self.set_out_var = tk.StringVar(value=str(self.cfg.output_dir))
        self._entry(out, "Pasta", var=self.set_out_var).pack(side="left", fill="x", expand=True, ipady=5)
        RoundedButton(out, "Selecionar…", command=lambda: self._pick_output_var(self.set_out_var, save=True), width=120, height=34, font=("Segoe UI", 9)).pack(side="left", padx=6)
        vrow = tk.Frame(card2, bg=Palette.GLASS)
        vrow.pack(fill="x", pady=(0, 8))
        tk.Label(vrow, text="Resolução", font=("Segoe UI", 9), bg=Palette.GLASS, fg=Palette.MUTED).pack(side="left")
        self.height_var = tk.StringVar(value=str(self.cfg.get("video_height", 1080)))
        ttk.Combobox(vrow, textvariable=self.height_var, values=["720", "1080", "1440", "2160"], state="readonly", width=8).pack(side="left", padx=8)
        tk.Label(vrow, text="Duração máx (s)", font=("Segoe UI", 9), bg=Palette.GLASS, fg=Palette.MUTED).pack(side="left", padx=(12, 4))
        self.duration_var = tk.StringVar(value=str(self.cfg.get("video_duration", 600)))
        tk.Spinbox(vrow, from_=10, to=3600, textvariable=self.duration_var, width=7, bg=Palette.ENTRY_BG, fg=Palette.TEXT,
                   relief="flat", buttonbackground=Palette.GLASS_2, insertbackground=Palette.CURSOR).pack(side="left")
        self.open_done_var = tk.BooleanVar(value=bool(self.cfg.get("open_when_done", False)))
        self.notify_var = tk.BooleanVar(value=bool(self.cfg.get("notify_done", True)))
        self.ai_expand_var = tk.BooleanVar(value=bool(self.cfg.get("ai_expand", True)))
        Toggle(card2, "Expandir termos com IA", self.ai_expand_var, bg=Palette.GLASS).pack(anchor="w", pady=2)
        Toggle(card2, "Abrir pasta ao concluir", self.open_done_var, bg=Palette.GLASS).pack(anchor="w", pady=2)
        Toggle(card2, "Notificar ao concluir", self.notify_var, bg=Palette.GLASS).pack(anchor="w", pady=2)
        help_text(card2, "Resolução: altura do vídeo. Duração máx: limite por vídeo. "
                         "Expandir com IA: termos extras. Abrir pasta: abre a saída ao concluir. "
                         "Notificar: aviso ao concluir.", bg=Palette.GLASS, pady=6)
        RoundedButton(card2, "Salvar ajustes", command=self._save_settings, primary=True, width=160, height=38, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 0))

        # idioma
        card3 = GlassCard(f)
        card3.pack(fill="x", padx=2, pady=(0, 12))
        tk.Label(card3, text="Idioma da interface", font=("Segoe UI", 11, "bold"), bg=Palette.GLASS, fg=Palette.TEXT).pack(anchor="w", pady=(0, 6))
        self.lang_var = tk.StringVar(value=self.cfg.language)
        ttk.Combobox(card3, textvariable=self.lang_var, values=["pt", "en", "es"], state="readonly", width=10).pack(anchor="w")

        # dependências
        card4 = GlassCard(f)
        card4.pack(fill="x", padx=2, pady=(0, 12))
        tk.Label(card4, text="Dependências do sistema", font=("Segoe UI", 11, "bold"), bg=Palette.GLASS, fg=Palette.TEXT).pack(anchor="w", pady=(0, 6))
        help_text(card4, "FFmpeg, Deno/Node, yt-dlp, ddgs. 'Verificar / instalar' abre a tela que instala o que faltar.", bg=Palette.GLASS, pady=4)
        self.dep_status2 = tk.Label(card4, text="…", font=("Segoe UI", 9), bg=Palette.GLASS, fg=Palette.MUTED, justify="left", wraplength=700)
        self.dep_status2.pack(anchor="w", pady=(0, 6))
        RoundedButton(card4, "Verificar / instalar", command=self.show_dependencies, width=160, height=34, font=("Segoe UI", 9)).pack(anchor="w")
        self._refresh_deps_label()

        # créditos destacados
        credit = GlassCard(f, accent=True)
        credit.pack(fill="x", padx=2, pady=(4, 4))
        tk.Label(credit, text=APP_NAME, font=("Segoe UI", 11, "bold"), bg=Palette.GLASS_2, fg=Palette.TEXT).pack(anchor="w")
        self._credit_label(credit, bg=Palette.GLASS_2, size=13).pack(anchor="w", pady=(2, 0))
        tk.Label(credit, text=CHANNEL_URL, font=("Segoe UI", 8), bg=Palette.GLASS_2, fg=Palette.ACCENT_2, cursor="hand2").pack(anchor="w")
        tk.Label(credit, text=f"{APP_VERSION} · build {APP_BUILD}", font=("Segoe UI", 8), bg=Palette.GLASS_2, fg=Palette.MUTED).pack(anchor="w", pady=(4, 0))

    def _save_settings(self):
        try:
            self.cfg.set("output_dir", self.set_out_var.get(), save=False)
            self.cfg.set("video_height", int(self.height_var.get() or 1080), save=False)
            self.cfg.set("video_duration", int(self.duration_var.get() or 600), save=False)
            self.cfg.set("open_when_done", bool(self.open_done_var.get()), save=False)
            self.cfg.set("notify_done", bool(self.notify_var.get()), save=False)
            self.cfg.set("ai_expand", bool(self.ai_expand_var.get()), save=False)
            self.cfg.language = self.lang_var.get()
            self.cfg.save()
            messagebox.showinfo("Ajustes", "Ajustes salvos.")
        except Exception as e:
            messagebox.showerror("Erro", str(e))

    def _refresh_deps_label(self):
        def work():
            try:
                env = deps.detect()
                miss = [t.key for t in env.tools.values() if not t.ok]
                txt = "✓ Todas as dependências ok" if not miss else "Faltando: " + ", ".join(miss)
            except Exception as e:
                txt = f"Falha ao verificar: {e}"
            self.after(0, lambda: self.dep_status2.configure(text=txt))
        threading.Thread(target=work, daemon=True).start()

    # ---- IA ----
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
        try:
            self.cfg.api_key = key
            self.cfg.set("ai.provider", provider, save=False)
            self.cfg.set("ai.model", model, save=True)
        except Exception:
            pass
        self._set_ai_card(provider, model, result.get("label"), result.get("verified"))
        self._refresh_ai_badge()
        n = len(result.get("models") or [])
        self._set_ai_status(("conectado" if result.get("verified") else "detectado") + (f" · {n} modelos ao vivo" if n else ""))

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
            provider, model, key = self.cfg.provider, self.cfg.model, self.cfg.api_key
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
                provider, model = self.cfg.provider, self.cfg.model
                if provider and model:
                    session = {"provider": provider, "key": key, "model": model}
            ok, msg = ai.safe_test_connection(session) if session else (False, "Não foi possível identificar provedor/modelo.")
        except Exception as e:
            ok, msg = False, f"{type(e).__name__}: {e}"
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
            messagebox.showinfo("Conexão OK", f"Provedor: {ai.provider_label(session['provider'])}\nModelo: {session.get('model')}\nResposta: {msg[:120]}")
        else:
            self._set_ai_status("falhou")
            messagebox.showerror("Falha na conexão", str(msg)[:500])

    def _refresh_ai_badge(self):
        try:
            session = self.cfg.ai_session()
        except Exception:
            session = None
        if session:
            self.ai_badge.configure(text=f"IA: {ai.provider_label(session['provider'])} · {session['model']}", fg=Palette.SUCCESS)
        else:
            self.ai_badge.configure(text="IA: nenhuma chave conectada", fg=Palette.MUTED)

    # ---- helpers ----
    def _log_box(self, parent):
        card = tk.Frame(parent, bg=Palette.BG, pady=12)
        card.pack(fill="both", expand=True)
        self.log = tk.Text(card, bg=Palette.ENTRY_BG, fg=Palette.MUTED, relief="flat", bd=0, font=("Consolas", 9),
                           wrap="word", highlightthickness=1, highlightbackground=Palette.BORDER, padx=10, pady=8)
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

    def _reporter(self):
        def emit(event):
            try:
                etype = event.get("type")
                if etype == "log":
                    self._log_line(str(event.get("text") or ""))
                elif etype in ("stage", "stage_raw"):
                    self._log_line(str(event.get("text") or event.get("key") or ""))
                elif etype == "item":
                    item = event.get("item") or {}
                    self._log_line("• " + str(item.get("termo") or item.get("title") or item.get("name") or "item"))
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
        # refletir ajustes atuais da aba, se existirem
        try:
            if hasattr(self, "height_var"):
                ms.height = int(self.height_var.get() or ms.height)
            if hasattr(self, "duration_var"):
                ms.duration = int(self.duration_var.get() or ms.duration)
        except Exception:
            pass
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

    def _open_folder(self, folder):
        if bool(self.cfg.get("open_when_done", False)):
            self._open(folder)

    def _open(self, path):
        try:
            winutil.open_path(path)
        except Exception:
            try:
                os.startfile(path)  # type: ignore
            except Exception:
                pass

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
    parts = [p.strip() for p in text.replace("\r", "").split("\n") if p.strip()]
    return parts or [text]


def main():
    app = BrollApp()
    app.mainloop()
    return 0
