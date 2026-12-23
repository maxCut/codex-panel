"""Request a normal exit of the Windows desktop app, including its tray process."""

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess


class AppProcess(ctypes.Structure):
    # RM_UNIQUE_PROCESS includes creation time to guard against PID reuse.
    _fields_ = [("pid", wintypes.DWORD), ("started", wintypes.FILETIME)]


def current_desktop(exe):
    """Find the primary app in this session, skipping helpers and separate profiles."""
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    command = r"""
$ErrorActionPreference = 'Stop'
$session = (Get-Process -Id $PID).SessionId
Get-CimInstance Win32_Process -Filter "Name = 'ChatGPT.exe' AND SessionId = $session" |
    Where-Object {
        $_.ExecutablePath -eq $env:CODEX_PANEL_EXPECTED_APP -and $_.CommandLine -and
        $_.CommandLine -notmatch '(?:^|\s)"?--(?:type|user-data-dir|open-skydive)(?:[=\s"]|$)'
    } | ForEach-Object {
        $app = Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue
        if ($app -and $app.Path -eq $env:CODEX_PANEL_EXPECTED_APP) {
            @($app.Id, $app.StartTime.ToFileTimeUtc()) | ConvertTo-Json -Compress
        }
    }
"""
    result = subprocess.run(
        [str(ps), "-NoProfile", "-NonInteractive", "-Command", command],
        env=dict(os.environ, CODEX_PANEL_EXPECTED_APP=str(exe)),
        capture_output=True, text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise RuntimeError("Windows couldn't check whether Codex is running.")
    matches = result.stdout.strip().splitlines()
    if len(matches) > 1:
        raise RuntimeError("Multiple Codex instances found. Quit them and try again.")
    return tuple(json.loads(matches[0])) if matches else None


def request_exit(pid, started):
    """Register exactly one process. A zero shutdown flag allows the app to decline."""
    rm = ctypes.WinDLL("rstrtmgr.dll")
    session = wintypes.DWORD()
    key = ctypes.create_unicode_buffer(33)
    target = AppProcess(pid, wintypes.FILETIME(started & 0xFFFFFFFF, started >> 32))

    def check(status):
        if status:
            raise ctypes.WinError(status)

    check(rm.RmStartSession(ctypes.byref(session), 0, key))
    try:
        check(rm.RmRegisterResources(session, 0, None, 1, ctypes.byref(target), 0, None))
        check(rm.RmShutdown(session, 0, None))
    finally:
        rm.RmEndSession(session)


def quit_desktop(exe):
    target = current_desktop(exe)
    if target is None:
        return
    try:
        request_exit(*target)
    except OSError as error:
        # It may already have exited between discovery and registration.
        if current_desktop(exe) is not None:
            raise RuntimeError(f"Codex could not quit cleanly ({error}). Quit it and try again.") from error
        return
    if current_desktop(exe) is not None:
        raise RuntimeError("Codex is still running. Finish any prompts, then try again.")
