"""Tests for the compact Code style section and wider preview pane."""
import os

import pytest

from test_engine import gui_app_or_skip


def ready_app(tmp_path):
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("no display available")
    os.environ["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    os.environ["APPDATA"] = str(tmp_path / "appdata")
    app = gui_app_or_skip()
    for _ in range(30):
        app.update()
    return app


def test_code_style_uses_two_rows(tmp_path):
    app = ready_app(tmp_path)
    rows = set()
    for child in app.style_frame.winfo_children():
        info = child.grid_info()
        if "row" in info:
            rows.add(int(info["row"]))
    assert len(rows) <= 2, rows
    app.destroy()


def test_preview_pane_is_wider_than_code_pane(tmp_path):
    app = ready_app(tmp_path)
    assert app.right_pane.winfo_width() > app.left_pane.winfo_width()
    app.destroy()


def test_browse_is_grouped_with_log_and_page_preview(tmp_path):
    app = ready_app(tmp_path)
    parent = app.browse_out_btn.winfo_parent()
    assert parent == app.log_btn.winfo_parent()
    assert parent == app.page_preview_btn.winfo_parent()
    app.destroy()


def test_log_box_aligns_with_preview_scrollbar(tmp_path):
    app = ready_app(tmp_path)
    log_right = app.status_text.winfo_rootx() + app.status_text.winfo_width()
    scroll_right = (app.preview_scrollbar.winfo_rootx()
                    + app.preview_scrollbar.winfo_width())
    assert abs(log_right - scroll_right) <= 2, (log_right, scroll_right)
    app.destroy()


def test_output_row2_order_and_log_alignment(tmp_path):
    app = ready_app(tmp_path)
    order = [app.browse_out_btn.winfo_x(), app.page_preview_btn.winfo_x(),
             app.log_btn.winfo_x()]
    assert order == sorted(order), order
    assert (app.status_text.grid_info()["row"]
            == app.out_entry.grid_info()["row"])
    app.destroy()


def test_reset_has_group_gap(tmp_path):
    app = ready_app(tmp_path)
    info = app.reset_settings_btn.grid_info()
    left_pad = int(info["padx"][0])
    assert left_pad >= 12, info
    app.destroy()


def test_preview_actions_are_on_one_row(tmp_path):
    app = ready_app(tmp_path)
    rows = {int(btn.grid_info()["row"]) for btn in app.preview_action_btns}
    assert rows == {0}, rows
    screen_w = app.winfo_screenwidth()
    screen_h = app.winfo_screenheight()
    for btn in app.preview_action_btns:
        x, y = btn.winfo_rootx(), btn.winfo_rooty()
        assert 0 <= x < screen_w and 0 <= y < screen_h
    app.destroy()
