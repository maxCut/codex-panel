import io
import json
import queue
import unittest

import panel


class Chunks(io.BytesIO):
    def __init__(self, data, chunk):
        super().__init__(data)
        self.chunk = chunk

    def read(self, size):
        return super().read(min(self.chunk, size))


class LauncherTests(unittest.TestCase):
    def test_scope(self):
        self.assertTrue(panel.is_shell("app://-/index.html?window=main"))
        for url in ("https://example.org/index.html", "app://-/preview",
                    "app://other/index.html", "app://-/index.html/extra", "about:blank"):
            self.assertFalse(panel.is_shell(url), url)

    def test_partial_and_combined_reads(self):
        messages = [{"id": 1, "name": "端末"}, {"id": 2}, {"value": 3}]
        data = b"".join(json.dumps(m, ensure_ascii=False).encode() + b"\0" for m in messages)
        for size in (1, 5, 16, 65536):
            inbox = queue.Queue()
            panel.read_messages(Chunks(data, size), inbox)
            self.assertEqual([inbox.get_nowait() for _ in messages], messages)
            self.assertIsNone(inbox.get_nowait())

    def test_discovery(self):
        app = object.__new__(panel.Desktop)
        app.sequence = 0
        app.events = []
        app.inbox = queue.Queue()
        app.writer = io.BytesIO()
        def page(target, url):
            app.inbox.put({"method": "Target.targetCreated", "params": {
                "targetInfo": {"type": "page", "targetId": target, "url": url}}})
        page("browser", "https://example.org")
        page("shell", "app://-/index.html")
        app.inbox.put({"id": 1, "result": {}})
        page("shell", "app://-/index.html")
        app.inbox.put({"id": 2, "result": {"sessionId": "first"}})
        page("other", "app://-/index.html")
        app.inbox.put({"id": 3, "result": {"sessionId": "second"}})
        pages = app.pages()
        self.assertEqual(next(pages), "first")
        self.assertEqual(next(pages), "second")
        self.assertNotIn(b"browser", app.writer.getvalue())

    def test_default_does_not_include_test_fixture(self):
        script = panel.program(False, True)
        self.assertIn("installDock(document, css, true)", script)
        self.assertNotIn("attachShadow", script)
        self.assertIn("installDock(document, css, false)", panel.program(False, False))


if __name__ == "__main__":
    unittest.main()
