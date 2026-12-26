"""FinText Quant Lab — native desktop window launcher (Windows / pywebview).

Double-click ``打开量化桌面版.bat`` (or run ``pythonw desktop.py``).  The launcher
starts the existing local Streamlit app on a free localhost port, waits until
it is healthy, and opens it in a native window (Microsoft Edge WebView2 on
Windows 11) — no browser address bar, own icon and title.  Closing the window
stops the local server.

This is the "1A" desktop shell; a standalone exe build can be added later with
PyInstaller while reusing this file.
"""
from __future__ import annotations

import argparse
import logging
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app.py"
ICON = ROOT / "assets" / "icon.ico"
LOG_DIR = ROOT / "data" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_PATH = LOG_DIR / "desktop.log"
logging.basicConfig(
    filename=str(LOG_PATH), level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8",
)
log = logging.getLogger("fintext.desktop")


def _log(msg: str) -> None:
    log.info(msg)
    if sys.stdout is not None:
        print(msg, flush=True)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _server_python() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        cand = exe.with_name("python.exe")
        if cand.exists():
            return str(cand)
    return str(exe)


def _start_server(port: int) -> subprocess.Popen:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
    cmd = [
        _server_python(), "-m", "streamlit", "run", str(APP),
        "--server.port", str(port),
        "--server.address", "127.0.0.1",
        "--server.headless", "true",
        "--server.fileWatcherType", "none",
        "--browser.gatherUsageStats", "false",
        "--theme.base", "dark",
    ]
    log_file = open(LOG_DIR / "streamlit.log", "a", encoding="utf-8")
    try:
        flags = 0
        if os.name == "nt":
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(
            cmd, cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL,
            stdout=log_file, stderr=subprocess.STDOUT, creationflags=flags,
        )
    except Exception:
        log_file.close()
        raise
    proc._fintext_log_file = log_file  # type: ignore[attr-defined]
    return proc


def _stop_server(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    try:
        if proc.poll() is None:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    capture_output=True, timeout=10,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            else:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
    except Exception as exc:  # noqa: BLE001
        log.warning("stop server failed: %r", exc)
    try:
        proc.wait(timeout=5)
    except Exception:
        pass
    lf = getattr(proc, "_fintext_log_file", None)
    if lf is not None:
        try:
            lf.close()
        except Exception:
            pass


def _wait_healthy(port: int, proc: subprocess.Popen, timeout: float = 90.0) -> bool:
    url = f"http://127.0.0.1:{port}/_stcore/health"
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            log.error("streamlit exited early with code %s", proc.returncode)
            return False
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                body = r.read().decode("utf-8", "ignore").strip().lower()
                if r.status == 200 and ("ok" in body or body == ""):
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true", help="start server, verify health, then exit (no window)")
    ap.add_argument("--port", type=int, default=0)
    args = ap.parse_args()
    if not APP.exists():
        _log(f"app.py not found at {APP}")
        return 2
    port = args.port or _free_port()
    url = f"http://127.0.0.1:{port}"
    _log(f"starting local Streamlit on {url} at {datetime.now():%Y-%m-%d %H:%M:%S}")
    try:
        proc = _start_server(port)
    except Exception as exc:  # noqa: BLE001
        log.exception("failed to start streamlit: %r", exc)
        _log(f"failed to start local server: {type(exc).__name__}: {exc}")
        return 4
    try:
        if not _wait_healthy(port, proc):
            _log("server did not become healthy; see data/logs/streamlit.log")
            return 3
        _log("server healthy")
        if args.smoke or os.environ.get("FINLAB_DESKTOP_SMOKE") == "1":
            _log("smoke mode: closing server")
            return 0
        try:
            import webview  # type: ignore

            webview.create_window(
                "FinText Quant Lab", url, width=1520, height=960,
                min_size=(1180, 760), background_color="#0b1220",
                text_select=True, confirm_close=False,
            )
            webview.start(
                gui="edgechromium", debug=False, private_mode=False,
                icon=str(ICON) if ICON.exists() else None,
                storage_path=str(ROOT / "data" / "webview"),
            )
            _log("window closed")
        except Exception as exc:  # noqa: BLE001
            log.exception("pywebview failed: %r", exc)
            _log(f"native window unavailable ({type(exc).__name__}); opening in default browser")
            try:
                webbrowser.open(url)
            except Exception:
                pass
            # Keep the local server alive while the fallback browser is open.
            try:
                while proc.poll() is None:
                    time.sleep(2)
            except KeyboardInterrupt:
                pass
        return 0
    finally:
        _stop_server(proc)
        log.info("launcher exit")


if __name__ == "__main__":
    raise SystemExit(main())
