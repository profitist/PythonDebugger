# import types
# import pathlib
# import pytest
# import tkinter as tk
# from app import DebuggerApp
#
#
# def test_load_file_sets_text_and_state(app_instance, tmp_path):
#     app: DebuggerApp = app_instance
#     p = tmp_path / "sample.py"
#     p.write_text("""
# # sample
# x = 1
# x = x + 2
# """.lstrip("\n"), encoding="utf-8")
#
#     app._load_file(str(p))
#
#     assert app.current_file == str(p)
#     text = app.code_text.get("1.0", tk.END).rstrip("\n")
#     assert "x = 1" in text
#     assert "x = x + 2" in text
#
#
# def test_gutter_toggle_breakpoint_calls_engine(
#         app_instance, monkeypatch, tmp_path
# ):
#     app: DebuggerApp = app_instance
#
#     # Prepare a small buffer with a few lines
#     p = tmp_path / "gutter.py"
#     p.write_text("""
# # gutter
# print('a')
# print('b')
# """.lstrip("\n"), encoding="utf-8")
#     app._load_file(str(p))
#
#     # Monkeypatch engine methods to capture calls
#     calls = {"set": [], "clear": []}
#
#     def fake_set(fp, ln):
#         calls["set"].append((fp, ln))
#
#     def fake_clear(fp, ln):
#         calls["clear"].append((fp, ln))
#
#     monkeypatch.setattr(app.debugger, "set_breakpoint", fake_set)
#     monkeypatch.setattr(app.debugger, "clear_breakpoint", fake_clear)
#
#     # Force layout updates to get line metrics
#     app.update_idletasks()
#     app._redraw_gutter()
#
#     # Click approximately at line 2 in gutter
#     dli = app.code_text.dlineinfo("2.0")
#     assert dli is not None
#     y = dli[1] + dli[3] // 2
#
#     class E:  # minimal event stub
#         def __init__(self, y):
#             self.y = y
#
#     app._on_gutter_click(E(y))
#
#     # Breakpoint should be registered
#     assert 2 in app.breakpoints
#     assert any(ln == 2 for (fp, ln) in calls["set"])
#
#     # Clicking again removes breakpoint
#     app._on_gutter_click(E(y))
#     assert 2 not in app.breakpoints
#     assert any(ln == 2 for (fp, ln) in calls["clear"])
#
#
# def test_theme_colors_applied(app_instance):
#     app: DebuggerApp = app_instance
#     # Check some colors applied
#     assert app.code_text.cget("bg") == app.colors["code_bg"]
#     assert app.code_text.cget("fg") == app.colors["code_fg"]
