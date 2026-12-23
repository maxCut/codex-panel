import runpy
import unittest
from unittest.mock import Mock, call, patch

import panel
import restart


class RestartTests(unittest.TestCase):
    def setUp(self):
        self.actions = Mock()
        self.target = (27, 123456789)
        self.actions.find.side_effect = [self.target, None]
        self.actions.launch.return_value.pages.return_value = iter(["shell"])
        for change in (
            patch.object(restart, "current_desktop", self.actions.find),
            patch.object(restart, "request_exit", self.actions.quit),
            patch.object(panel, "Desktop", self.actions.launch),
            patch.object(panel, "installed_app", return_value="app"),
            patch.object(panel.sys, "platform", "win32"),
            patch.object(panel.sys, "stdout", None),
        ):
            change.start()
            self.addCleanup(change.stop)

    def test_double_click_checks_exit_before_launch(self):
        runpy.run_path(str(panel.HERE / "Codex Panel.pyw"), run_name="__main__")
        self.assertEqual(self.actions.mock_calls[:4], [
            call.find("app"), call.quit(*self.target), call.find("app"), call.launch("app", None)
        ])
        self.actions.launch.return_value.call.assert_called_once()

    def test_already_closed(self):
        self.actions.find.side_effect = [None]
        panel.main(["--restart"])
        self.actions.quit.assert_not_called()
        self.actions.launch.assert_called_once_with("app", None)

    def test_declined_quit_blocks_launch(self):
        self.actions.find.side_effect = [self.target, self.target]
        self.actions.quit.side_effect = OSError("quit refused")
        with self.assertRaisesRegex(RuntimeError, "could not quit"):
            panel.main(["--restart"])
        self.actions.launch.assert_not_called()

    def test_still_running_blocks_launch(self):
        self.actions.find.side_effect = [self.target, self.target]
        with self.assertRaisesRegex(RuntimeError, "still running"):
            panel.main(["--restart"])
        self.actions.launch.assert_not_called()

    def test_exited_during_discovery(self):
        self.actions.quit.side_effect = OSError("process already exited")
        panel.main(["--restart"])
        self.actions.launch.assert_called_once_with("app", None)

    def test_plain_cli_preserves_existing_behavior(self):
        panel.main([])
        self.actions.find.assert_not_called()
        self.actions.quit.assert_not_called()

    def test_missing_assets_leave_app_running(self):
        with patch.object(panel, "program", side_effect=FileNotFoundError):
            with self.assertRaises(FileNotFoundError):
                panel.main(["--restart"])
        self.actions.quit.assert_not_called()
        self.actions.launch.assert_not_called()
