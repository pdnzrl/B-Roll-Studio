# -*- coding: utf-8 -*-
"""Dark Glassmorphism — tema escuro premium, superfícies translúcidas, bordas finas, glow."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont


class Palette:
    # fundo
    BG = "#080A10"          # almost-black / dark navy
    BG2 = "#0D1018"         # dark navy
    BG_ELEV = "#0F1320"
    # superfícies translúcidas (glass)
    SURFACE = "#111622"
    SURFACE_2 = "#161C2B"
    GLASS = "#121826"
    GLASS_2 = "#182033"
    BORDER = "#222B3D"      # thin low-opacity
    BORDER_SOFT = "#1A2233"
    SEP = "#1A2233"
    TEXT = "#F4F7FB"        # white
    MUTED = "#9AA4B8"       # muted cool gray
    FAINT = "#5E687A"
    # accents
    ACCENT = "#3B82F6"      # electric blue
    ACCENT_2 = "#06B6D4"    # cyan
    ACCENT_SOFT = "#10243F"
    ACCENT_GRAD = "#1D4ED8"
    SUCCESS = "#10B981"     # emerald
    WARN = "#FBBF24"
    RISK = "#F87171"
    ENTRY_BG = "#0C111C"
    CURSOR = "#D6E2FF"
    SHADOW = "#000000"

    # aliases legado
    BG_SUBTLE = SURFACE_2
    TEXT_MUTED = MUTED

    RADIUS = 14


P = Palette

ICONS = {
    "home": "\uE80F", "search": "\uE721", "script": "\uE9F9", "settings": "\uE713",
    "library": "\uE8F1", "ai": "\uE945", "check": "\uE73E", "folder": "\uE8B7",
    "download": "\uE896", "refresh": "\uE72C", "close": "\uE8BB", "back": "\uE72B",
    "key": "\uE192",
}


class Theme:
    def __init__(self, root=None, scale: float = 1.0):
        self.root = root
        self.scale = scale or 1.0
        self.colors = {
            "BG": Palette.BG, "BG_SUBTLE": Palette.SURFACE_2, "BG_ELEV": Palette.BG_ELEV,
            "SURFACE": Palette.SURFACE, "TEXT": Palette.TEXT, "MUTED": Palette.MUTED,
            "ENTRY_BG": Palette.ENTRY_BG, "CURSOR": Palette.CURSOR, "ACCENT": Palette.ACCENT,
            "RISK": Palette.RISK, "SUCCESS": Palette.SUCCESS, "BORDER": Palette.BORDER,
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
        return tkfont.Font(family=family, size=self.px(size), weight=("bold" if weight == "bold" else "normal"))

    def icon_font(self, size=12):
        return ("Segoe Fluent Icons", self.px(size))

    def color_for(self, kind):
        return getattr(Palette, kind.upper(), Palette.TEXT)

    def soft_for(self, kind):
        return Palette.ACCENT_SOFT
