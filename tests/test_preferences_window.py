"""Regression coverage for independently remembered Preferences placement."""
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from pathlib import Path
from unittest.mock import patch

from audiobook_app import AudioBookApp, load_preferences, preferences_window_position, save_preferences


class PreferencesPositionTests(unittest.TestCase):
    def test_connected_and_disconnected_displays(self):
        primary = (0, 0, 1920, 1040)
        secondary = (-1920, 0, 0, 1040)
        location = {"x": -1700, "y": 80}
        self.assertEqual(preferences_window_position(location, 860, 650, [primary, secondary], (200, 200)),
                         (-1700, 80))
        self.assertEqual(preferences_window_position(location, 860, 650, [primary], (200, 200)),
                         (530, 195))

    def test_invalid_or_disabled_location_centers_on_parent_display(self):
        areas = [(0, 0, 1920, 1040), (1920, 0, 3840, 1040)]
        for location in (None, {}, {"x": "invalid", "y": 10}, {"x": 3800, "y": 20}):
            with self.subTest(location=location):
                self.assertEqual(preferences_window_position(location, 860, 650, areas, (2100, 200)),
                                 (2450, 195))


class PreferencesWindowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path_patch = patch("audiobook_app.preferences_path", return_value=Path(temp.name) / "preferences.json")
        path_patch.start()
        self.addCleanup(path_patch.stop)
        probe_patch = patch("audiobook_app.chapter_cli.detect_aac_encoders", return_value={"aac"})
        probe_patch.start()
        self.addCleanup(probe_patch.stop)
        save_preferences({"remember_window_location": True, "window_location": {"x": 0, "y": 0}})
        self.app = self.launch()

    def launch(self):
        try:
            app = AudioBookApp()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        def close():
            try:
                if app.winfo_exists():
                    app.destroy()
            except tk.TclError:
                pass
        self.addCleanup(close)
        app.update()
        return app

    @staticmethod
    def button(dialog, name):
        def walk(widget):
            for child in widget.winfo_children():
                yield child
                yield from walk(child)
        return next(w for w in walk(dialog) if isinstance(w, ttk.Button) and w.cget("text") == name)

    def open_dialog(self):
        dialog = self.app.show_preferences()
        self.app.update()
        return dialog

    def move_dialog(self, dialog, x, y):
        dialog.geometry(f"+{x}+{y}")
        self.app.update()
        return {"x": dialog.winfo_x(), "y": dialog.winfo_y()}

    def assert_position(self, dialog, expected):
        self.assertEqual({"x": dialog.winfo_x(), "y": dialog.winfo_y()}, expected)

    def test_save_cancel_titlebar_and_restart(self):
        dialog = self.open_dialog()
        expected = self.move_dialog(dialog, 40, 40)
        self.button(dialog, "Save").invoke()
        self.assertEqual(load_preferences()["preferences_window_location"], expected)
        self.assertEqual(load_preferences()["window_location"], {"x": 0, "y": 0})

        dialog = self.open_dialog()
        self.assert_position(dialog, expected)
        expected = self.move_dialog(dialog, 75, 75)
        self.button(dialog, "Cancel").invoke()
        self.assertEqual(load_preferences()["preferences_window_location"], expected)

        dialog = self.open_dialog()
        self.assert_position(dialog, expected)
        expected = self.move_dialog(dialog, 110, 110)
        dialog.tk.call(dialog.protocol("WM_DELETE_WINDOW"))
        self.assertEqual(load_preferences()["preferences_window_location"], expected)
        self.app._on_close()
        self.app = self.launch()
        dialog = self.open_dialog()
        self.assert_position(dialog, expected)
        self.button(dialog, "Cancel").invoke()

    def test_disabled_setting_ignores_and_does_not_update_saved_location(self):
        stored = {"x": 40, "y": 40}
        self.app.preferences.update(remember_window_location=False, preferences_window_location=stored)
        save_preferences(self.app.preferences)
        dialog = self.open_dialog()
        self.move_dialog(dialog, 80, 80)
        self.button(dialog, "Cancel").invoke()
        self.assertEqual(load_preferences()["preferences_window_location"], stored)
        dialog = self.open_dialog()
        self.assertNotEqual((dialog.winfo_x(), dialog.winfo_y()), (80, 80))
        self.button(dialog, "Cancel").invoke()


if __name__ == "__main__":
    unittest.main()
