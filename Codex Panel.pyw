"""Double-click to quit the desktop app and reopen it with Codex Panel."""
from panel import main

if __name__ == "__main__":
    import ctypes
    try:
        main(["--restart"])
    except Exception as error:
        ctypes.windll.user32.MessageBoxW(None, str(error), "Codex Panel", 0x10)
