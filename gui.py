"""桌面入口：后台启动本地服务，以浏览器应用窗口（Edge/Chrome --app）承载工作台。

- 窗口独立、无地址栏，关闭窗口后应用进程自动退出；
- 未找到 Chromium 内核浏览器时回退默认浏览器，通过页面心跳判断退出。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser

from . import __display_name__, __version__
from .paths import AppPaths, setup_logging
from .server import create_app, run_server

DEFAULT_PORT = 18765
BROWSER_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) != 0


def pick_port(preferred: int = DEFAULT_PORT) -> int:
    if _port_free(preferred):
        return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _write_runtime(paths: AppPaths, port: int, url: str, mode: str) -> None:
    try:
        (paths.root / "runtime.json").write_text(json.dumps({
            "pid": os.getpid(), "port": port, "url": url, "mode": mode, "version": __version__,
            "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def find_browser() -> str | None:
    env = os.environ.get("JZAGENT_BROWSER")
    if env and os.path.isfile(env):
        return env
    for cand in BROWSER_CANDIDATES:
        if os.path.isfile(cand):
            return cand
    for name in ("msedge", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _launch_app_window(browser: str, url: str, profile_dir: str) -> subprocess.Popen:
    args = [
        browser, f"--app={url}", "--window-size=1320,860", f"--user-data-dir={profile_dir}",
        "--no-first-run", "--no-default-browser-check", "--disable-features=msEdgeFRE",
    ]
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, creationflags=flags)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jz-agent", description=__display_name__)
    parser.add_argument("--version", action="version", version=f"jz-agent {__version__}")
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--exit-after", type=float, default=0.0, help="自动化冒烟测试：N 秒后自动退出")
    parser.add_argument("--no-browser", action="store_true", help="只启动本地服务，不打开窗口（自动化测试用）")
    parser.add_argument("--view", choices=["qa", "bid", "docs"], default=None, help="启动后直接打开的工作流视图")
    args = parser.parse_args(argv)

    paths = AppPaths(args.data_dir)
    log = setup_logging(paths)
    port = pick_port(args.port)
    url = f"http://127.0.0.1:{port}/"
    nav_url = url + ("#" + args.view if args.view else "")
    app = create_app(paths)
    server = threading.Thread(target=run_server, args=(app, "127.0.0.1", port), daemon=True, name="jz-server")
    server.start()
    for _ in range(80):
        if not _port_free(port):
            break
        time.sleep(0.05)
    _write_runtime(paths, port, url, "starting")
    log.info("jz-agent %s starting at %s (data=%s)", __version__, url, paths.root)

    proc: subprocess.Popen | None = None
    mode = "app-window"
    try:
        if not args.no_browser:
            browser = find_browser()
            if browser:
                try:
                    profile_dir = str(paths.root / "browser_profile")
                    os.makedirs(profile_dir, exist_ok=True)
                    proc = _launch_app_window(browser, nav_url, profile_dir)
                    log.info("launched app window via %s (pid=%s)", browser, proc.pid)
                except Exception as exc:
                    log.exception("failed to launch app window: %s", exc)
                    proc = None
            if proc is None:
                mode = "default-browser"
                try:
                    webbrowser.open(url)
                except Exception:
                    log.exception("failed to open system browser")
        else:
            mode = "server-only"
        _write_runtime(paths, port, url, mode)

        started = time.time()
        while True:
            time.sleep(1.0)
            if args.exit_after > 0 and time.time() - started >= args.exit_after:
                log.info("exit-after reached, shutting down")
                break
            if args.exit_after > 0:
                continue
            if proc is not None:
                if proc.poll() is not None:
                    log.info("app window closed (exit=%s), shutting down", proc.returncode)
                    break
            else:
                last_ping = float(getattr(app, "jz_state", {}).get("last_ping") or 0.0)
                if last_ping and time.time() - last_ping > 150:
                    log.info("no browser heartbeat for 150s, shutting down")
                    break
                if not last_ping and time.time() - started > 180:
                    log.info("browser never connected, shutting down")
                    break
    except KeyboardInterrupt:
        pass
    finally:
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        log.info("jz-agent exiting")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
