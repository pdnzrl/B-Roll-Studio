# -*- coding: utf-8 -*-
"""B-Roll Studio — ponto de entrada (robusto: nunca fecha silenciosamente)."""
from __future__ import annotations

import os
import sys
import traceback


def _log_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "BrollStudio", "logs")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        d = os.path.expanduser("~")
    return d


def _write_startup_log(text: str) -> None:
    try:
        with open(os.path.join(_log_dir(), "startup.log"), "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass


def main() -> int:
    try:
        from broll.core import winutil
        try:
            winutil.enable_dpi_awareness()
        except Exception:
            pass
        try:
            from broll import APP_ID
            winutil.set_app_user_model_id(APP_ID)
        except Exception:
            pass

        from broll.ui.app import BrollApp
        app = BrollApp()
    except Exception:
        tb = traceback.format_exc()
        _write_startup_log("FALHA AO INICIAR:\n" + tb)
        # tenta mostrar erro em vez de fechar silenciosamente
        try:
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(
                "B-Roll Studio — erro ao iniciar",
                "Não foi possível iniciar o app.\n\n"
                + tb[-1200:]
                + "\n\nLog em: " + os.path.join(_log_dir(), "startup.log"),
            )
            root.destroy()
        except Exception:
            pass
        return 1

    try:
        app.mainloop()
    except KeyboardInterrupt:
        pass
    except Exception:
        _write_startup_log("ERRO NO MAINLOOP:\n" + traceback.format_exc())
    return 0


if __name__ == "__main__":
    sys.exit(main())
