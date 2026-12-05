"""Window logo (icon.png) is applied on startup."""
from test_gui_editor_undo import ready_app

def test_main_window_has_logo_icon(tmp_path):
    app = ready_app(tmp_path)
    icon = getattr(app, "_icon_image", None)
    assert icon is not None, "no _icon_image kept (iconphoto needs a live reference)"
    assert icon.width() > 0 and icon.height() > 0
    app.destroy()
