"""Layout and reachability checks after the Output-section realignment."""
import os

import pytest

from test_engine import gui_app_or_skip


def ready_app():
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    app = gui_app_or_skip()
    for _ in range(20):
        app.update()
    return app


def test_status_text_shows_latest_message():
    app = ready_app()
    assert hasattr(app, "status_text")
    app.status.set("Layout check message")
    for _ in range(10):
        app.update()
    assert "Layout check message" in app.status_text.get("1.0", "end")
    app.destroy()


def test_page_preview_is_promoted_to_output():
    app = ready_app()
    assert hasattr(app, "page_preview_btn")
    assert app.page_preview_btn.winfo_rootx() > 0
    app.destroy()


def test_primary_buttons_are_ordered_and_on_screen():
    app = ready_app()
    screen_w = app.winfo_screenwidth()
    screen_h = app.winfo_screenheight()
    widgets = (app.insert_btn, app.save_btn, app.saveas_btn,
               app.more_btn, app.status_text, app.page_preview_btn)
    for widget in widgets:
        x, y = widget.winfo_rootx(), widget.winfo_rooty()
        assert x >= 0 and y >= 0
        assert x < screen_w and y < screen_h
    positions = [app.insert_btn.winfo_x(), app.save_btn.winfo_x(),
                 app.saveas_btn.winfo_x(), app.more_btn.winfo_x()]
    assert positions == sorted(positions)
    app.destroy()


def test_undo_redo_shortcuts_are_bound():
    app = ready_app()
    assert app.bind("<Control-z>")
    assert app.bind("<Control-y>")
    app.destroy()
