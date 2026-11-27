import errno
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import counter


class WorkspaceStartupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    @patch.object(counter, "WorkspaceServer")
    @patch.object(counter, "existing_workspace", return_value=False)
    def test_occupied_port_keeps_fallback_after_restart(self, existing, bind):
        bind.side_effect = [OSError(errno.EADDRINUSE, "occupied"), object(), object()]
        self.assertEqual(counter.select_workspace(self.folder, None)[1], 5092)
        self.assertEqual(json.loads((self.folder / "port.json").read_text()), 5092)
        counter.select_workspace(self.folder, None)
        self.assertEqual([call.args[0][1] for call in bind.call_args_list], [5091, 5092, 5092])

    @patch.object(counter, "WorkspaceServer")
    @patch.object(counter, "existing_workspace", side_effect=lambda p: p == 5092)
    def test_web_and_desktop_attach_before_binding(self, existing, bind):
        self.assertEqual(counter.select_workspace(self.folder, None), (None, 5092))
        with self.assertRaises(RuntimeError):
            counter.select_workspace(self.folder, 5091)
        bind.assert_not_called()


if __name__ == "__main__":
    unittest.main()
