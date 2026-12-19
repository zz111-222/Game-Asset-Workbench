"""Windowed entry point for the portable Windows application."""
import ctypes
import multiprocessing
import os
import sys
import traceback
from pathlib import Path

if __name__ == "__main__":
    multiprocessing.freeze_support()
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "2"
    try:
        import cv2
        cv2.setNumThreads(2)
        from desktop import run
        run()
    except Exception as exc:
        folder = Path(sys.executable if getattr(sys,"frozen",False) else __file__).resolve().parent
        try:
            (folder/"startup-error.log").write_text(traceback.format_exc(),encoding="utf-8")
        except OSError:
            pass
        if "--diagnostics" not in sys.argv:
            ctypes.windll.user32.MessageBoxW(None,f"启动失败 / Startup error\n\n{exc}","Game Asset Workbench",16)
        sys.exit(1)
