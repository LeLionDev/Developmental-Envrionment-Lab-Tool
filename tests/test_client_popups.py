import importlib
import json
import os
import shutil
import sys
import tempfile
import tkinter
import types
import unittest
from unittest import mock


class ClientPopupTestCase(unittest.TestCase):
    def setUp(self):
        try:
            tkinter.Tk().destroy()
        except tkinter.TclError as e:
            self.skipTest(f"no display: {e}")

        queue_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, queue_dir, ignore_errors=True)
        with open(os.path.join(queue_dir, "status.json"), "w") as f:
            json.dump({"lab1": {"occupant": "Someone Else", "maintenance": False}}, f)
        config_path = os.path.join(queue_dir, "poor_man.json")
        with open(config_path, "w") as f:
            json.dump({"poor_man_message_queue_root": queue_dir}, f)

        # the client builds its window on import, so import it fresh with the main loop stubbed out
        sys.modules.pop("poor_man_lab_tool", None)
        self.addCleanup(sys.modules.pop, "poor_man_lab_tool", None)
        with mock.patch.object(sys, "argv", ["client", config_path]), \
                mock.patch("get_user.fetch_platform_data", return_value={"full_name": "Test User"}), \
                mock.patch.object(tkinter.Misc, "mainloop"):
            self.client = importlib.import_module("poor_man_lab_tool")
        self.addCleanup(self.client.root.destroy)

    def raises_window(self):
        with mock.patch.object(self.client.root, "attributes") as attributes:
            self.client.reassert_topmost()
        return attributes.called

    def test_maintenance_label_is_not_clipped_by_a_short_name(self):
        root = self.client.root
        # several labs, because the toolbar alone makes a single lab wide enough
        self.client.build_lab_widgets(
            {f"lab{n}": {"occupant": "Al", "maintenance": True} for n in range(1, 7)})
        root.update()

        hazard = self.client.lab_widgets["lab2"][3]
        text = next(i for i in hazard.find_all() if hazard.type(i) == "text")
        x1, _, x2, _ = hazard.bbox(text)
        self.assertGreater(x1, 0)
        self.assertLess(x2, hazard.winfo_width())

    def test_long_name_is_shown_in_full(self):
        name = "Bartholomew Montgomery-Featherstonehaugh"
        self.client.update_lab_widgets({"lab1": {"occupant": name, "maintenance": False}})
        self.client.root.update()

        label = self.client.lab_widgets["lab1"][1]
        self.assertEqual(label["text"], name)
        self.assertGreaterEqual(label.winfo_width(), label.winfo_reqwidth())

    def test_window_is_not_raised_while_right_click_menu_is_open(self):
        raised = []
        event = types.SimpleNamespace(x_root=0, y_root=0)
        with mock.patch.object(tkinter.Menu, "tk_popup",
                               side_effect=lambda *a: raised.append(self.raises_window())):
            self.client.show_lab_menu("lab1", event)

        self.assertEqual(raised, [False])
        self.assertTrue(self.raises_window())  # resumes once the menu closes

    def test_window_is_not_raised_while_dialog_is_open(self):
        raised = []
        with mock.patch("tkinter.messagebox.askyesno",
                        side_effect=lambda *a, **k: raised.append(self.raises_window())):
            self.client.ask_yes_no("Title", "Message")

        self.assertEqual(raised, [False])
        self.assertTrue(self.raises_window())


if __name__ == "__main__":
    unittest.main()
