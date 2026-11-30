# -*- coding: utf-8 -*-
"""Tema escuro minimalista com 'efeitos de blur' (accents translúcidos + acrílico no SO)."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont


class Palette:
    # Dark minimalista
    BG = "#0b0d12"          # fundo profundo
    BG_ELEV = "#11141b"     # superfície elevada
    SURFACE = "#151924"     # cartões
    SURFACE_2 = "#1b2030"   # hover / glass
    BORDER = "#222838"
    TEXT = "#e7eaf2"
    MUTED = "#8b93a7"
    FAINT = "#5a6175"
    ACCENT = "#7c5cff"      # violeta
    ACCENT_2 = "#a78bfa"
    ACCENT_SOFT = "#241f3d"
    SUCCESS = "#34d399"
    WARN = "#fbbf24"
    RISK = "#f87171"
    ENTRY_BG = "#0f1218"
    CURSOR = "#cdd6f4"
    SHADOW = "#000000"

    # aliases usados por código legado
    BG_SUBTLE = SURFACE_2
    TEXT_MUTED = MUTED
    GLASS = SURFACE_2


P = Palette

ICONS = {
    "home": "\uE80F",
    "search": "\uE721",
    "script": "\uE9F9",
    "settings": "\uE713",
    "library": "\uE8F1",
    "ai": "\uE945",
    "check": "\uE73E",
    "folder": "\uE8B7",
    "download": "\uE896",
    "refresh": "\uE72C",
    "close": "\uE8BB",
    "back": "\uE72B",
    "key": "\uE192",
}


class Theme:
    def __init__(self, root=None, scale: float = 1.0):
        self.root = root
        self.scale = scale or 1.0
        self.colors = {
            "BG": Palette.BG,
            "BG_SUBTLE": Palette.SURFACE_2,
            "BG_ELEV": Palette.BG_ELEV,
            "SURFACE": Palette.SURFACE,
            "TEXT": Palette.TEXT,
            "MUTED": Palette.MUTED,
            "ENTRY_BG": Palette.ENTRY_BG,
            "CURSOR": Palette.CURSOR,
            "ACCENT": Palette.ACCENT,
            "RISK": Palette.RISK,
            "SUCCESS": Palette.SUCCESS,
            "BORDER": Palette.BORDER,
        }

    def px(self, value):
        try:
            return int(round(value * self.scale))
        except Exception:
            return value

    def font(self, size=10, weight="normal", family="Segoe UI", italic=False):
        style = []
        if weight == "bold":
            style.append("bold")
        if italic:
            style.append("italic")
        return (family, self.px(size), *style) if style else (family, self.px(size))

    def font_obj(self, size=10, weight="normal", family="Segoe UI"):
        style = "bold" if weight == "bold" else "normal"
        return tkfont.Font(family=family, size=self.px(size), weight=style)

    def icon_font(self, size=12):
        return ("Segoe Fluent Icons", self.px(size))

    def color_for(self, kind):
        return getattr(Palette, kind.upper(), Palette.TEXT)

    def soft_for(self, kind):
        return Palette.ACCENT_SOFT
