"""LexiQuest launcher: auto-update hook, local HTTP server, and native desktop app window."""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend.server import create_server, get_lan_ip


def is_lexiquest_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1.2) as resp:
            if resp.status != 200:
                return False
            import json
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return data.get("app") == "LexiQuest"
    except Exception:
        return False


def wait_for_port_free(port: int, timeout_sec: float = 6.0) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return True
            except OSError:
                time.sleep(0.15)
    return False


def find_available_port(preferred: int = 8795) -> int:
    for p in [preferred, preferred + 1, preferred + 2, 0]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                return s.getsockname()[1]
            except OSError:
                continue
    return preferred


def launch_app_window(url: str, preferred_browser: str = "auto") -> None:
    """Open LexiQuest in a clean Edge/Chrome desktop app window, falling back to default browser."""
    edge_candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
    ]
    chrome_candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
    ]
    # Edge natively bundles 20+ free studio Microsoft Online (Natural) English voices!
    if preferred_browser == "chrome":
        candidates = chrome_candidates + edge_candidates
    else:
        candidates = edge_candidates + chrome_candidates
    for exe in candidates:
        if exe.exists():
            try:
                subprocess.Popen(
                    [str(exe), f"--app={url}", "--window-size=1280,840"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
            except Exception:
                pass
    webbrowser.open(url)


def main() -> None:
    # Guard against pythonw.exe / pyw.exe where stdout/stderr can be None on Windows
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    parser = argparse.ArgumentParser(description="LexiQuest — English Learning Game Studio")
    parser.add_argument("--port", type=int, default=8795, help="Server port (default: 8795)")
    parser.add_argument("--host", type=str, default=None, help="Bind host override (127.0.0.1 or 0.0.0.0)")
    parser.add_argument("--no-browser", action="store_true", help="Run server without opening a window")
    parser.add_argument("--wait-port", action="store_true", help="Wait for exact port to become free before binding (used on restart)")
    args = parser.parse_args()

    # If LexiQuest is already running on this port, just open the window cleanly!
    if not args.no_browser and not args.wait_port and is_lexiquest_running(args.port):
        url = f"http://127.0.0.1:{args.port}"
        print(f"LexiQuest вже запущено на {url}. Відкриваємо вікно...")
        launch_app_window(url)
        return

    if args.wait_port:
        wait_for_port_free(args.port, timeout_sec=6.0)
        port = args.port
    else:
        port = find_available_port(args.port)
    server, ctx = create_server(APP_ROOT, port=port, host=args.host)

    # Silent startup auto-update check (non-blocking if check-only; quick apply if auto_install enabled)
    upd_cfg = ctx.updater.get_config()
    if upd_cfg.get("auto_update_enabled") and upd_cfg.get("auto_install_updates") and upd_cfg.get("source_value"):
        print("Перевірка автоматичних оновлень...")
        res = ctx.updater.check_for_updates()
        if res.get("update_available"):
            print(f"Знайдено нову версію {res.get('latest_version')}! Встановлюємо автоматично...")
            applied = ctx.updater.apply_update(
                download_url=res.get("download_url", ""),
                source_type=res.get("source_type", ""),
                expected_sha256=res.get("sha256", ""),
            )
            if applied.get("ok") and applied.get("updated"):
                print(applied.get("message", "Оновлено! Перезапуск..."))
                server.server_close()
                os.execv(sys.executable, [sys.executable] + sys.argv)

    local_url = f"http://127.0.0.1:{ctx.port}"
    print("=" * 56)
    print(f"  LexiQuest v{upd_cfg['current_version']} запущено!")
    print(f"  Локальна адреса: {local_url}")
    if ctx.host == "0.0.0.0":
        print(f"  Доступ у Wi-Fi мережі (для 2-го пристрою): http://{get_lan_ip()}:{ctx.port}")
    print("  Натисніть Ctrl+C, щоб зупинити сервер.")
    print("=" * 56)

    if not args.no_browser:
        pref_browser = ctx.db.get_app_settings().get("preferred_browser", "auto")
        threading.Timer(0.55, lambda: launch_app_window(local_url, pref_browser)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nЗупинка LexiQuest...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
