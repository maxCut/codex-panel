"""Double-click to start Codex Panel without a console."""
from panel import main

if __name__ == "__main__":
    import ctypes
    try:
        main([])
    except Exception as error:
        ctypes.windll.user32.MessageBoxW(None, str(error), "Codex Panel", 0x10)
