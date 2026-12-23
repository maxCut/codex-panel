"""Start the Windows Codex desktop app with a bottom terminal for this run."""

import argparse
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit

from restart import quit_desktop

HERE = Path(__file__).resolve().parent
QUIT_HINT = "Quit ChatGPT / Codex completely (including the tray), then start Codex Panel again."


def is_shell(url):
    """Exclude previews, embedded sites, sign-in windows and DevTools."""
    page = urlsplit(url)
    return (page.scheme, page.netloc, page.path) == ("app", "-", "/index.html")


def installed_app():
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run(
        [str(ps), "-NoProfile", "-NonInteractive", "-Command",
         "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
         "Get-AppxPackage -Name OpenAI.Codex | Select-Object -ExpandProperty InstallLocation"],
        capture_output=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=20,
    )
    for directory in result.stdout.strip().splitlines():
        exe = Path(directory) / "app" / "ChatGPT.exe"
        if exe.is_absolute() and exe.is_file():
            return exe
    raise RuntimeError("Could not find the Microsoft Store version of Codex / ChatGPT.")


def read_messages(stream, inbox):
    """The pipe carries null-delimited JSON. A read may end inside a UTF-8 character."""
    pending = bytearray()
    try:
        while data := stream.read(65536):
            parts = data.split(b"\0")
            pending.extend(parts[0])
            if len(parts) > 1:
                inbox.put(json.loads(pending))
                for part in parts[1:-1]:
                    inbox.put(json.loads(part))
                pending = bytearray(parts[-1])
    except (OSError, ValueError):
        pass
    finally:
        stream.close()
        inbox.put(None)


class Desktop:
    """Own only the two anonymous pipes passed to our child. No listening socket."""

    def __init__(self, exe, temp=None):
        import msvcrt
        env = os.environ.copy()
        startup = subprocess.STARTUPINFO()
        args = [str(exe), "--remote-debugging-pipe"]
        if temp:
            profile = str(Path(temp) / "profile")
            env.update(CODEX_ELECTRON_USER_DATA_PATH=profile, CODEX_HOME=str(Path(temp) / "home"))
            args.append("--user-data-dir=" + profile)
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = 0

        child_in, to_app = os.pipe()
        from_app, child_out = os.pipe()
        try:
            handles = [msvcrt.get_osfhandle(fd) for fd in (child_in, child_out)]
            startup.lpAttributeList = {"handle_list": handles}
            args.append("--remote-debugging-io-pipes=" + ",".join(map(str, handles)))
            for fd in (child_in, child_out):
                os.set_inheritable(fd, True)
            self.process = subprocess.Popen(
                args, startupinfo=startup, env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
            )
        except BaseException:
            os.close(to_app)
            os.close(from_app)
            raise
        finally:
            os.close(child_in)
            os.close(child_out)

        self.writer = os.fdopen(to_app, "wb", buffering=0)
        self.inbox = queue.Queue()
        self.sequence = 0
        self.events = []
        reader = os.fdopen(from_app, "rb", buffering=0)
        threading.Thread(target=read_messages, args=(reader, self.inbox), daemon=True).start()

    def receive(self, timeout):
        try:
            message = self.inbox.get(timeout=None if timeout is None else max(0, timeout))
        except queue.Empty:
            raise TimeoutError("No reply from the desktop app. " + QUIT_HINT) from None
        if message is None:
            raise EOFError(QUIT_HINT)
        return message

    def call(self, method, params=None, session=None):
        self.sequence += 1
        request = dict(id=self.sequence, method=method, params=params or {})
        if session:
            request["sessionId"] = session
        self.writer.write(json.dumps(request).encode() + b"\0")
        deadline = time.monotonic() + 15
        while True:
            message = self.receive(deadline - time.monotonic())
            if message.get("id") == self.sequence:
                if "error" in message:
                    raise RuntimeError(f"{method} failed: {message['error']['message']}")
                return message["result"]
            self.events.append(message)

    def pages(self):
        seen = set()
        deadline = time.monotonic() + 45
        self.call("Target.setDiscoverTargets", {"discover": True, "filter": [{"type": "page"}]})
        while True:
            if self.events:
                message = self.events.pop(0)
            else:
                message = self.receive(None if seen else deadline - time.monotonic())
            info = message.get("params", {}).get("targetInfo", {})
            if info.get("type") != "page" or not is_shell(info.get("url", "")):
                continue
            target = info["targetId"]
            if target in seen:
                continue
            try:
                result = self.call("Target.attachToTarget", {"targetId": target, "flatten": True})
            except RuntimeError as error:
                if "No target" in str(error):
                    continue  # a transient page went away
                raise
            seen.add(target)
            yield result["sessionId"]


def program(check, auto):
    panel = (HERE / "dock.js").read_text(encoding="utf-8")
    css = (HERE / "dock.css").read_text(encoding="utf-8")
    action = "installDock(document, css, " + json.dumps(auto) + ");"
    if check:
        action = (HERE / "tests" / "layout.js").read_text(encoding="utf-8")
    return """(async () => {
      if (window !== window.top || location.protocol !== 'app:' ||
          location.host !== '-' || location.pathname !== '/index.html') return;
      if (document.readyState === 'loading')
        await new Promise(done => document.addEventListener('DOMContentLoaded', done, {once:true}));
      const css = %s;
      %s
      %s
    })()""" % (json.dumps(css), panel, action)


def run(exe, auto, temp=None, *, restart=False):
    script = program(bool(temp), auto)
    if restart and temp is None:
        quit_desktop(exe)
    app = Desktop(exe, temp)
    installed = False
    try:
        for session in app.pages():
            if temp:
                app.call("Page.addScriptToEvaluateOnNewDocument", {
                    "source": "window.__cpCheck = " + script, "runImmediately": True,
                }, session)
                reply = app.call("Runtime.evaluate", {
                    "expression": "window.__cpCheck", "awaitPromise": True, "returnByValue": True,
                }, session)
                if "exceptionDetails" in reply:
                    raise RuntimeError(reply["exceptionDetails"].get("exception", {}).get(
                        "description", "Renderer check failed."))
                result = reply["result"].get("value")
                if not result:
                    raise RuntimeError("No test result from the isolated app window.")
                print("PASS:", result)
                return
            app.call("Page.addScriptToEvaluateOnNewDocument",
                     {"source": script, "runImmediately": True}, session)
            installed = True
            if sys.stdout:
                print("Codex Panel is ready. Keep this launcher running until you quit.", flush=True)
    except (EOFError, BrokenPipeError):
        if temp or not installed:
            raise RuntimeError(QUIT_HINT) from None
    finally:
        # Only the disposable test profile needs shutdown on launcher exit.
        if temp and app.process.poll() is None:
            try:
                app.call("Browser.close")
            except (OSError, EOFError, RuntimeError):
                pass
        app.writer.close()
        if temp:
            try:
                app.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                app.process.terminate()  # only our disposable profile process
                app.process.wait(timeout=5)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manual", action="store_true", help="dock terminals without auto-opening")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--restart", action="store_true", help="quit the desktop app before launching")
    mode.add_argument("--check", action="store_true", help="run an isolated renderer smoke test")
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        raise RuntimeError("Codex Panel requires Windows.")
    exe = installed_app()
    if args.check:
        with tempfile.TemporaryDirectory(prefix="codex-panel-", ignore_cleanup_errors=True) as temp:
            run(exe, False, temp)
    else:
        run(exe, not args.manual, restart=args.restart)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
