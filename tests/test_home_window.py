"""Regression tests for the fixed, content-sized Media Tools home window."""
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from audiobook_app import AudioBookApp


class HomeWindowTests(unittest.TestCase):
    def setUp(self):
        preferences = {
            "remember_window_location": True,
            "window_location": {"x": 0, "y": 0},
        }
        try:
            with patch("audiobook_app.load_preferences", return_value=preferences):
                self.app = AudioBookApp()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.app.destroy)
        self.app.update()

    def assert_home_fits(self):
        app = self.app
        app.update()
        width, height = app._home_size
        self.assertEqual(app.minsize(), (width, height))
        self.assertEqual(app.maxsize(), (width, height))
        self.assertEqual(app.resizable(), (0, 0))
        modal_page = app.current_page
        self.assertGreaterEqual(height, modal_page.winfo_reqheight())
        self.assertGreaterEqual(width, modal_page.winfo_reqwidth())
        self.assertEqual((app.winfo_width(), app.winfo_height()), (width, height))
        cards = next(child for child in modal_page.winfo_children() if isinstance(child, ttk.Frame))
        buttons = [button for card in cards.winfo_children() for button in card.winfo_children()
                   if isinstance(button, ttk.Button)]
        self.assertEqual(len(buttons), 4)
        for button in buttons:
            self.assertEqual(button.cget("text"), "Open")
            self.assertTrue(button.winfo_ismapped())
            self.assertGreaterEqual(button.winfo_height(), button.winfo_reqheight())
        footer = modal_page.winfo_children()[-1]
        self.assertTrue(footer.winfo_ismapped())
        self.assertLessEqual(footer.winfo_y() + footer.winfo_height(), height)

    def test_application_title(self):
        self.assertEqual(self.app.title(), "Audiobook Combiner and Metadata Fixer")

    def test_open_home_and_prevent_excessive_resize(self):
        self.assert_home_fits()
        self.app.geometry("850x620")
        self.assert_home_fits()
        self.app.geometry("1200x1100")
        self.assert_home_fits()

    def test_workflows_remain_resizable_and_home_resets(self):
        app = self.app
        app.start_subtitle_workflow()
        app.update()
        self.assertIsNone(app._home_size)
        self.assertEqual(app.resizable(), (1, 1))
        self.assertEqual(app.minsize(), (850, 620))
        self.assertEqual(app.maxsize(), app._workflow_maxsize)
        app.geometry("1100x800")
        app.update()
        app.show_home()
        self.assert_home_fits()
        app.start_chapter_workflow()
        app.update()
        self.assertEqual(app.resizable(), (1, 1))
        app.show_home()
        self.assert_home_fits()


if __name__ == "__main__":
    unittest.main()
