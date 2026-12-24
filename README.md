# Codex Panel for Windows

Open the built-in terminal below a local Codex chat. Drag the divider to resize it. When you select a file or review tab, it goes back to the side layout.

This is an unofficial launcher for the Microsoft Store **ChatGPT / Codex desktop app**. It uses the existing terminal tab. You can switch between a terminal and files, but they share the same tab area. It does not recreate two independent tab systems.

## Start

1. Install Python 3.10 or newer for Windows, including the Python launcher. No pip packages are required.
2. Download the repository and extract it, or clone it with Git.
3. Save your work and finish any running terminal commands. Restarting can interrupt active tasks.
4. Double-click **Codex Panel.pyw**. If the desktop app is running, the launcher asks Windows to quit it, checks that it has exited, then reopens it with the panel. If it is closed, the launcher starts it directly.

The launcher uses [Windows Restart Manager](https://learn.microsoft.com/en-us/windows/win32/api/restartmanager/nf-restartmanager-rmshutdown) for the current session's main desktop process, including when it is in the tray. It avoids separate test profiles and CLI processes. If the app declines to exit or stays open, the launcher stops and shows an error. It does not force a shutdown.

For the same behavior from a terminal, run this in the project directory and leave the launcher running.

```powershell
py -3 panel.py --restart
```

Omit `--restart` if you prefer to quit the desktop app yourself.

The launcher requests a terminal when a local chat becomes active. It waits for the chat composer, retries briefly while the app loads, then stops. If you close the terminal it stays closed for that visit. Switching away and back starts a new visit. If automatic opening misses a chat, use the app's **Open Terminal** command (normally Ctrl+J).

- Use **Minimize** (−) at the top right of the terminal to collapse it to a bar. **Maximize** (□) fills the chat workspace. Neither closes the terminal.
- Click **Restore** (overlapping squares) in the same spot to return to your previous height.
- Drag the divider or focus it and use the up and down arrow keys. Hold Shift for larger steps.
- Double-click the divider or press Enter while it has focus to reset the height.
- Run `py -3 panel.py --restart --manual` to keep the layout change without automatic opening.
- Use split view if the app is configured to show tabs in full view.

## What changes

A small Python process starts the installed desktop app and connects to that child with private, inherited Chromium debugging pipes. There is no network debugging port. The launcher registers local JavaScript and CSS for the main app page. It skips embedded sites and only acts in the top-level app shell. The code uses the app's existing terminal action. It never types a command, submits a prompt or captures terminal output.

Only use a copy you trust. Code running inside the app renderer has access to that interface. The launcher depends on internal layout markers and an internal terminal action which may change after an update. It does not install a background service, disable updates, modify the installed app, or edit Codex instructions.

## Undo

1. Double-click the divider to clear the optional saved height (`codex-panel.height` in the app's local storage).
2. Quit ChatGPT / Codex and reopen it normally from the Start menu. The launcher does not run on normal startup.
3. Delete the extracted folder and any shortcut you made. The app manages terminal sessions and their history as usual.

## Checks

```powershell
py -3 -m unittest discover -s tests -v
py -3 panel.py --check
```

The first command tests the pipe protocol, window selection and restart sequence without opening or closing a real app. The second launches the installed desktop renderer in a disposable profile and uses simulated chat and terminal elements. It checks sizing, minimize, maximize, restore, tab changes, manual close, automatic requests across chats and cleanup. No account or shell is required. It does not verify opening a real signed-in terminal.

For a live check, open two local chats in succession. In each, confirm that the terminal appears below the chat. Resize it, open a file and return to the terminal. Close it and check that it stays closed until the next visit. Finally, quit and launch normally to confirm the original layout.

## Inspiration

Inspired by [mkfoote's macOS bottom terminal launcher](https://github.com/mkfoote/codex-bottom-termianl). This is a separate Windows implementation with a Python launcher and per-chat opening. It is unaffiliated with OpenAI.
