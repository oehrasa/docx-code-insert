#!/usr/bin/env python3
"""Graphical front-end for insert_highlighted_code.py.

Usage:
  python3 insert_code_gui.py

Requires: pip install lxml pygments tkinterdnd2
(tkinter is built into Python; tkinterdnd2 enables file drag & drop)
"""
import ast
import collections
import datetime
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import threading
import tkinter as tk

from lxml import etree
from tkinter import simpledialog
from PIL import Image, ImageTk
from pygments.token import Token
from tkinter import (colorchooser, filedialog, messagebox, ttk,
                     font as tkfont)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import insert_highlighted_code as engine  # noqa: E402

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DND_AVAILABLE = True
except ImportError:  # drag & drop simply stays disabled
    DND_AVAILABLE = False


def config_path():
    """Per-user JSON settings file, platform appropriate."""
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    elif system == "Darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.join(os.path.expanduser("~"), ".config"))
    return os.path.join(base, "insert-code", "settings.json")


def load_settings():
    try:
        with open(config_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_settings(data):
    try:
        path = config_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass  # failing to remember settings must never break the tool


def erase_settings():
    try:
        os.remove(config_path())
    except OSError:
        pass


def reset_settings():
    erase_settings()


def _normalize_newlines(text):
    """Normalize CRLF and CR to LF."""
    return str(text).replace(chr(13)+chr(10), chr(10)).replace(chr(13), chr(10))


def default_font():
    """Pick a monospace font that ships with the current OS."""
    system = platform.system()
    if system == "Windows":
        return "Consolas"
    if system == "Darwin":
        return "Menlo"
    return "DejaVu Sans Mono"


VERSION = "1.14.0"
LAYOUT_VERSION = 3
LARGE_DOC_LIMIT = 1500
HIGHLIGHT_MARGIN = 200

# IDLE-like editor colours, applied through Pygments token types.
EDITOR_COLORS = {
    Token.Keyword: "#ff7700",
    Token.Name.Function: "#0000ff",
    Token.Name.Class: "#00a0a0",
    Token.Name.Builtin: "#900090",
    Token.Literal.String: "#008000",
    Token.Literal.Number: "#ff4500",
    Token.Comment: "#ff0000",
    Token.Operator: "#000000",
    Token.Punctuation: "#000000",
    Token.Text: "#000000",
}

KEYWORDS = {
    "python": ["def", "class", "return", "import", "from", "if", "elif", "else",
               "for", "while", "in", "not", "and", "or", "try", "except", "pass",
               "self", "print", "len", "str", "int", "isinstance"],
    "c": ["int", "char", "float", "void", "return", "if", "else", "for", "while",
          "include", "define", "struct", "const"],
    "cpp": ["auto", "class", "public", "private", "return", "if", "else", "for",
            "while", "include", "namespace", "template", "struct", "void"],
    "java": ["public", "private", "class", "static", "void", "return", "if", "else",
             "for", "while", "new", "import", "package", "int", "String"],
    "javascript": ["function", "const", "let", "var", "return", "if", "else", "for",
                   "while", "class", "new", "import", "export", "async", "await"],
    "sql": ["SELECT", "FROM", "WHERE", "INSERT", "UPDATE", "DELETE", "JOIN",
            "GROUP", "ORDER", "CREATE", "TABLE", "NULL"],
}

LANGUAGES = ["python", "c", "cpp", "java", "javascript", "typescript",
             "html", "css", "sql", "bash", "json", "xml", "ruby",
             "php", "go", "rust"]
EXT_LANG = {
    ".py": "python", ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp",
    ".java": "java", ".js": "javascript", ".ts": "typescript",
    ".html": "html", ".css": "css", ".sql": "sql", ".sh": "bash",
    ".json": "json", ".xml": "xml", ".rb": "ruby", ".php": "php",
    ".go": "go", ".rs": "rust",
}


class Tooltip:
    """Small hover help for a widget."""

    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.window = None
        self.after_id = None
        self.pending_xy = None
        widget.bind("<Enter>", self.schedule_show)
        widget.bind("<Leave>", self.hide)

    def schedule_show(self, event=None):
        """Delay showing so passing over a menu cannot flash a tooltip."""
        self.hide()
        x = getattr(event, "x_root", 0)
        y = getattr(event, "y_root", 0)
        if x <= 0 or y <= 0:
            x, y = self.widget.winfo_pointerx(), self.widget.winfo_pointery()
        if x <= 0 or y <= 0:
            return
        self.pending_xy = (x, y)
        try:
            self.after_id = self.widget.after(350, self.show)
        except Exception:
            self.show()

    def show(self, event=None):
        self.after_id = None
        if self.window is not None:
            return
        if self.pending_xy:
            x, y = self.pending_xy
        else:
            x = getattr(event, "x_root", 0)
            y = getattr(event, "y_root", 0)
        if x <= 0 or y <= 0:
            return
        x += 16
        y += 18

        # Create hidden: a fresh Toplevel would otherwise flash at (0,0)
        # before wm_geometry is applied.
        self.window = tk.Toplevel(self.widget)
        self.window.withdraw()
        self.window.wm_overrideredirect(True)
        label = tk.Label(self.window, text=self.text, justify="left",
                         wraplength=320, background="#ffffe0", relief="solid",
                         borderwidth=1, font=("TkDefaultFont", 9), padx=5, pady=3)
        label.pack()
        self.window.update_idletasks()

        width = self.window.winfo_reqwidth()
        height = self.window.winfo_reqheight()
        screen_x = self.widget.winfo_screenwidth()
        screen_y = self.widget.winfo_screenheight()
        if x + width > screen_x:
            x = max(0, screen_x - width - 4)
        if y + height > screen_y:
            y = max(0, screen_y - height - 4)
        self.window.wm_geometry("+%d+%d" % (x, y))
        self.window.deiconify()

    def hide(self, event=None):
        if self.after_id is not None:
            try:
                self.widget.after_cancel(self.after_id)
            except Exception:
                pass
            self.after_id = None
        self.pending_xy = None
        if self.window is not None:
            self.window.destroy()
            self.window = None


def _remove_noise_occurrences(lines, noise):
    """Remove exactly the marked occurrences: `noise` is [(stripped text, nth occurrence)].
    Equal lines elsewhere in the block are kept."""
    wanted = set(noise)
    seen = {}
    out = []
    for line in lines:
        key = line.strip()
        seen[key] = seen.get(key, 0) + 1
        if (key, seen[key]) in wanted:
            continue
        out.append(line)
    return out


class App(TkinterDnD.Tk if DND_AVAILABLE else tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Insert Highlighted Code into DOCX")
        try:
            self._icon_image = tk.PhotoImage(
                file=os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png"))
            self.iconphoto(True, self._icon_image)
        except Exception:
            self._icon_image = None  # logo is decorative; never block startup
        self.geometry("1120x680")
        self.minsize(900, 560)

        self.rows = []           # (body_index, text, is_image) for every element
        self.display_rows = []   # body indexes actually shown in the preview
        self.selected = None
        self.multi_selection = set()  # Ctrl+click paragraph indexes
        self.search_hits = []
        self.hit_pos = -1
        self.last_output = None   # path written by the most recent insert/edit
        self._loaded_doc_path = ""  # document currently loaded in the GUI
        self.code_block_target = None  # (start, count) of a block being edited
        self.ghost_word = ""
        self._run_result = None
        self._run_poll_after = None
        self._token_cache = collections.OrderedDict()
        self._gutter_line_count = None
        self._editor_after = None
        self._highlight_pending = False
        self._highlight_next_line = 1
        self.para_info = {}           # index -> style/numId info for preview badges
        self.code_flags = set()       # indexes of inserted code-block paragraphs
        self.folded_rows = {}         # display line -> first index of folded block
        self.expanded_blocks = set()  # blocks forced open while folding is on
        self.history = []             # snapshots for Undo
        self.redo_stack = []          # snapshots for Redo
        self.log_history = []         # timestamped status messages
        self.tooltips = {}            # widget -> help text
        self._settings_ready = False
        self._syntax_after = None

        # Dock the button bar first so it can never be clipped.
        self._build_bottom()
        self._build_main()

        # Restore preferences (theme first, then any custom background).
        saved = load_settings()
        self.theme_var.set(saved.get("theme", "Editor (Geany-like)"))
        self._on_theme()
        self.font_var.set(saved.get("font", default_font()))
        self.lang_var.set(saved.get("language", "python"))
        self.place_var.set(saved.get("placement", "after"))
        self.size_var.set(str(saved.get("size", 10)))
        if saved.get("background"):
            self.bg_var.set(saved["background"])
        self.mode_var.set(saved.get("mode", "backup"))
        self.backup_var.set(bool(saved.get("backup", True)))
        self.skip_var.set(bool(saved.get("hide_blanks", False)))
        self.fold_var.set(bool(saved.get("fold", False)))
        self.editor_highlight_var = tk.BooleanVar(
            value=bool(saved.get("editor_highlight", True)))
        self.editor_lines_var = tk.BooleanVar(
            value=bool(saved.get("editor_lines", True)))
        self.editor_autopair_var = tk.BooleanVar(
            value=bool(saved.get("editor_autopair", True)))
        self.editor_indent_var = tk.IntVar(value=int(saved.get("editor_indent", 4)))
        self.editor_run_var = tk.BooleanVar(value=bool(saved.get("editor_run", True)))
        self.editor_ghost_var = tk.BooleanVar(
            value=bool(saved.get("editor_ghost", saved.get("editor_autocomplete", False))))
        self.preview_highlight_var = tk.BooleanVar(
            value=bool(saved.get("preview_highlight", True)))
        try:
            self.context_lines_var = tk.IntVar(value=int(saved.get("context_lines", 2)))
        except (TypeError, ValueError):
            self.context_lines_var = tk.IntVar(value=2)
        self._configure_editor_tags()
        self._apply_editor_settings()
        self.rebuild_preview()
        try:
            self.preview_zoom_var.set(int(saved.get("preview_zoom", 9)))
        except (TypeError, ValueError):
            self.preview_zoom_var.set(9)
        self._apply_preview_zoom()
        self._last_doc_dir = saved.get("last_doc_dir") or None
        self._last_code_dir = saved.get("last_code_dir") or None
        self._restore_view(saved)
        self.after_idle(self._apply_default_pane_split)

        # Persist changes made after startup.
        for var in (self.theme_var, self.font_var, self.lang_var, self.place_var,
                    self.size_var, self.bg_var, self.mode_var, self.backup_var,
                    self.out_var, self.fold_var, self.skip_var,
                    self.preview_zoom_var, self.editor_highlight_var,
                    self.editor_lines_var, self.editor_autopair_var,
                    self.editor_ghost_var, self.preview_highlight_var,
                    self.context_lines_var, self.editor_indent_var,
                    self.editor_run_var):
            var.trace_add("write", lambda *_: self.save_settings())
        self.status.trace_add("write", lambda *_: self._on_status_changed())
        self._update_code_block_state()
        self._on_status_changed()
        self._settings_ready = True

        if DND_AVAILABLE:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self.on_drop)
        for sequence, command in (
                ("<Control-s>", lambda e: self.save()),
                ("<Control-Shift-S>", lambda e: self.save_as()),
                ("<Control-r>", lambda e: self.reload_document()),
                ("<Control-f>", lambda e: self._focus_search()),
                ("<Control-z>", lambda e: self._maybe_document_undo()),
                ("<Control-y>", lambda e: self._maybe_document_redo()),
                ("<Control-Shift-Z>", lambda e: self._maybe_document_redo())):
            self.bind(sequence, command)
        self._schedule_syntax_check()
        self._update_action_states()

    def _focus_in_text_input(self):
        """True only when focus is inside an EDITABLE text-entry widget.

        Read-only text (preview/log/run-output, state != normal) does not block
        document undo/redo. Editable: Text with state normal, Entry, Combobox, Spinbox.
        """
        widget = self.focus_get()
        if widget is None:
            return False
        try:
            cls = widget.winfo_class()
        except Exception:
            return False
        if cls in ("Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox", "TkSpinbox"):
            return True
        if cls == "Text":
            try:
                return str(widget.cget("state")) == "normal"
            except Exception:
                return True
        return False

    def _maybe_document_undo(self):
        """Document undo fires only when no text input has focus."""
        if self._focus_in_text_input():
            return
        self.undo()

    def _maybe_document_redo(self):
        """Document redo fires only when no text input has focus."""
        if self._focus_in_text_input():
            return
        self.redo()

    def _restore_view(self, saved):
        geometry = saved.get("geometry")
        match = re.match(r"^(\d+)x(\d+)([+-]\d+)([+-]\d+)$", geometry or "")
        if match:
            width, height = int(match.group(1)), int(match.group(2))
            if (900 <= width <= self.winfo_screenwidth()
                    and 560 <= height <= self.winfo_screenheight()):
                self.geometry(geometry)
        self._sash_restored = False
        sash = saved.get("sash") if saved.get("layout_version", 1) >= LAYOUT_VERSION else None
        panes = getattr(self, "panes", None)
        if panes is not None and isinstance(sash, list):
            try:
                for i, value in enumerate(sash[:max(0, len(panes.panes()) - 1)]):
                    panes.sashpos(i, int(value))
                self._sash_restored = True
            except Exception:
                pass

    def _apply_default_pane_split(self):
        if getattr(self, "_sash_restored", False):
            return
        sashpos = getattr(self.panes, "sashpos", None)
        if sashpos is None:
            return
        width = self.panes.winfo_width()
        if width > 100:
            sashpos(0, int(width * 0.38))

    def _tip(self, widget, text):
        self.tooltips[widget] = text
        Tooltip(widget, text)
        return widget

    def _on_status_changed(self):
        message = self.status.get().strip()
        if not message:
            return
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_history.append("%s  %s" % (stamp, message))
        if hasattr(self, "status_text"):
            self.status_text.configure(state="normal")
            self.status_text.delete("1.0", "end")
            self.status_text.insert("1.0", message)
            self.status_text.configure(state="disabled")
        self._update_action_states()

    def show_log(self):
        top = tk.Toplevel(self)
        top.title("Session log")
        top.geometry("700x360")
        top.transient(self)
        frame = ttk.Frame(top, padding=10)
        frame.pack(fill="both", expand=True)
        top.log_text = tk.Text(frame, wrap="word", font=("TkDefaultFont", 9))
        sb = ttk.Scrollbar(frame, orient="vertical", command=top.log_text.yview)
        top.log_text.configure(yscrollcommand=sb.set)
        top.log_text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        top.log_text.insert("1.0", "\n".join(self.log_history))
        top.log_text.configure(state="disabled")

        bar = ttk.Frame(top, padding=10)
        bar.pack(fill="x")

        def clear():
            self.log_history.clear()
            self.status.set("Log cleared")
            top.log_text.configure(state="normal")
            top.log_text.delete("1.0", "end")
            top.log_text.insert("1.0", "\n".join(self.log_history))
            top.log_text.configure(state="disabled")

        def copy():
            self.clipboard_clear()
            self.clipboard_append("\n".join(self.log_history))

        top.clear_log = clear
        top.copy_log = copy
        ttk.Button(bar, text="Clear", command=clear).pack(side="left")
        ttk.Button(bar, text="Copy", command=copy).pack(side="left", padx=8)
        ttk.Button(bar, text="Close", command=top.destroy).pack(side="left")

    def change_preview_zoom(self, delta):
        value = max(7, min(14, self.preview_zoom_var.get() + delta))
        self.preview_zoom_var.set(value)
        self._apply_preview_zoom()

    def _apply_preview_zoom(self):
        if not hasattr(self, "preview"):
            return
        size = max(7, min(14, self.preview_zoom_var.get()))
        self.preview.configure(font=("TkDefaultFont", size))
        self.preview.tag_configure("gutter", foreground="#888888",
                                   font=("TkDefaultFont", size))
        self.preview.tag_configure("image", foreground="#8a5000",
                                   font=("TkDefaultFont", size, "bold"))
        self.preview.tag_configure("blank", foreground="#aaaaaa",
                                   font=("TkDefaultFont", size, "italic"))
        self.preview.tag_configure("code", foreground="#1a5fb4",
                                   font=("TkDefaultFont", size, "bold"))
        for tag in ("match", "current", "multi"):
            self.preview.tag_configure(tag, font=("TkDefaultFont", size))

    def show_about(self):
        top = tk.Toplevel(self)
        top.title("About — Insert Highlighted Code")
        top.geometry("420x220")
        top.transient(self)
        top.about_text = tk.Text(top, wrap="word", padx=14, pady=14,
                                 font=("TkDefaultFont", 10))
        top.about_text.insert(
            "1.0",
            "Insert Highlighted Code into DOCX\n"
            "Version %s\n\n"
            "Cross-platform editor for lab reports: highlighted code blocks,\n"
            "headings and lists, table cells, backups and undo/redo.\n\n"
            "MIT License — see LICENSE." % VERSION)
        top.about_text.configure(state="disabled")
        top.about_text.pack(fill="both", expand=True)
        ttk.Button(top, text="Close", command=top.destroy).pack(pady=8)

    def _update_code_block_state(self):
        if getattr(self, "code_block_target", None):
            self.insert_btn.configure(text="Replace block")
        else:
            self.insert_btn.configure(text="Insert code")

    def _update_action_states(self):
        doc = self.doc_var.get().strip()
        has_doc = bool(doc) and os.path.isfile(doc)
        has_code = bool(self.code_text.get("1.0", "end-1c").strip())

        def state(widget, enabled):
            widget.configure(state="normal" if enabled else "disabled")

        state(self.insert_btn, has_doc and has_code)
        state(self.save_btn, has_doc)
        state(self.saveas_btn, has_doc)
        for key, enabled in (
                ("refresh", has_doc),
                ("open", has_doc),
                ("preview", has_code),
                ("undo", bool(self.history)),
                ("redo", bool(self.redo_stack)),
                ("restore", bool(has_doc and os.path.isfile(doc + ".bak"))),
        ):
            self.more_menu.entryconfigure(
                self.menu_index[key], state="normal" if enabled else "disabled")

    def _focus_search(self):
        if getattr(self, "search_entry", None) is not None:
            self.search_entry.focus_set()
            self.search_entry.select_range(0, "end")

    def destroy(self):
        """Cancel pending timers and save view settings before closing."""
        try:
            self.save_settings()
        except Exception:
            pass
        for attr in ("_syntax_after", "_editor_after", "_highlight_after",
                     "_run_poll_after", "after_id"):
            pending = getattr(self, attr, None)
            if pending is not None:
                try:
                    self.after_cancel(pending)
                except Exception:
                    pass
                setattr(self, attr, None)
        super().destroy()

    # ---------- layout ----------

    def _build_main(self):
        main = ttk.Frame(self, padding=(10, 6, 10, 4))
        main.pack(fill="both", expand=True)

        self.panes = main
        main.columnconfigure(0, weight=35, uniform="columns")
        main.columnconfigure(1, weight=65, uniform="columns")
        main.rowconfigure(0, weight=1)
        main.rowconfigure(1, weight=0)
        main.rowconfigure(2, weight=0)

        left = ttk.Frame(main, padding=(4, 0, 8, 0))
        right = ttk.Frame(main, padding=(8, 0, 4, 0))
        self.left_pane, self.right_pane = left, right
        left.grid(row=0, column=0, sticky="nsew")
        right.grid(row=0, column=1, sticky="nsew")

        self._build_doc_frame(left)
        self._build_code_frame(left)
        self._build_preview_frame(right)
        self._build_style_frame(main)
        self._build_output_frame(main)

    def _build_doc_frame(self, parent):
        f = ttk.LabelFrame(parent, text=" 1 · Word document ", padding=6)
        f.pack(fill="x")
        self.doc_var = tk.StringVar()
        self.doc_entry = ttk.Entry(f, textvariable=self.doc_var, width=28)
        self.doc_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.doc_entry.bind("<Return>", self._open_document_from_entry)
        self.doc_entry.bind("<FocusOut>", self._open_document_from_entry)
        ttk.Button(f, text="Browse…", command=self.browse_doc).pack(side="left")
        self.pdf_view = None
        self.pdf_button = ttk.Button(f, text="PDF source…", command=self.open_pdf_source)
        self.pdf_button.pack(side="left", padx=(6, 0))
        self._tip(self.pdf_button, "Show a PDF in the preview: its code blocks become clickable, "
                                   "double-click one to load it into the code box. The PDF is never changed.")

    def _build_code_frame(self, parent):
        f = ttk.LabelFrame(parent, text=" 2 · Python code — paste here or load a .py file ",
                           padding=6)
        f.pack(fill="both", expand=True, pady=(8, 0))

        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Language:").pack(side="left")
        self.lang_var = tk.StringVar(value="python")
        ttk.Combobox(bar, textvariable=self.lang_var, values=LANGUAGES,
                     width=11, state="readonly").pack(side="left", padx=(4, 8))
        self._tip(ttk.Button(bar, text="Load file…", command=self.load_code_file),
                  "Load a source file into the code box; language is detected from its extension"
                  ).pack(side="left")
        self._tip(ttk.Button(bar, text="From PDF…", command=self.import_code_from_pdf),
                  "Find the code blocks in a PDF and load one into the code box (PDFs are only read)"
                  ).pack(side="left", padx=(6, 0))
        self._tip(ttk.Button(bar, text="Clear", command=self.clear_code),
                  "Empty the code box").pack(side="left", padx=6)
        self.run_btn = self._tip(ttk.Button(bar, text="Run", command=self.run_code),
                                 "Run the current Python code in a temporary directory")
        self.run_output_frame = ttk.LabelFrame(f, text="Run output", padding=4)
        self.run_output_text = tk.Text(self.run_output_frame, height=4, wrap="none",
                                      font=(default_font(), 9), padx=6, pady=4,
                                      state="disabled")
        self.run_output_sb = ttk.Scrollbar(self.run_output_frame, orient="vertical",
                                           command=self.run_output_text.yview)
        self.run_output_text.configure(yscrollcommand=self.run_output_sb.set)
        self.run_output_text.pack(side="left", fill="both", expand=True)
        self.run_output_sb.pack(side="right", fill="y")

        wrap = ttk.Frame(f)
        wrap.pack(fill="both", expand=True)
        self.gutter_text = tk.Text(wrap, width=4, height=8, wrap="none",
                                   font=(default_font(), 10), background="#f0f0f0",
                                   relief="flat", padx=4, pady=6, takefocus=0)
        self.gutter_text.configure(state="disabled")
        self.code_text = tk.Text(wrap, wrap="none", font=(default_font(), 10),
                                 undo=True, width=45, height=8, padx=8, pady=6)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self._on_code_scroll)
        self.code_scrollbar = sb
        self.code_text.configure(yscrollcommand=self._on_code_yscroll)
        hsb = ttk.Scrollbar(wrap, orient="horizontal", command=self.code_text.xview)
        self.code_hscroll = hsb
        self.code_text.configure(xscrollcommand=hsb.set)

        self.gutter_text.pack(side="left", fill="y")
        self.code_text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        hsb.pack(side="bottom", fill="x")

        self.code_text.bind("<KeyRelease>", self._on_code_editor_key)
        self.code_text.bind("<<Modified>>", self._on_text_modified)
        self.code_text.bind("<ButtonRelease>", lambda e: (self._update_current_line(),
                                                         self._update_bracket_match()))
        self.code_text.bind("<Return>", self._auto_indent)
        self.code_text.bind("<BackSpace>", self._smart_backspace)
        self.code_text.bind("<Key>", self._auto_pair)
        self.code_text.bind("<Tab>", self._accept_ghost)
        self.code_text.bind("<Shift-Tab>", self._unindent_selection)
        self.code_text.bind("<Escape>", self._dismiss_ghost)
        self.code_text.bind("<Control-slash>", self._toggle_comment)
        self.code_text.bind("<Control-f>", self._find_in_code_prompt)
        self.code_text.bind("<Control-g>", self._goto_line_prompt)
        self.code_text.bind("<<Paste>>", self._paste_code)
        self.code_text.bind("<Button-3>", self._show_code_menu)
        self.code_menu = tk.Menu(self.code_text, tearoff=0)
        self.code_menu.add_command(label="Import code from PDF…", command=self.import_code_from_pdf)
        self.lang_var.trace_add("write", lambda *_: self._on_language_changed())

        info = ttk.Frame(f)
        info.pack(fill="x", pady=(6, 0))
        self.code_source = tk.StringVar(value="Source: none")
        self.syntax_var = tk.StringVar(value="Syntax: empty")
        self.code_position_var = tk.StringVar(value="Ln 1, Col 1")
        self._tip(ttk.Label(info, textvariable=self.code_source, foreground="#666666"),
                  "Where the code in the box came from").pack(side="left")
        self._tip(ttk.Label(info, textvariable=self.code_position_var,
                            foreground="#666666"),
                  "Current cursor position").pack(side="left", padx=(12, 0))
        self.syntax_label = ttk.Label(info, textvariable=self.syntax_var)
        self._tip(self.syntax_label,
                  "Python syntax is checked live; other languages are not checked"
                  ).pack(side="right")
        self.syntax_label.bind("<Button-1>", self._syntax_clicked)

    def _build_preview_frame(self, parent):
        f = ttk.LabelFrame(parent, text=" 3 · Insertion point — click a paragraph ",
                           padding=6)
        f.pack(fill="both", expand=True)

        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Find:").pack(side="left")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh_matches())
        self.search_entry = ttk.Entry(bar, textvariable=self.search_var, width=22)
        self._tip(self.search_entry,
                  "Search paragraph text or type a paragraph number").pack(
                      side="left", padx=(4, 4))
        self.search_entry.bind("<Return>", lambda *_: self.find_next(1))
        self._tip(ttk.Button(bar, text="◀", width=3,
                             command=lambda: self.find_next(-1)),
                  "Previous match (or press Enter in Find for next)"
                  ).pack(side="left")
        self._tip(ttk.Button(bar, text="▶", width=3,
                             command=lambda: self.find_next(1)),
                  "Next match").pack(side="left")

        self.preview_zoom_var = tk.IntVar(value=9)
        self.zoom_out_btn = self._tip(
            ttk.Button(bar, text="-", width=2,
                       command=lambda: self.change_preview_zoom(-1)),
            "Make the preview text smaller")
        self.zoom_out_btn.pack(side="left", padx=(12, 2))
        self.zoom_in_btn = self._tip(
            ttk.Button(bar, text="+", width=2,
                       command=lambda: self.change_preview_zoom(1)),
            "Make the preview text larger")
        self.zoom_in_btn.pack(side="left")

        ttk.Label(bar, text="Insert:").pack(side="left", padx=(12, 4))
        self.place_var = tk.StringVar(value="after")
        self.place_box = self._tip(
            ttk.Combobox(bar, textvariable=self.place_var,
                         values=("after", "before", "replace"), width=8, state="readonly"),
            "Insert new content after or before the clicked paragraph; choose Replace to overwrite the clicked paragraph")
        self.place_box.pack(side="left")
        self.fold_var = tk.BooleanVar(value=False)
        self.fold_check = self._tip(
            ttk.Checkbutton(bar, text="Fold code", variable=self.fold_var,
                            command=self._on_fold_changed),
            "Collapse inserted code blocks in this preview only")
        self.fold_check.pack(side="left", padx=(10, 0))
        self.skip_var = tk.BooleanVar(value=False)
        self.skip_check = self._tip(
            ttk.Checkbutton(bar, text="Hide", variable=self.skip_var,
                            command=self.rebuild_preview),
            "Hide empty paragraphs in this preview only")
        self.skip_check.pack(side="left", padx=(8, 0))

        options = ttk.Frame(f)
        options.pack(fill="x", pady=(0, 6))
        self.preview_action_btns = []
        specs = (
                ("Edit block", 10, self.edit_code_block,
                 "Load the clicked code block into the editor; Insert code then replaces it"),
                ("Match head", 10, self.match_previous_heading,
                 "Connect the selected heading to the previous heading's list"),
                ("Fix heads", 9, self.fix_heading_lists,
                 "Unify every heading style onto one numbering list"),
                ("Copy style", 10, self.copy_style_to_selected,
                 "Apply the selected paragraph's style to Ctrl+click selections"),
                ("Table cell", 10, self.open_table_cell,
                 "Edit or insert code next to a paragraph inside a table"),
        )
        for column, (label, width, command, tip) in enumerate(specs):
            button = self._tip(ttk.Button(options, text=label, width=width,
                                          command=command), tip)
            button.grid(row=0, column=column, sticky="w",
                        padx=(0, 6 if column < len(specs) - 1 else 0))
            self.preview_action_btns.append(button)

        wrap = ttk.Frame(f)
        wrap.pack(fill="both", expand=True)
        self.preview = tk.Text(wrap, wrap="word", font=("TkDefaultFont", 9),
                               height=10, padx=6, pady=4, cursor="hand2")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.preview.yview)
        self.preview_scrollbar = sb
        self.preview.configure(yscrollcommand=sb.set)
        self.preview.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        self.preview.tag_configure("gutter", foreground="#888888")
        self.preview.tag_configure("image", foreground="#8a5000", font=("TkDefaultFont", 9, "bold"))
        self.preview.tag_configure("blank", foreground="#aaaaaa", font=("TkDefaultFont", 9, "italic"))
        self.preview.tag_configure("match", background="#FFF2A8")
        self.preview.tag_configure("current", background="#DDEBF7")
        self.preview.tag_configure("multi", background="#D5F5D5")
        self.preview.tag_configure("code", foreground="#1a5fb4",
                                   font=("TkDefaultFont", 9, "bold"))
        self.preview.tag_raise("current")
        self.preview.bind("<Button-1>", self.on_preview_click)
        self.preview.bind("<Double-Button-1>", self._on_preview_double)
        self.preview.bind("<Button-3>", self._show_preview_menu)
        self.preview_menu = tk.Menu(self.preview, tearoff=0)
        self.preview_menu.add_command(label="Mark selection as code", command=self._mark_preview_as_code)
        self.preview_menu.add_command(label="Not code", command=self._mark_preview_not_code)
        self.preview_menu.add_separator()
        self.preview_menu.add_command(label="Normalize this block…", command=self.normalize_current_block)
        self.preview_menu.add_command(label="Replace", command=self.replace_normalized_block)
        self.preview_menu.add_separator()
        self.preview_menu.add_command(label="Load table text into code box", command=self.load_table_as_code)
        self.preview_menu.add_separator()
        self.preview_menu.add_command(label="Load this PDF block into code box", command=self.edit_code_block)
        self.preview_menu.add_command(label="Save all PDF blocks as files…", command=self.save_pdf_blocks)
        self.preview_menu.add_command(label="Back to the Word document", command=self.close_pdf_source)
        self._manual_code_idx = set()
        self._manual_not_code_idx = set()

        self.context_var = tk.StringVar(value="No paragraph selected")
        self.context_full = ["No paragraph selected", "", ""]
        self.context_font = tkfont.Font(font=("TkDefaultFont", 9))
        line_height = self.context_font.metrics("linespace")
        self.context_frame = ttk.Frame(f, height=line_height * 3 + 8)
        self.context_frame.pack(side="bottom", fill="x", pady=(4, 0))
        self.context_frame.pack_propagate(False)
        self.context_label = ttk.Label(self.context_frame, textvariable=self.context_var,
                                       foreground="#444444", anchor="w",
                                       justify="left", width=1, wraplength=0,
                                       font=self.context_font)
        self.context_label.pack(fill="x", anchor="w")
        self.context_tip = Tooltip(self.context_label, "Paragraph context")
        self.context_frame.bind(
            "<Configure>", lambda e: self._render_context(), add="+")
        f.bind("<Configure>", lambda e: self._refresh_context_width(), add="+")

    def _build_style_frame(self, parent):
        f = ttk.LabelFrame(parent, text=" 4 · Code style ", padding=(10, 4, 4, 4))
        self.style_frame = f
        f.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        ttk.Label(f, text="Theme:").grid(row=0, column=0, sticky="w", padx=(0, 4))
        self.theme_var = tk.StringVar()
        self._tip(ttk.Combobox(f, textvariable=self.theme_var,
                               values=list(engine.THEMES), state="readonly", width=17),
                  "Colour palette for highlighted code").grid(row=0, column=1)
        self.theme_var.trace_add("write", lambda *_: self._on_theme())

        ttk.Label(f, text="Font:").grid(row=0, column=2, sticky="w", padx=(12, 4))
        self.font_var = tk.StringVar(value=default_font())
        self._tip(ttk.Combobox(f, textvariable=self.font_var, width=16,
                               values=["Consolas", "Courier New", "DejaVu Sans Mono",
                                       "Liberation Mono", "Menlo", "Times New Roman",
                                       "Monospace"]),
                  "Font used for inserted code").grid(row=0, column=3)

        ttk.Label(f, text="Size:").grid(row=0, column=4, sticky="w", padx=(12, 4))
        self.size_var = tk.StringVar(value="10")
        self._tip(ttk.Spinbox(f, from_=8, to=18, textvariable=self.size_var, width=5),
                  "Font size in points; Word stores half-points").grid(row=0, column=5)

        ttk.Label(f, text="BG:").grid(row=0, column=6, sticky="w", padx=(12, 4))
        self.bg_var = tk.StringVar(value="F7F7F7")
        self._tip(ttk.Entry(f, textvariable=self.bg_var, width=12),
                  "Background hex colour without #").grid(row=0, column=7, sticky="w")
        self._tip(ttk.Button(f, text="Pick…", command=self.pick_color),
                  "Choose the background colour").grid(row=0, column=8, sticky="w", padx=(4, 0))

        self._tip(ttk.Button(f, text="Export preset", command=self.export_preset),
                  "Save this style as a JSON preset").grid(row=0, column=9, padx=(12, 0))
        self._tip(ttk.Button(f, text="Import preset", command=self.import_preset),
                  "Load a style preset").grid(row=0, column=10, padx=(6, 0))
        self.reset_settings_btn = self._tip(
            ttk.Button(f, text="Reset settings", command=self.reset_settings),
            "Delete saved preferences")
        self.reset_settings_btn.grid(row=0, column=11, padx=(12, 0))

    def _build_output_frame(self, parent):
        f = ttk.LabelFrame(parent, text=" 5 · Output ", padding=(10, 2, 10, 2))
        f.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        self.mode_var = tk.StringVar(value="backup")
        ttk.Radiobutton(f, text="Overwrite document",
                        variable=self.mode_var, value="backup"
                        ).grid(row=0, column=0, sticky="w")
        self.backup_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Create .bak backup", variable=self.backup_var
                        ).grid(row=0, column=1, sticky="w", padx=(18, 0))

        ttk.Radiobutton(f, text="Save as:",
                        variable=self.mode_var, value="saveas"
                        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        self.out_var = tk.StringVar()
        self.out_entry = ttk.Entry(f, textvariable=self.out_var, width=30)
        self.out_entry.grid(row=1, column=1, sticky="ew", padx=(2, 0), pady=(2, 0))

        self.browse_out_btn = self._tip(
            ttk.Button(f, text="Browse…", command=self.browse_out),
            "Choose the Save As path")
        self.browse_out_btn.grid(row=1, column=2, sticky="w", padx=(10, 0), pady=(2, 0))
        self.page_preview_btn = self._tip(
            ttk.Button(f, text="Page preview", command=self.open_page_preview),
            "Render the document pages through LibreOffice")
        self.page_preview_btn.grid(row=1, column=3, sticky="w", padx=(10, 0), pady=(2, 0))
        self.log_btn = self._tip(ttk.Button(f, text="Log…", command=self.show_log),
                                 "Open the full session log with Clear and Copy buttons")
        self.log_btn.grid(row=1, column=4, sticky="w", padx=(10, 0), pady=(2, 0))

        self.status = tk.StringVar(value="Ready, choose a document and paste or load some code.")
        self.status_text = tk.Text(f, height=2, width=38, wrap="word",
                                   font=("TkDefaultFont", 9), padx=5, pady=3,
                                   background="#f7f7f7", relief="sunken")
        self.status_text.configure(state="disabled")
        self._tip(self.status_text,
                  "Latest status message — use Log… for the full session history"
                  ).grid(row=1, column=5, sticky="ew", padx=(10, 0), pady=(6, 0))
        f.columnconfigure(1, weight=1)

    def _build_bottom(self):
        f = ttk.Frame(self, padding=(12, 4, 12, 6))
        f.pack(side="bottom", fill="x")
        self.insert_btn = self._tip(
            ttk.Button(f, text="Insert code", command=self.insert),
            "Insert the code box at the chosen paragraph (before or after)")
        self.insert_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.structured_btn = self._tip(
            ttk.Button(f, text="Structured text…", command=self.open_structured),
            "Add headings and numbered lists, or edit the selected paragraph")
        self.structured_btn.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self.save_btn = self._tip(ttk.Button(f, text="Save", command=self.save),
                                  "Save the current result to its output path (Ctrl+S)")
        self.save_btn.grid(row=0, column=2, sticky="ew", padx=(0, 6))
        self.saveas_btn = self._tip(
            ttk.Button(f, text="Save As…", command=self.save_as),
            "Save a copy of the current document to a new file (Ctrl+Shift+S)")
        self.saveas_btn.grid(row=0, column=3, sticky="ew", padx=(0, 6))

        self.more_menu = tk.Menu(self, tearoff=0)
        self.menu_index = {}
        entries = (
                ("Editor settings…", self.show_editor_settings, "editor"),
                ("Preview colors", self.preview_colors, "preview"),
                ("Refresh", self.reload_document, "refresh"),
                ("Undo", self.undo, "undo"),
                ("Redo", self.redo, "redo"),
                ("Restore .bak", self.restore_backup, "restore"),
                ("Replace…", self.open_replace, "replace"),
                ("Open result", self.open_result_action, "open"),
                ("Page preview", self.open_page_preview, "pages"),
                ("Help / shortcuts", self.show_help, "help"),
                ("About…", self.show_about, "about"),
        )
        for label, command, key in entries:
            self.more_menu.add_command(label=label, command=command)
            self.menu_index[key] = self.more_menu.index("end")
        self.more_btn = self._tip(
            ttk.Menubutton(f, text="More…", menu=self.more_menu),
            "More actions: Preview colors, Refresh, Undo/Redo, Open the result, "
            "Restore, Replace, Help, About")
        self.more_btn.grid(row=0, column=4, sticky="ew", padx=(0, 6))
        self.quit_btn = self._tip(ttk.Button(f, text="Quit", command=self.destroy),
                                  "Close the tool")
        self.quit_btn.grid(row=0, column=5, sticky="ew")
        for column in range(6):
            f.columnconfigure(column, weight=1)

    def _show_preview_menu(self, event):
        try:
            self.preview_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.preview_menu.grab_release()

    def _selected_para_index(self):
        """Body index of the paragraph under the pointer in the preview."""
        try:
            line = int(self.preview.index(tk.CURRENT).split(".")[0])
            if 1 <= line <= len(self.display_rows):
                return self.display_rows[line - 1]
        except Exception:
            pass
        return self.selected if self.selected is not None else 0

    def _mark_preview(self, as_code):
        if self.pdf_view:
            return
        i = self._selected_para_index()
        keep, drop = ((self._manual_code_idx, self._manual_not_code_idx) if as_code
                      else (self._manual_not_code_idx, self._manual_code_idx))
        drop.discard(i)
        keep.add(i)
        self.refresh()                      # detection runs again with the mark applied
        self.status.set("Paragraph #%d marked as %s (until the document changes)"
                        % (i, "code" if as_code else "not code"))

    def _mark_preview_as_code(self):
        self._mark_preview(True)

    def _mark_preview_not_code(self):
        self._mark_preview(False)

    def load_table_as_code(self):
        """A listing kept in a one-cell table: copy its lines into the code box (the table is not edited)."""
        idx = self.selected if self.selected is not None else self._selected_para_index()
        try:
            _, data = engine.load(self._current_document_path())
            text = engine.table_code_text(data, idx)
        except Exception as exc:
            messagebox.showerror("Load table", str(exc))
            return False
        if text is None:
            messagebox.showinfo("Load table", "Select a row that is a one-column table first.")
            return False
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", text)
        self.code_block_target = None
        self._normalize_noise = []
        self._normalize_noise_occurrences = []
        try:
            self._update_code_block_state()
        except Exception:
            pass
        self.status.set("Loaded the table text into the code box (the table itself is unchanged).")
        self._schedule_editor_refresh()
        return True

    # ------------------------------------------------------------ PDF as a source view

    def open_pdf_source(self, path=None):
        """Show a whole PDF in the preview: prose as paragraphs, every code block as a clickable block."""
        try:
            import pdf_code
            pdf_code._fitz()
        except Exception as exc:
            messagebox.showerror("PDF source", str(exc) if "PyMuPDF" in str(exc)
                                 else "PyMuPDF is not installed; run `pip install PyMuPDF`.\n%s" % exc)
            return False
        if not path:
            path = filedialog.askopenfilename(
                title="Choose a PDF", initialdir=self._last_code_dir,
                filetypes=[("PDF", "*.pdf"), ("All files", "*.*")])
        if not path:
            return False
        try:
            items = pdf_code.extract_pdf_items(path)
        except Exception as exc:
            messagebox.showerror("PDF source", "Could not read this PDF.\n%s" % exc)
            return False
        if not items:
            messagebox.showinfo("PDF source", "No text found. Scanned pages have no text to read.")
            return False
        rows, flags, owner = [], set(), {}
        for item in items:
            if item["kind"] == "code":
                for line in item["text"].split("\n"):
                    owner[len(rows)] = item
                    flags.add(len(rows))
                    rows.append((len(rows), line, False))
            else:
                rows.append((len(rows), item["text"], False))
        self.pdf_view = {"path": path, "items": items, "owner": owner}
        self.rows, self.para_info, self.code_flags = rows, {}, flags
        self.selected = None
        self.code_block_target = None
        self.multi_selection.clear()
        self.expanded_blocks.clear()
        self._last_code_dir = os.path.dirname(path) or self._last_code_dir
        self.rebuild_preview()
        self.pdf_button.configure(text="Back to document", command=self.close_pdf_source)
        n = sum(1 for i in items if i["kind"] == "code")
        self.status.set("PDF %s: %d code block(s). Click a block, then double-click (or right-click) to load it "
                        "into the code box. Read-only." % (os.path.basename(path), n))
        return True

    def close_pdf_source(self):
        if not self.pdf_view:
            return
        # 13.x: commit mode + rows together; on refresh failure clear all preview state
        prev_view = self.pdf_view
        prev_rows = self.rows
        prev_info = self.para_info
        prev_flags = self.code_flags
        self.pdf_view = None
        self.pdf_button.configure(text="PDF source…", command=self.open_pdf_source)
        self.selected = None
        path = self.doc_var.get().strip()
        try:
            if path and os.path.isfile(path):
                self.refresh()
            else:
                self.rows, self.para_info, self.code_flags = [], {}, set()
                self.rebuild_preview()
                self.status.set("Back to the document view.")
        except Exception:
            self.pdf_view = prev_view
            self.rows, self.para_info, self.code_flags = prev_rows, prev_info, prev_flags
            self.rebuild_preview()
            raise

    def _pdf_item_at(self, idx):
        if not self.pdf_view or idx is None:
            return None
        return self.pdf_view["owner"].get(idx)

    def _load_pdf_block(self, idx):
        item = self._pdf_item_at(idx)
        if item is None:
            messagebox.showinfo("PDF source", "Click a line inside a code block first.")
            return False
        text = item["text"].replace("\r\n", "\n").replace("\r", "\n")
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", text)
        if item["language"] in LANGUAGES:
            self.lang_var.set(item["language"])
        self.status.set("Loaded PDF block p%d-%d [%s]: %s" % (
            item["page_start"] + 1, item["page_end"] + 1, item["language"], item["first_line"][:60]))
        self.code_block_target = None
        self._normalize_noise = []
        self._normalize_noise_occurrences = []
        try:
            self._update_code_block_state()
        except Exception:
            pass
        self._schedule_editor_refresh()
        return True

    def _on_preview_double(self, event):
        if not self.pdf_view:
            return None
        line = int(self.preview.index("@%d,%d" % (event.x, event.y)).split(".")[0])
        if 1 <= line <= len(self.display_rows):
            idx = self.display_rows[line - 1]
            if self._pdf_item_at(idx) is not None:
                self._load_pdf_block(idx)
                return "break"
        return None

    def save_pdf_blocks(self, folder=None):
        """Write every code block of the PDF in view to its own file (extension from the language)."""
        if not self.pdf_view:
            messagebox.showinfo("Save blocks", "Open a PDF with \"PDF source…\" first.")
            return 0
        blocks = [i for i in self.pdf_view["items"] if i["kind"] == "code"]
        if not blocks:
            messagebox.showinfo("Save blocks", "This PDF has no code blocks.")
            return 0
        folder = folder or filedialog.askdirectory(title="Save PDF code blocks to…", initialdir=self._last_code_dir)
        if not folder:
            return 0
        ext = {"python": "py", "javascript": "js", "java": "java", "c": "c", "cpp": "cpp", "sql": "sql",
               "html": "html", "json": "json", "bash": "sh"}
        for n, item in enumerate(blocks, 1):
            name = "block_%02d_p%d.%s" % (n, item["page_start"] + 1, ext.get(item["language"], "txt"))
            dest = os.path.join(folder, name)
            k = 1
            while os.path.exists(dest):              # never truncate an existing file
                k += 1
                root, dot, e = name.rpartition(".")
                dest = os.path.join(folder, "%s_%d.%s" % (root, k, e))
            with open(dest, "w", encoding="utf-8", newline="\n", errors="strict") as fh:
                fh.write(item["text"].rstrip("\n") + "\n")
        self.status.set("Saved %d block(s) to %s" % (len(blocks), folder))
        return len(blocks)

    def _block_is_certain(self, idx):
        """True when every paragraph of the detected block scored 1.0 (explicit code style),
        False for a likely block matched by content score only."""
        det = getattr(self, "_detection", None) or {}
        scores = det.get("scores") or {}
        found = self._detected_range(idx) or self._block_at(idx)
        if not found:
            return True
        start, count = found[0], found[1]
        return all(scores.get(i, 1.0) >= 1.0 for i in range(start, start + count))

    def _detected_range(self, idx):
        """(start, count, noise_positions) of the detected block containing body index idx."""
        if idx is None:
            return None
        det = getattr(self, "_detection", None) or {}
        for start, count, incl in det.get("ranges", []):
            if start <= idx < start + count:
                noise = [i for i in incl if i in det.get("noise", ())]
                return start, count, noise
        return None

    def normalize_current_block(self):
        """Load the selected block (found by the detector, any origin) into the code box, repaired.
        Replace then writes it back; noise paragraphs are only dropped after a confirmation."""
        import code_repair
        if self.pdf_view:
            if not self._load_pdf_block(self.selected):
                return None
        found = None if self.pdf_view else self._detected_range(self.selected)
        self._normalize_noise = []
        self._normalize_noise_occurrences = []
        if found and not self._block_is_certain(self.selected):
            if not messagebox.askyesno(
                    "Likely code block",
                    "This block was matched by content score, not by an explicit code "
                    "style. Normalize it anyway?"):
                return None
        if found:
            start, count, noise = found
            source = self._current_document_path()
            try:
                _, data = engine.load(source)
                text = engine.code_block_text(data, start, count)
                noise_texts = []
                root = etree.fromstring(data["word/document.xml"])
                body = root.find(engine.qn("w:body"))
                if body is not None:
                    for i in noise:
                        if start <= i < start + count and i < len(body):
                            seg = engine.paragraph_lines_text(body[i]).split("\n")
                            noise_texts.extend(seg)
            except Exception as exc:
                messagebox.showerror("Normalize", str(exc))
                return None
            block_lines = text.split("\n")
            self._normalize_noise = [ln.strip() for ln in noise_texts if ln.strip()]
            # exact occurrences (text, nth) so Replace removes the noise lines, not equal code lines
            occurrences = []
            for i in noise:
                off = i - start
                if not (0 <= off < len(block_lines)):
                    continue
                key = block_lines[off].strip()
                if key:
                    nth = sum(1 for t in block_lines[:off + 1] if t.strip() == key)
                    occurrences.append((key, nth))
            self._normalize_noise_occurrences = occurrences
            self.code_block_target = (start, count)
            self.code_source.set("Source: code block #%d" % start)
            self._update_code_block_state()
        else:
            text = self.code_text.get("1.0", "end-1c")
        language = self.lang_var.get() or "python"
        repaired, warnings, _ = code_repair.normalize_block(text, language=language)
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", repaired)
        self._schedule_editor_refresh()
        msg = "Normalized block." + ((" Warnings: " + "; ".join(warnings)) if warnings else "")
        if self._normalize_noise:
            msg += " %d possible noise line(s) found; Replace will ask before removing them." % len(self._normalize_noise)
        self.status.set(msg)
        return repaired, warnings, list(self._normalize_noise)

    def replace_normalized_block(self):
        """Write the normalized block back over the original (one undo step, usual backup)."""
        if self.pdf_view:
            messagebox.showinfo("Replace", "A PDF cannot be changed. Go back to the Word document to replace a block.")
            return False
        if not self.code_block_target:
            messagebox.showinfo("Replace", "Use \"Normalize this block…\" on a block in the preview first.")
            return False
        noise = list(getattr(self, "_normalize_noise_occurrences", []) or [])
        if noise:
            lines = self.code_text.get("1.0", "end-1c").split("\n")
            keys = {k for k, _ in noise}
            hits = [ln for ln in lines if ln.strip() in keys]
            if hits:
                if not messagebox.askyesno(
                        "Remove noise", "Remove %d line(s) that look like pasted page noise?\n\n%s"
                        % (len(hits), "\n".join(h.strip()[:70] for h in hits[:5]))):
                    return False                    # declining cancels the replace
                out = _remove_noise_occurrences(lines, noise)
                self.code_text.delete("1.0", "end")
                self.code_text.insert("1.0", "\n".join(out))
        self._normalize_noise = []
        self._normalize_noise_occurrences = []
        self._manual_code_idx.clear()
        self._manual_not_code_idx.clear()
        self.insert()
        return True

    def _show_code_menu(self, event):
        try:
            self.code_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.code_menu.grab_release()

    def import_code_from_pdf(self, path=None):
        """Read code blocks out of a PDF and load one into the code box (read-only: PDFs are never edited)."""
        try:
            import pdf_code
            pdf_code._fitz()
        except Exception as exc:
            messagebox.showerror("Import code from PDF", str(exc) if "PyMuPDF" in str(exc)
                                 else "PyMuPDF is not installed; run `pip install PyMuPDF`.\n%s" % exc)
            return
        if not path:
            path = filedialog.askopenfilename(
                title="Choose a PDF with code", initialdir=self._last_code_dir,
                filetypes=[("PDF", "*.pdf"), ("All files", "*.*")])
        if not path:
            return
        try:
            blocks = pdf_code.extract_pdf_code(path)
        except Exception as exc:
            messagebox.showerror("Import code from PDF", "Could not read this PDF.\n%s" % exc)
            return
        if not blocks:
            messagebox.showinfo("Import code from PDF",
                                "No code blocks detected. Scanned pages have no text to read.")
            return
        index = 0 if len(blocks) == 1 else self._choose_pdf_block(blocks, path)
        if index is None:
            return
        block = blocks[index]
        text = block["text"].replace("\r\n", "\n").replace("\r", "\n")      # tabs are kept
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", text)
        if block["language"] in LANGUAGES:
            self.lang_var.set(block["language"])
        self._last_code_dir = os.path.dirname(path) or self._last_code_dir
        self.status.set("Imported PDF block p%d-%d [%s]: %s" % (
            block["page_start"] + 1, block["page_end"] + 1, block["language"], block["first_line"][:60]))
        self._schedule_editor_refresh()

    def _choose_pdf_block(self, blocks, path):
        """Modal chooser; returns the index of the chosen block or None."""
        dialog = PdfBlockDialog(self, blocks, os.path.basename(path))
        self.wait_window(dialog)
        return dialog.choice

    def _output_target(self):
        return self.out_var.get().strip() if self.mode_var.get() == "saveas" else None

    def _current_document_path(self):
        path = self.doc_var.get().strip()
        return path if path and os.path.isfile(path) else self.doc_var.get().strip()

    def _activate_document(self, path, keep_history=False):
        path = os.path.abspath(path)
        self.last_output = None
        self._loaded_doc_path = path
        self.doc_var.set(path)
        self.code_block_target = None
        self.multi_selection.clear()
        if not keep_history:
            self.history.clear()
            self.redo_stack.clear()
        self.refresh()

    def _open_document(self, path, keep_history=None):
        path = path.strip()
        if not path or not os.path.isfile(path):
            self.status.set("Document not found: " + path)
            return
        self._last_doc_dir = os.path.dirname(path)
        if keep_history is None:
            # Reopening the same file keeps in-memory history; a new file resets it.
            current = self.doc_var.get().strip()
            keep_history = (
                os.path.abspath(path) == self._loaded_doc_path
                or (bool(current) and os.path.abspath(path) == os.path.abspath(current))
            )
        self._activate_document(path, keep_history=keep_history)
        self.save_settings()

    def _open_document_from_entry(self, event=None):
        if event is not None and getattr(event, "keysym", None) == "Return":
            self._open_document(self.doc_var.get().strip())
            return
        path = self.doc_var.get().strip()
        if path != self._loaded_doc_path:
            self._open_document(path)

    def _doc_dir(self):
        doc = self.doc_var.get().strip()
        if doc and os.path.isfile(doc):
            return os.path.dirname(doc)
        return self._last_doc_dir

    # ---------- settings, drag & drop, code input ----------

    def save_settings(self):
        if not getattr(self, "_settings_ready", False):
            return
        write_settings({
            "layout_version": LAYOUT_VERSION,
            "theme": self.theme_var.get(),
            "font": self.font_var.get(),
            "language": self.lang_var.get(),
            "placement": self.place_var.get(),
            "preview_zoom": self.preview_zoom_var.get(),
            "size": self.size_var.get(),
            "background": self.bg_var.get(),
            "mode": self.mode_var.get(),
            "backup": self.backup_var.get(),
            "fold": self.fold_var.get(),
            "hide_blanks": self.skip_var.get(),
            "editor_highlight": self.editor_highlight_var.get(),
            "editor_lines": self.editor_lines_var.get(),
            "editor_autopair": self.editor_autopair_var.get(),
            "editor_ghost": self.editor_ghost_var.get(),
            "editor_indent": self.editor_indent_var.get(),
            "editor_run": self.editor_run_var.get(),
            "preview_highlight": self.preview_highlight_var.get(),
            "context_lines": self.context_lines_var.get(),
            "last_doc_dir": self._last_doc_dir,
            "last_code_dir": self._last_code_dir,
            "geometry": self.geometry(),
        })

    def on_drop(self, event):
        """Handle files dropped anywhere on the window."""
        try:
            paths = self.tk.splitlist(event.data)
        except Exception:
            paths = [event.data]
        messages = []
        for raw in paths:
            path = raw.strip().strip("{}")
            if not os.path.isfile(path):
                continue
            try:
                ext = os.path.splitext(path)[1].lower()
                if ext == ".docx":
                    self._open_document(path)
                    self._last_doc_dir = os.path.dirname(path)
                    messages.append("document: " + os.path.basename(path))
                elif ext == ".pdf":
                    self.open_pdf_source(path)
                    messages.append("pdf: " + os.path.basename(path))
                elif ext in EXT_LANG or ext == ".txt" or ext == "":
                    self._load_code(path)
                    messages.append("code: " + os.path.basename(path))
                else:
                    messages.append("ignored: " + os.path.basename(path))
            except Exception as exc:
                messages.append("error: %s (%s)" % (os.path.basename(path), exc))
        if messages:
            self.status.set("Dropped " + ", ".join(messages))
            self.save_settings()

    def _load_code(self, path):
        try:
            with open(path, encoding="utf-8-sig") as f:
                code = f.read()
            used_encoding = "utf-8-sig"
        except UnicodeDecodeError:
            with open(path, encoding="latin-1") as f:
                code = f.read()
            used_encoding = "latin-1"
        self.code_text.replace("1.0", "end", _normalize_newlines(code))
        self.code_source.set("Source: " + os.path.basename(path))
        language = EXT_LANG.get(os.path.splitext(path)[1].lower())
        if language:
            self.lang_var.set(language)
        self._last_code_dir = os.path.dirname(path)
        self.code_block_target = None
        self._update_code_block_state()
        self._schedule_syntax_check()
        self.status.set("Loaded %s (encoding %s)" % (os.path.basename(path), used_encoding))

    def browse_doc(self):
        path = filedialog.askopenfilename(
            title="Choose a Word document", initialdir=self._last_doc_dir,
            filetypes=[("Word document", "*.docx")])
        if path:
            self._open_document(path)
            self._last_doc_dir = os.path.dirname(path)
            self.save_settings()

    def browse_out(self):
        path = filedialog.asksaveasfilename(
            title="Save result as", defaultextension=".docx",
            initialdir=self._doc_dir(),
            filetypes=[("Word document", "*.docx")])
        if path:
            self.out_var.set(path)
            self.mode_var.set("saveas")

    def _preset_data(self):
        return {
            "theme": self.theme_var.get(),
            "font": self.font_var.get(),
            "language": self.lang_var.get(),
            "placement": self.place_var.get(),
            "preview_zoom": self.preview_zoom_var.get(),
            "size": self.size_var.get(),
            "background": self.bg_var.get(),
            "mode": self.mode_var.get(),
            "backup": self.backup_var.get(),
        }

    def export_preset(self, path=None):
        path = path or filedialog.asksaveasfilename(
            title="Export style preset", defaultextension=".json",
            filetypes=[("JSON preset", "*.json")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self._preset_data(), f, indent=2)
        except Exception as exc:
            messagebox.showerror("Export preset", str(exc))
            return
        self.status.set("Exported preset to " + path)

    def import_preset(self, path=None):
        path = path or filedialog.askopenfilename(
            title="Import style preset", filetypes=[("JSON preset", "*.json")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if data.get("theme") in engine.THEMES:
                self.theme_var.set(data["theme"])
            if data.get("font"):
                self.font_var.set(data["font"])
            if data.get("language") in LANGUAGES:
                self.lang_var.set(data["language"])
            if data.get("placement") in ("after", "before"):
                self.place_var.set(data["placement"])
            if str(data.get("size", "")).isdigit():
                self.size_var.set(str(data["size"]))
            if re.fullmatch(r"[0-9A-Fa-f]{6}", str(data.get("background", ""))):
                self.bg_var.set(data["background"])
            if data.get("mode") in ("backup", "saveas"):
                self.mode_var.set(data["mode"])
            if "backup" in data:
                self.backup_var.set(bool(data["backup"]))
        except Exception as exc:
            messagebox.showerror("Import preset", str(exc))
            return
        self.status.set("Imported preset from " + path)

    def reset_settings(self):
        if not messagebox.askyesno(
                "Reset settings",
                "Delete saved preferences and return to defaults?"):
            return
        self._settings_ready = False
        erase_settings()
        self.theme_var.set("Editor (Geany-like)")
        self._on_theme()
        self.font_var.set(default_font())
        self.lang_var.set("python")
        self.place_var.set("after")
        self.size_var.set("10")
        self.bg_var.set("F7F7F7")
        self.mode_var.set("backup")
        self.backup_var.set(True)
        self.fold_var.set(False)
        self.skip_var.set(False)
        self.preview_zoom_var.set(9)
        self.editor_highlight_var.set(True)
        self.editor_lines_var.set(True)
        self.editor_autopair_var.set(True)
        self.editor_ghost_var.set(False)
        self.editor_indent_var.set(4)
        self.editor_run_var.set(True)
        self.preview_highlight_var.set(True)
        self.context_lines_var.set(2)
        self._apply_preview_zoom()
        self._update_action_states()
        self.status.set("Settings reset to defaults")
        self._settings_ready = True

    def _record_history(self, source, description):
        """Keep a permanent timestamped snapshot before a change."""
        if not source or not os.path.isfile(source):
            return
        try:
            path = engine.create_backup(source, description)
        except Exception:
            return
        self.history.append((path, description))
        self.redo_stack.clear()

    def undo(self):
        """Restore the most recent pre-change snapshot."""
        if not self.history:
            messagebox.showwarning("Undo", "Nothing to undo in this session.")
            return
        path, description = self.history.pop()
        target = self._current_document_path()
        try:
            redo_path = engine.create_backup(target, "before-redo")
            self.redo_stack.append((redo_path, "redo point"))
            engine.copy_document(path, target)
        except Exception as exc:
            messagebox.showerror("Undo", str(exc))
            return
        self.refresh()
        self.status.set("Undid: " + description)

    def redo(self):
        """Re-apply the most recent undone change."""
        if not self.redo_stack:
            messagebox.showwarning("Redo", "Nothing to redo.")
            return
        path, _ = self.redo_stack.pop()
        target = self._current_document_path()
        try:
            snapshot = engine.create_backup(target, "before-redo-restore")
            self.history.append((snapshot, "before redo"))
            engine.copy_document(path, target)
        except Exception as exc:
            messagebox.showerror("Redo", str(exc))
            return
        self.refresh()
        self.status.set("Redone last change")

    def open_result_action(self):
        """Open the last written document in the OS default application."""
        target = self._current_document_path()
        if not target or not os.path.isfile(target):
            messagebox.showwarning("Open result", "No saved document to open.")
            return
        try:
            engine.open_document(target)
        except Exception as exc:
            messagebox.showerror("Open result", str(exc))
            return
        self.status.set("Opened " + os.path.basename(target))

    def show_help(self):
        """One-page help for buttons, badges and shortcuts."""
        top = tk.Toplevel(self)
        top.title("Help — buttons and shortcuts")
        top.geometry("560x420")
        text = (
            "Insertion point\n"
            "  Click a paragraph in the preview. New content goes after it by\n"
            "  default; choose 'before' in the Insert dropdown if needed.\n\n"
            "Headings\n"
            "  [H4 · N7] = Heading 4 on numbering list 7. Same colour and N\n"
            "  means the headings share one list. Use Match heading or Fix headings.\n\n"
            "Keyboard\n"
            "  Ctrl+S  Save        Ctrl+Shift+S  Save As\n"
            "  Ctrl+R  Refresh      Ctrl+F  Find\n\n"
            "Buttons\n"
            "  Insert code       add highlighted code at the chosen location\n"
            "  Structured text   add headings/lists or edit the selected paragraph\n"
            "  More…             preview colours, undo/redo, open result, help\n\n"
            "Everything is written atomically; backups are kept in backups/."
        )
        widget = tk.Text(top, wrap="word", padx=12, pady=12,
                         font=("TkDefaultFont", 10))
        widget.insert("1.0", text)
        widget.configure(state="disabled")
        widget.pack(fill="both", expand=True)
        ttk.Button(top, text="Close", command=top.destroy).pack(pady=8)

    def restore_backup(self):
        """Replace the current document with its .bak copy."""
        target = self._current_document_path()
        backup = target + ".bak" if target else ""
        if not backup or not os.path.isfile(backup):
            messagebox.showwarning("Restore", "No .bak file for this document.")
            return
        if not messagebox.askyesno(
                "Restore", "Replace the current document with its .bak backup?"):
            return
        self._record_history(target, "before restore")
        try:
            engine.copy_document(backup, target)
        except Exception as exc:
            messagebox.showerror("Restore", str(exc))
            return
        self.refresh()
        self.status.set("Restored from " + os.path.basename(backup))

    def reload_document(self):
        """Re-read the current document from disk (picks up external edits)."""
        path = self._current_document_path()
        if not path or not os.path.isfile(path):
            messagebox.showwarning("Refresh", "No document on disk to reload.")
            return
        self._activate_document(path, keep_history=True)
        self.status.set("Reloaded " + os.path.basename(path))

    def save(self):
        """Atomically re-save the current document to its own path."""
        path = self._current_document_path()
        if not path or not os.path.isfile(path):
            messagebox.showerror("Save", "No saved document to write to.")
            return
        try:
            engine.save_current(path)
        except Exception as exc:
            messagebox.showerror("Save", str(exc))
            return
        self.status.set("Saved " + path)

    def save_as(self):
        """Copy the current document to a new file without changing it."""
        doc = self._current_document_path()
        if not doc or not os.path.isfile(doc):
            messagebox.showerror("Save As", "Choose a valid Word document first.")
            return
        path = filedialog.asksaveasfilename(
            title="Save a copy of the current document", defaultextension=".docx",
            initialdir=self._doc_dir(),
            filetypes=[("Word document", "*.docx")])
        if not path:
            return
        try:
            engine.copy_document(doc, path)
        except Exception as exc:
            messagebox.showerror("Save As", str(exc))
            return
        self._activate_document(path, keep_history=True)
        self.mode_var.set("backup")
        self.out_var.set("")
        self.status.set("Saved copy to %s; active document is now %s"
                        % (path, path))

    def load_code_file(self):
        path = filedialog.askopenfilename(
            title="Choose a Python file", initialdir=self._last_code_dir,
            filetypes=[("Python source", "*.py"), ("All files", "*.*")])
        if not path:
            return
        try:
            self._load_code(path)
            self.status.set("Loaded code from " + path)
            self.save_settings()
        except Exception as exc:
            messagebox.showerror("Load code", str(exc))

    def clear_code(self):
        self.code_text.delete("1.0", "end")
        self.code_source.set("Source: none")
        self.gutter_text.configure(state="normal")
        self.gutter_text.delete("1.0", "end")
        self.gutter_text.configure(state="disabled")
        self._gutter_line_count = None
        self.code_block_target = None
        self._update_code_block_state()
        self._schedule_editor_refresh()   # clearing text must also clear/rebuild highlighting
        self._update_action_states()

    def _editor_token_tag(self, ttype):
        for key in EDITOR_COLORS:
            if ttype in key:
                return "tok_" + str(key).replace("Token.", "").replace(".", "_")
        return "tok_Text"

    def _editor_color(self, ttype):
        best, depth = "#000000", -1
        for key, color in EDITOR_COLORS.items():
            if ttype in key:
                d = len(str(key).split("."))
                if d > depth:
                    best, depth = color, d
        return best

    def _configure_editor_tags(self):
        self._editor_tags = set()
        widgets = []
        for attr in ("code_text", "preview"):
            widget = getattr(self, attr, None)
            if widget is not None:
                widgets.append(widget)
        for token, color in EDITOR_COLORS.items():
            tag = self._editor_token_tag(token)
            for widget in widgets:
                widget.tag_configure(tag, foreground=color)
            self._editor_tags.add(tag)
        for widget in widgets:
            widget.tag_configure("currentline", background="#e8f2ff")
            widget.tag_configure("bracketmatch", background="#d7e8ff")
            widget.tag_configure("search", background="#FFF2A8")
        if getattr(self, "code_text", None) is not None:
            self.code_text.tag_configure("ghost", foreground="#888888",
                                         font=(default_font(), 10, "italic"))

    def _apply_editor_settings(self):
        if not getattr(self, "gutter_text", None):
            return
        if self.editor_lines_var.get():
            self.gutter_text.pack(side="left", fill="y", before=self.code_text)
            self._update_gutter()
        else:
            self.gutter_text.pack_forget()
        if self.editor_run_var.get():
            if not self.run_btn.winfo_manager():
                self.run_btn.pack(side="left", padx=6)
            if not self.run_output_frame.winfo_manager():
                self.run_output_frame.pack(fill="x", pady=(6, 0))
        else:
            if self.run_btn.winfo_manager():
                self.run_btn.pack_forget()
            if self.run_output_frame.winfo_manager():
                self.run_output_frame.pack_forget()
        self._highlight_code()

    def _on_code_scroll(self, *args):
        self.code_text.yview(*args)
        self.gutter_text.yview(*args)
        self._schedule_highlight()

    def _on_code_yscroll(self, *args):
        self.code_scrollbar.set(*args)
        self.gutter_text.yview("moveto", args[0])
        self._schedule_highlight()

    def _on_code_editor_key(self, event=None):
        self._on_code_edited(event)
        self._update_gutter()
        self._update_current_line()
        self._update_bracket_match()
        self._schedule_highlight()
        if event is not None and event.keysym in ("Tab", "Escape"):
            return
        self._clear_ghost()
        self._maybe_ghost()

    def _on_language_changed(self):
        self._update_action_states()
        self._schedule_highlight()

    def _tokens_for(self, code, language, upto=None):
        """Return tokenized lines, materializing incrementally up to `upto`.

        For backward compat, returns the lines list when upto is None;
        returns (lines, done) when upto is given.
        """
        key = (language, code)
        cached = self._token_cache.get(key)
        if cached is None:
            lexer = engine._get_lexer(language)
            it = iter(engine.lex(code, lexer))
            cached = {"lines": [[]], "iter": it, "done": False}
            self._token_cache[key] = cached
            while len(self._token_cache) > 8:
                self._token_cache.popitem(last=False)
        else:
            self._token_cache.move_to_end(key)
        want_upto = 10**9 if upto is None else upto
        lines = cached["lines"]
        if not cached["done"] and len(lines) < want_upto:
            it = cached["iter"]
            for ttype, value in it:
                parts = value.split("\n")
                for i, part in enumerate(parts):
                    if i:
                        lines.append([])
                    if part:
                        lines[-1].append((part, ttype))
                if len(lines) >= want_upto:
                    break
            else:
                cached["done"] = True
                if lines and not lines[-1]:
                    lines.pop()
        if upto is None:
            # fully materialize for backward compat
            if not cached["done"]:
                return self._tokens_for(code, language, upto=10**9)[0]
            return lines
        return lines, cached["done"]

    def _schedule_highlight(self):
        self._schedule_editor_refresh()

    def _schedule_editor_refresh(self):
        for attr in ("_highlight_after", "_syntax_after"):
            after_id = getattr(self, attr, None)
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except Exception:
                    pass
            setattr(self, attr, None)
        self._editor_after = self.after(150, self._refresh_editor)

    def _refresh_editor(self):
        self._editor_after = None
        self._highlight_code()
        self._schedule_syntax_idle()

    def _schedule_syntax_idle(self):
        # syntax check runs in idle time, not synchronously
        pending = getattr(self, "_syntax_after", None)
        if pending is not None:
            try:
                self.after_cancel(pending)
            except Exception:
                pass
        self._syntax_after = self.after_idle(self._check_syntax)

    def _highlight_code(self):
        self._highlight_after = None
        if not getattr(self, "code_text", None):
            return
        code = self._code_without_ghost()
        if not self.editor_highlight_var.get() or not code.strip():
            self._last_highlight_key = None
            self._hl_tagged = bytearray()
            self._hl_total = 0
            for tag in self._editor_tags:
                self.code_text.tag_remove(tag, "1.0", "end")
            return
        key = (self.lang_var.get(), code)
        pending = bool(self._highlight_pending)
        total_lines = code.count("\n") + 1
        # 5.2c: if text unchanged but tags lost, re-highlight
        tags_lost = False
        if (not pending and key == getattr(self, "_last_highlight_key", None)):
            # check actual tag state
            if not any(self.code_text.tag_ranges(t) for t in self._editor_tags):
                tags_lost = True
            else:
                return
        fresh = (key != getattr(self, "_last_highlight_key", None)) or tags_lost
        if fresh:
            for tag in self._editor_tags:
                if self.code_text.tag_ranges(tag):
                    self.code_text.tag_remove(tag, "1.0", "end")
            self._hl_tagged = bytearray(total_lines + 2)
            self._hl_total = total_lines
            self._last_highlight_key = key
            self._highlight_pending = False
        else:
            # ensure tagged array matches current total
            if len(getattr(self, "_hl_tagged", bytearray())) != total_lines + 2:
                self._hl_tagged = bytearray(total_lines + 2)
            self._hl_total = total_lines

        # determine visible window
        first_line = 1
        try:
            first_line = max(1, int(self.code_text.index("visible").split(".")[0]))
        except Exception:
            first_line = 1
        last_line = total_lines
        if last_line > 1:
            try:
                _top, bottom = self.code_text.yview()
                last_line = max(first_line, min(last_line, int(round(float(bottom) * (last_line - 1))) + 1))
                if total_lines > LARGE_DOC_LIMIT:
                    last_line = max(first_line, min(total_lines, last_line + HIGHLIGHT_MARGIN))
            except Exception:
                last_line = total_lines
        # also include margin above visible for scroll-up cases
        vis_start = first_line
        if total_lines > LARGE_DOC_LIMIT:
            vis_start = max(1, first_line - HIGHLIGHT_MARGIN)

        tagged = self._hl_tagged
        # decide which lines to highlight this pass
        vis_first_untagged = None
        for i in range(max(1, vis_start), min(last_line, len(tagged) - 1) + 1):
            if not tagged[i]:
                vis_first_untagged = i
                break
        if fresh or not pending or vis_first_untagged is not None:
            target_start = vis_start if vis_first_untagged is None else vis_first_untagged
            if fresh:
                target_start = vis_start
            target_end = last_line
        else:
            target_start = getattr(self, "_highlight_next_line", 1) or 1
            target_end = min(total_lines, max(last_line, target_start + HIGHLIGHT_MARGIN))

        # materialize tokens up to target_end
        lines, done = self._tokens_for(code, self.lang_var.get(), upto=target_end + 1)
        actual_total = total_lines
        if done:
            actual_total = len(lines)

        # highlight untagged lines in [target_start, target_end], bounded per slice
        slice_cap = 40 if fresh else 80
        end_limit = min(len(lines), target_end, max(1, target_start) + slice_cap)
        for line_no in range(max(1, target_start), end_limit + 1):
            if line_no < len(tagged) and tagged[line_no]:
                continue
            tokens = lines[line_no - 1] if line_no - 1 < len(lines) else []
            column = 0
            for text, ttype in tokens:
                if not text:
                    continue
                tag = self._editor_token_tag(ttype)
                end = column + len(text)
                self.code_text.tag_add(tag, "%d.%d" % (line_no, column),
                                       "%d.%d" % (line_no, end))
                column = end
            if line_no < len(tagged):
                tagged[line_no] = 1

        # determine if there are untagged lines remaining
        # scan forward from end_limit+1 and also check visible window
        next_untagged = None
        scan_to = min(actual_total, len(tagged) - 1)
        for i in range(end_limit + 1, scan_to + 1):
            if not tagged[i]:
                next_untagged = i
                break
        if next_untagged is None:
            # check any gap (scroll-up case)
            for i in range(1, scan_to + 1):
                if not tagged[i]:
                    next_untagged = i
                    break

        all_done = next_untagged is None and done
        visible_covered = all(tagged[i] for i in range(max(1, vis_start), min(end_limit, len(tagged) - 1) + 1)) if end_limit >= vis_start else True
        if all_done:
            self._highlight_pending = False
            self._highlight_next_line = None
            self._highlight_after = None
        elif not visible_covered:
            # visible window not fully covered yet - continue immediately-ish
            self._highlight_pending = True
            self._highlight_next_line = next_untagged or (end_limit + 1)
            self._highlight_after = self.after(40, self._highlight_code)
        elif next_untagged is not None:
            self._highlight_pending = True
            self._highlight_next_line = next_untagged
            self._highlight_after = self.after(40, self._highlight_code)
        else:
            self._highlight_pending = False
            self._highlight_next_line = None
            self._highlight_after = None

    def _on_text_modified(self, event=None):
        widget = event.widget if event is not None else self.code_text
        try:
            widget.edit_modified(False)
        except Exception:
            pass
        self._update_gutter()

    def _update_gutter(self):
        if not getattr(self, "gutter_text", None):
            return
        code = self.code_text.get("1.0", "end-1c")
        lines = code.count("\n") + 1 if code else 0
        if self._gutter_line_count == lines:
            return
        self._gutter_line_count = lines
        self.gutter_text.configure(state="normal")
        self.gutter_text.delete("1.0", "end")
        self.gutter_text.insert("1.0", "\n".join(str(i) for i in range(1, lines + 1)))
        self.gutter_text.configure(state="disabled")
        # keep scroll positions identical to the code box
        try:
            top = self.code_text.yview()[0]
            self.gutter_text.yview("moveto", top)
        except Exception:
            pass

    def _update_current_line(self):
        widget = getattr(self, "code_text", None)
        if not widget:
            return
        widget.tag_remove("currentline", "1.0", "end")
        line, column = widget.index("insert").split(".")
        widget.tag_add("currentline", "%s.0" % line, "%s.end" % line)
        self.code_position_var.set("Ln %s, Col %d" % (line, int(column) + 1))

    def _indent_size(self):
        try:
            return max(1, min(8, int(self.editor_indent_var.get())))
        except (TypeError, ValueError):
            return 4

    def _previous_nonempty_line(self, widget, line):
        number = int(line)
        while number > 1:
            number -= 1
            text = widget.get("%s.0" % number, "%s.end" % number)
            if self._mask_code_line(text).strip():
                return text, number
        return "", 0

    def _mask_code_line(self, line):
        chars = list(line)
        n = len(line)
        i = 0
        quote = None
        while i < n:
            ch = line[i]
            if quote is not None:
                if ch == "\\":
                    chars[i] = " "
                    if i + 1 < n:
                        chars[i + 1] = " "
                    i += 2
                    continue
                if len(quote) == 3 and line.startswith(quote, i):
                    for j in range(3):
                        if i + j < n:
                            chars[i + j] = " "
                    quote = None
                    i += 3
                    continue
                if ch == quote[0]:
                    for j in range(len(quote)):
                        if i + j < n:
                            chars[i + j] = " "
                    q = quote
                    quote = None
                    i += len(q)
                    continue
                chars[i] = " "
                i += 1
                continue
            window = line[i:i + 3]
            if window in ('"' + '"' * 2, "'" + "'" * 2):
                for j in range(3):
                    if i + j < n:
                        chars[i + j] = " "
                quote = window
                i += 3
                continue
            if ch in ('"', "'"):
                quote = ch * 3 if window == ch * 3 else ch
                chars[i] = " "
                i += len(quote)
                continue
            if ch == "#":
                j = i
                while j < n and line[j] != chr(10):
                    chars[j] = " "
                    j += 1
                break
            if ch == "/" and line[i:i + 2] == "//":
                j = i
                while j < n and line[j] != chr(10):
                    chars[j] = " "
                    j += 1
                break
            i += 1
        return "".join(chars)

    def _computed_indent(self, language, stripped, indent, previous_masked, size):
        previous_indent = re.match(r"^[ \t]*", previous_masked).group(0)
        if language == "python":
            if not stripped and previous_masked.rstrip().endswith(":"):
                return previous_indent + " " * size
            if stripped.endswith(":"):
                return indent + " " * size
            if (stripped.split(None, 1)[0:1] and
                    stripped.split(None, 1)[0] in {"return", "pass", "break",
                                                  "continue", "raise", "elif",
                                                  "else", "except", "finally"} and
                    len(indent) > len(previous_indent)):
                return previous_indent
            return indent
        result = indent
        if stripped.endswith("{"):
            result = indent + " " * size
        if stripped.startswith(("}", ")", "]")) and len(result) > len(previous_indent):
            result = previous_indent
        return result

    def _auto_indent(self, event=None):
        if not self.editor_autopair_var.get():
            return None
        widget = event.widget if event else self.code_text
        selection = widget.tag_ranges("sel")
        if selection:
            start, end = str(selection[0]), str(selection[1])
            line = int(start.split(".")[0])
            line_start = "%d.0" % line
            current = widget.get(line_start, start)
            indent = re.match(r"^[ \t]*", current).group(0)
            stripped = self._mask_code_line(current).rstrip()
            language = self.lang_var.get()
            size = self._indent_size()
            previous, _previous_line = self._previous_nonempty_line(widget, line)
            indent = self._computed_indent(language, stripped, indent,
                                          self._mask_code_line(previous), size)
            widget.replace(start, end, "\n" + indent)
            widget.mark_set("insert", start)
            return "break"
        index = widget.index("insert")
        line = int(index.split(".")[0])
        current = widget.get("%s.0" % line, index)
        indent = re.match(r"^[ \t]*", current).group(0)
        stripped = self._mask_code_line(current).rstrip()
        language = self.lang_var.get()
        size = self._indent_size()
        previous, _previous_line = self._previous_nonempty_line(widget, line)
        indent = self._computed_indent(language, stripped, indent,
                                      self._mask_code_line(previous), size)
        widget.insert("insert", "\n" + indent)
        return "break"

    def _smart_backspace(self, event=None):
        if not self.editor_autopair_var.get():
            return None
        widget = event.widget if event else self.code_text
        index = widget.index("insert")
        before = widget.get("%s-1c" % index, index)
        after = widget.get(index, "%s+1c" % index)
        pairs = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"}
        if before in pairs and pairs[before] == after:
            widget.delete("%s-1c" % index, "%s+1c" % index)
            return "break"
        line = int(index.split(".")[0])
        line_start = "%d.0" % line
        prefix = widget.get(line_start, index)
        if not prefix.strip():
            line_text = widget.get(line_start, "%d.end" % line)
            current_indent = line_text[:len(line_text) - len(line_text.lstrip(" \t"))]
            previous_text, _number = self._previous_nonempty_line(widget, max(1, line - 1))
            previous_masked = self._mask_code_line(previous_text)
            previous_indent = re.match(r"^[ \t]*", previous_text).group(0) if previous_masked.strip() else ""
            remove = len(current_indent) - len(previous_indent)
            if remove > 0:
                widget.delete(line_start, "%d.%d" % (line, remove))
                return "break"
        return None

    def _paste_code(self, event=None):
        try:
            text = self.code_text.clipboard_get()
        except Exception:
            return None
        text = _normalize_newlines(text)
        if self.code_text.tag_ranges("sel"):
            self.code_text.replace("sel.first", "sel.last", text)
        else:
            self.code_text.insert("insert", text)
        return "break"

    def _index_to_offset(self, text, index):
        line, column = index.split(".")
        lines = text.splitlines(True)
        return sum(len(value) for value in lines[:int(line) - 1]) + int(column)

    def _update_bracket_match(self):
        widget = getattr(self, "code_text", None)
        if not widget:
            return
        widget.tag_remove("bracketmatch", "1.0", "end")
        index = widget.index("insert")
        pairs = {"(": ")", "[": "]", "{": "}"}
        closers = {")": "(", "]": "[", "}": "{"}
        previous = widget.get("%s-1c" % index, index)
        following = widget.get(index, "%s+1c" % index)
        if previous in closers:
            target = previous
            matching = closers[target]
            forward = False
            closer = widget.index("%s-1c" % index)
        elif following in pairs:
            target = following
            matching = pairs[target]
            forward = True
        else:
            return
        text = widget.get("1.0", "end-1c")
        masked = self._mask_code_line(text)
        if forward:
            opener_off = self._index_to_offset(text, index)
            depth = 0
            opener_off_final = opener_off
            i = opener_off
            while i < len(masked):
                ch = masked[i]
                if ch == target:
                    if depth == 0:
                        opener_off_final = i
                    depth += 1
                elif ch == matching:
                    if depth == 1:
                        first = self._offset_to_index(text, opener_off_final)
                        second = self._offset_to_index(text, i)
                        widget.tag_add("bracketmatch", first, "%s+1c" % first)
                        widget.tag_add("bracketmatch", second, "%s+1c" % second)
                        return
                    depth -= 1
                i += 1
        else:
            closer_off = self._index_to_offset(text, closer)
            depth = 0
            i = closer_off
            while i >= 0:
                ch = masked[i]
                if ch == target:
                    depth += 1
                elif ch == matching:
                    if depth == 1:
                        first = self._offset_to_index(text, i)
                        second = self._offset_to_index(text, closer_off)
                        widget.tag_add("bracketmatch", first, "%s+1c" % first)
                        widget.tag_add("bracketmatch", second, "%s+1c" % second)
                        return
                    depth -= 1
                i -= 1

    def _offset_to_index(self, text, offset):
        lines = text.split(chr(10))
        pos = 0
        for i, line in enumerate(lines):
            end = pos + len(line)
            if offset < end:
                return "%d.%d" % (i + 1, max(0, offset - pos))
            pos = end + 1
        return "%d.%d" % (len(lines), 0)

    def _find_in_code(self, needle, direction=1):
        widget = getattr(self, "code_text", None)
        if not widget or not needle:
            return
        start = widget.index("insert")
        if direction > 0:
            pos = widget.search(needle, start, stopindex="end")
            if not pos:
                pos = widget.search(needle, "1.0", stopindex=start)
        else:
            try:
                pos = widget.search(needle, "%s-1c" % start, backwards=True,
                                   stopindex="1.0")
            except Exception:
                pos = None
            if not pos:
                try:
                    pos = widget.search(needle, "end-1c", backwards=True,
                                       stopindex=start)
                except Exception:
                    pos = None
        if pos:
            widget.tag_remove("search", "1.0", "end")
            widget.tag_add("search", pos, "%s+%dc" % (pos, len(needle)))
            widget.mark_set("insert", pos)
            widget.see(pos)

    def _syntax_clicked(self, event=None):
        """Clicking 'Syntax: OK' does nothing; clicking an error jumps to it."""
        if not getattr(self, "_syntax_error_line", 0):
            return
        self._goto_line(self._syntax_error_line)

    def _goto_line(self, line):
        widget = getattr(self, "code_text", None)
        if not widget:
            return
        count = widget.get("1.0", "end-1c").count("\n") + 1
        try:
            line = int(line)
        except (TypeError, ValueError):
            return
        line = max(1, min(line, count))
        widget.mark_set("insert", "%d.0" % line)
        widget.see("insert")
        widget.focus_force()
        self._update_current_line()
        self._update_bracket_match()

    def _auto_pair(self, event=None):
        if not self.editor_autopair_var.get() or not getattr(event, "char", ""):
            return None
        char = event.char
        pairs = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"}
        closers = {")", "]", "}"}
        quotes = {'"', "'"}
        widget = event.widget if event is not None else self.code_text
        index = widget.index("insert")
        before = widget.get("%s-1c" % index, index)
        after = widget.get(index, "%s+1c" % index)
        has_selection = bool(widget.tag_ranges("sel"))

        if has_selection:
            # wrap selection in the pair
            if char in pairs:
                start, end = widget.tag_ranges("sel")
                selected = widget.get(start, end)
                widget.delete(start, end)
                widget.insert(start, char + selected + pairs[char])
                widget.tag_add("sel", "%s+%dc" % (start, 1),
                               "%s+%dc" % (start, 1 + len(selected)))
                return "break"
            return None

        # closing char with empty selection moves over instead of inserting
        if after == char and (char in closers or char in quotes):
            # 5.3: typing 3rd quote in ""| -> produce triple quote, not move-over
            if char in quotes:
                # check if this is 3rd quote: before is same quote and before-before is same quote
                before2 = widget.get("%s-2c" % index, "%s-1c" % index)
                if before == char and before2 == char:
                    # already triple? """|""" - move over is right
                    before3 = widget.get("%s-3c" % index, "%s-2c" % index)
                    if before3 == char:
                        widget.mark_set("insert", "insert+1c")
                        return "break"
                    # create triple: we have ""|"  -> become """|"""
                    widget.insert(index, char + char + char)
                    widget.mark_set("insert", "insert-2c")
                    return "break"
            widget.mark_set("insert", "insert+1c")
            return "break"

        if char in quotes:
            # 5.3: triple quote creation when at ""| (2 before, none after in auto-close sense)
            before2 = widget.get("%s-2c" % index, "%s-1c" % index)
            if before == char and before2 == char:
                # typing 3rd quote -> triple-quoted string
                widget.insert(index, char * 4)
                widget.mark_set("insert", "%s+1c" % index)
                return "break"
            # no double-quote after quote
            if before in quotes:
                return "break"
            # quote pairing after string prefix (r,b,f,u,rb,br,fr,rf) when prefix starts token
            # 6.1: string-prefix pairing is a Python-only behaviour; in every other
            # language a quote that follows an identifier character never pairs.
            if before.isalnum() or before == "_":
                prefix_ok = False
                if (self.lang_var.get() or "").lower() == "python":
                    b1 = before.lower()
                    if b1 in "rbfu":
                        b2 = widget.get("%s-2c" % index, "%s-1c" % index)
                        if b2 == "" or not (b2.isalnum() or b2 == "_"):
                            prefix_ok = True
                        else:
                            # check 2-char prefix like rb, br, fr, rf
                            b2l = b2.lower()
                            two = b2l + b1
                            if two in ("rb", "br", "fr", "rf"):
                                b3 = widget.get("%s-3c" % index, "%s-2c" % index)
                                if b3 == "" or not (b3.isalnum() or b3 == "_"):
                                    prefix_ok = True
                if not prefix_ok:
                    return None
            # no quote inside a string
            if self._in_string_before(widget, index):
                return None
            widget.insert(index, char + char)
            widget.mark_set("insert", "insert-1c")
            return "break"

        if char in pairs:
            widget.insert(index, char + pairs[char])
            widget.mark_set("insert", "insert-1c")
            return "break"

        return None

    def _in_string_before(self, widget, index):
        """True if `index` sits inside an open string (masked scan)."""
        text = widget.get("1.0", index)
        sentinel = chr(0)
        masked = self._mask_code_line(text + sentinel)
        return len(masked) > 0 and masked[-1] != sentinel

    def _comment_prefix(self):
        """Comment prefix for the current language (# Python, // C/C++/Java/JS/TS/Go/Rust/PHP)."""
        lang = (self.lang_var.get() or "").lower()
        if lang in ("c", "cpp", "c++", "java", "javascript", "typescript",
                    "go", "rust", "php", "csharp", "c#", "scala", "kotlin",
                    "swift", "dart"):
            return "//"
        return "#"

    def _toggle_comment(self, event=None):
        widget = self.code_text
        prefix = self._comment_prefix()
        selection = widget.tag_ranges("sel")
        saved_selection = None
        if selection:
            start, end = selection
            saved_selection = (str(start), str(end))
            first = int(str(start).split(".")[0])
            last = int(str(end).split(".")[0])
            if str(end).endswith(".0") and last > first:
                last -= 1
        else:
            first = last = int(widget.index("insert").split(".")[0])
        marker = prefix + " "
        original_lines = []
        for line in range(first, last + 1):
            original_lines.append(widget.get("%d.0" % line, "%d.end" % line))
        # Comment all selected lines unless every non-blank line is already
        # commented; then uncomment all. Blank lines are skipped.
        non_blank = [t for t in original_lines if t.strip()]
        all_commented = bool(non_blank) and all(
            t.lstrip(" \t").startswith(prefix) for t in non_blank)
        new_lines = []
        for text in original_lines:
            if not text.strip():
                new_lines.append(text)  # skip blank lines
                continue
            leading = len(text) - len(text.lstrip(" "))
            body = text[leading:]
            if all_commented:
                if body.startswith(marker):
                    new_text = text[:leading] + body[len(marker):]
                elif body.startswith(prefix):
                    new_text = text[:leading] + body[len(prefix):].lstrip(" ")
                else:
                    new_text = text
                new_lines.append(new_text)
            else:
                new_lines.append(text[:leading] + marker + text[leading:])
        # one undo step for the whole toggle
        widget.edit_separator()
        widget.replace("%d.0" % first, "%d.end" % last, chr(10).join(new_lines))
        widget.edit_separator()
        if saved_selection is not None:
            widget.tag_remove("sel", "1.0", "end")
            widget.tag_add("sel", saved_selection[0], saved_selection[1])
        return "break"

    def _find_in_code_prompt(self, event=None):
        needle = simpledialog.askstring("Find in code", "Find:",
                                        parent=self.code_text)
        if needle:
            self._find_in_code(needle, 1)
        return "break"

    def _goto_line_prompt(self, event=None):
        number = simpledialog.askinteger("Go to line", "Line number:",
                                         parent=self.code_text)
        if number is not None:
            self._goto_line(number)
        return "break"

    def run_code(self):
        if not getattr(self, "editor_run_var", tk.BooleanVar(value=True)).get():
            messagebox.showwarning("Run code",
                                  "Enable Run code in Editor settings first.")
            return
        try:
            code = self._code()
        except ValueError:
            code = ""
        if not code.strip():
            self.run_output_text.configure(state="normal")
            self.run_output_text.delete("1.0", "end")
            self.run_output_text.insert("1.0", "No code to run.")
            self.run_output_text.configure(state="disabled")
            self.status.set("No code to run")
            return
        self.run_btn.configure(state="disabled")
        self.status.set("Running code...")
        self.run_output_text.configure(state="normal")
        self.run_output_text.delete("1.0", "end")
        self.run_output_text.insert("1.0", "Running...")
        self.run_output_text.configure(state="disabled")
        self._run_result = None
        self._run_poll_after = self.after(50, self._poll_run_code)

        def worker():
            try:
                with tempfile.TemporaryDirectory(prefix="insert-code-run-") as wd:
                    result = subprocess.run(
                        [sys.executable, "-c", code], cwd=wd,
                        capture_output=True, text=True, timeout=10)
                output = "exit %d\n" % result.returncode
                if result.stdout:
                    output += result.stdout
                if result.stderr:
                    output += result.stderr
            except subprocess.TimeoutExpired:
                output = "Timed out after 10 seconds."
            except Exception as exc:
                output = "Error: %s" % exc
            self._run_result = output

        threading.Thread(target=worker, daemon=True).start()

    def _poll_run_code(self):
        self._run_poll_after = None
        if self._run_result is None:
            self._run_poll_after = self.after(50, self._poll_run_code)
            return
        self._finish_run(self._run_result)
        self._run_result = None

    def _finish_run(self, output):
        self.run_output_text.configure(state="normal")
        self.run_output_text.delete("1.0", "end")
        self.run_output_text.insert("1.0", output)
        self.run_output_text.configure(state="disabled")
        self.status.set("Run finished")
        if getattr(self, "editor_run_var", None) and self.editor_run_var.get():
            self.run_btn.configure(state="normal")
        self._apply_editor_settings()
        self._update_action_states()

    def _code_without_ghost(self):
        text = self.code_text.get("1.0", "end-1c")
        widget = self.code_text
        if ("ghost_start" in widget.mark_names()
                and "ghost_end" in widget.mark_names()):
            start = self._index_to_offset(text, widget.index("ghost_start"))
            end = self._index_to_offset(text, widget.index("ghost_end"))
            text = text[:start] + text[end:]
        return text

    def _clear_ghost(self):
        widget = self.code_text
        if ("ghost_start" in widget.mark_names()
                and "ghost_end" in widget.mark_names()):
            widget.delete("ghost_start", "ghost_end")
            widget.mark_unset("ghost_start")
            widget.mark_unset("ghost_end")
        self.ghost_word = ""

    def _maybe_ghost(self):
        if not self.editor_ghost_var.get() or not getattr(self, "code_text", None):
            return
        line = self.code_text.get("insert linestart", "insert")
        match = re.search(r"(?<![A-Za-z_0-9])[A-Za-z_][A-Za-z_0-9]*$", line)
        if not match or len(match.group(0)) < 2:
            return
        following = self.code_text.get("insert", "insert+1c")
        if following and (following.isalnum() or following == "_"):
            return
        prefix = match.group(0)
        words = KEYWORDS.get(self.lang_var.get(), KEYWORDS["python"])
        suggestion = next((word for word in words
                           if word.lower().startswith(prefix.lower())
                           and len(word) > len(prefix)), None)
        if suggestion is None:
            return
        widget = self.code_text
        widget.mark_set("ghost_start", "insert")
        widget.mark_gravity("ghost_start", "left")
        widget.insert("insert", suggestion[len(prefix):], "ghost")
        widget.mark_gravity("ghost_start", "right")
        widget.mark_set("ghost_end", "insert")
        widget.mark_gravity("ghost_end", "left")
        widget.mark_set("insert", "ghost_start")
        self.ghost_word = suggestion

    def _dismiss_ghost(self, event=None):
        if getattr(self, "ghost_word", ""):
            self._clear_ghost()
            return "break"
        return None

    def _unindent_selection(self, event=None):
        widget = self.code_text
        size = self._indent_size()
        selection = widget.tag_ranges("sel")
        if selection:
            start, end = selection
            first = int(str(start).split(".")[0])
            last = int(str(end).split(".")[0])
            if str(end).endswith(".0") and last > first:
                last -= 1
        else:
            first = last = int(widget.index("insert").split(".")[0])
        for line in range(first, last + 1):
            text = widget.get("%d.0" % line, "%d.end" % line)
            remove = min(size, len(text) - len(text.lstrip(" ")))
            if remove:
                widget.delete("%d.0" % line, "%d.%d" % (line, remove))
        return "break"

    def _accept_ghost(self, event=None):
        if not getattr(self, "ghost_word", ""):
            size = self._indent_size()
            widget = self.code_text
            if widget.tag_ranges("sel"):
                start, end = widget.tag_ranges("sel")
                first = int(str(start).split(".")[0])
                last = int(str(end).split(".")[0])
                end_str = str(end)
                if end_str.endswith(".0") and last > first:
                    last -= 1
                for line in range(last, first - 1, -1):
                    widget.insert("%d.0" % line, " " * size)
            else:
                widget.insert("insert", " " * size)
            return "break"
        widget = self.code_text
        prefix = widget.get("insert linestart", "insert")
        match = re.search(r"[A-Za-z_][A-Za-z_0-9]*$", prefix)
        prefix = match.group(0) if match else ""
        word = self.ghost_word
        self._clear_ghost()
        if prefix:
            widget.delete("insert-%dc" % len(prefix), "insert")
        widget.insert("insert", word)
        self._on_code_edited()
        self._update_gutter()
        self._schedule_highlight()
        return "break"

    def show_editor_settings(self):
        top = tk.Toplevel(self)
        top.title("Editor settings")
        top.geometry("400x280")
        top.transient(self)
        frame = ttk.LabelFrame(top, text=" Editor ", padding=10)
        frame.pack(fill="x", padx=10, pady=10)
        for row, (label, var) in enumerate((
                ("Live syntax highlighting", self.editor_highlight_var),
                ("Line numbers + current line", self.editor_lines_var),
                ("Auto-indent and pairing", self.editor_autopair_var),
                ("Inline ghost suggestions (Tab to accept)", self.editor_ghost_var),
                ("Highlight code blocks in preview", self.preview_highlight_var),
                ("Enable Run code", self.editor_run_var),
        )):
            ttk.Checkbutton(frame, text=label, variable=var,
                            command=self._apply_editor_settings
                            ).grid(row=row, column=0, sticky="w")
        ttk.Label(frame, text="Indent size:").grid(row=6, column=0, sticky="w", pady=(8, 0))
        ttk.Spinbox(frame, from_=2, to=8, width=4,
                    textvariable=self.editor_indent_var
                    ).grid(row=6, column=1, sticky="w", pady=(8, 0))
        ttk.Label(frame, text="Context lines:").grid(row=7, column=0, sticky="w", pady=(8, 0))
        ttk.Spinbox(frame, from_=0, to=4, width=4,
                    textvariable=self.context_lines_var,
                    command=lambda: (self._refresh_context_width(), self.rebuild_preview())
                    ).grid(row=7, column=1, sticky="w", pady=(8, 0))
        ttk.Button(top, text="Close", command=top.destroy).pack(pady=8)

    def _on_code_edited(self, event=None):
        if self.code_source.get().startswith("Source: none"):
            self.code_source.set("Source: pasted here")
        self._schedule_syntax_check()
        self._update_action_states()

    def _schedule_syntax_check(self):
        self._schedule_syntax_idle()

    def _check_syntax(self):
        self._syntax_after = None
        self._update_current_line()
        code = self._code_without_ghost()
        self._syntax_error_line = 0
        if not code.strip():
            self.syntax_var.set("Syntax: empty")
            self.syntax_label.configure(foreground="#666666")
            return
        if self.lang_var.get() != "python":
            self.syntax_var.set("Syntax: " + self.lang_var.get() + " (not checked)")
            self.syntax_label.configure(foreground="#666666")
            return
        try:
            ast.parse(code)
        except SyntaxError as exc:
            self._syntax_error_line = exc.lineno or 0
            self.syntax_var.set("Syntax: error (line %s)" % exc.lineno)
            self.syntax_label.configure(foreground="#c00000")
        else:
            self.syntax_var.set("Syntax: OK")
            self.syntax_label.configure(foreground="#008000")

    def _code(self):
        code = self._code_without_ghost()
        if not code.strip():
            raise ValueError("Paste Python code in the box or load a .py file first.")
        return code

    # ---------- document preview navigation ----------

    def refresh(self):
        if self.pdf_view:
            self.pdf_view = None
            self.pdf_button.configure(text="PDF source…", command=self.open_pdf_source)
        path = self.doc_var.get().strip()
        if not path or not os.path.isfile(path):
            self.status.set("Document not found: " + path)
            return
        try:
            # 6.1: one load + one parse per GUI action
            if getattr(self, "_manual_path", None) != path:
                engine.clear_manual_marks()
                self._manual_code_idx.clear()
                self._manual_not_code_idx.clear()
                self._manual_path = path
            self._detection = {}
            self.rows, self.para_info, self.code_flags = engine.read_document(
                path, self._manual_code_idx, self._manual_not_code_idx, detection=self._detection)
            # NOTE: undo history is kept in memory in change order; it is never
            # rebuilt from the backups folder (and redo points stay out of it).
        except Exception as exc:
            messagebox.showerror("Cannot read document", str(exc))
            return
        self.selected = None
        self.hit_pos = -1
        self.code_block_target = None
        self.rebuild_preview()
        self.status.set("Loaded %d elements from %s" % (len(self.rows), os.path.basename(path)))

    def _block_at(self, idx):
        """Return (start, count) of the code block containing idx, or None."""
        if idx not in self.code_flags:
            return None
        start = idx
        while start > 0 and self.rows[start - 1][0] in self.code_flags:
            start -= 1
        count = 1
        while start + count < len(self.rows) and self.rows[start + count][0] in self.code_flags:
            count += 1
        return start, count

    def edit_code_block(self):
        """Load an existing highlighted block into the code box for editing."""
        if self.pdf_view:
            return self._load_pdf_block(self.selected)
        if self.selected is None:
            messagebox.showwarning("Edit code block",
                                   "Click a line inside a code block first.")
            return
        # 8.5/singular edit: contiguous single code block; do NOT bridge noise or merge next listing
        block = self._block_at(self.selected)
        if not block:
            messagebox.showwarning("Edit code block",
                                   "The selected paragraph is not part of an inserted code block.")
            return
        start, count = block
        source = self._current_document_path()
        try:
            _, data = engine.load(source)
            text = engine.code_block_text(data, start, count)
        except Exception as exc:
            messagebox.showerror("Edit code block", str(exc))
            return
        # extracted code for a programming language must be syntactically indented; preserve spaces/tabs otherwise
        try:
            import code_repair
            if (self.lang_var.get() or "").lower() in ("python", "py", "python3"):
                text, _warnings, _removed = code_repair.normalize_block(text, language="python", apply_noise_removal=False)
        except Exception:
            pass
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", text)
        self.code_source.set("Source: code block #%d" % start)
        self.code_block_target = (start, count)
        self._update_code_block_state()
        self._schedule_editor_refresh()   # programmatic load: syntax + left-pane highlighting
        self.status.set("Editing code block #%d — Insert will replace it." % start)

    def match_previous_heading(self):
        """Re-point the selected heading at the previous heading's list."""
        if self.selected is None:
            messagebox.showwarning("Match heading", "Select a heading in the preview first.")
            return
        info = self.para_info.get(self.selected)
        if not info or not (info.get("style") or "").startswith("Heading"):
            messagebox.showwarning("Match heading", "The selected paragraph is not a heading.")
            return
        previous = None
        for j in range(self.selected - 1, -1, -1):
            candidate = self.para_info.get(j)
            if (candidate and (candidate.get("style") or "").startswith("Heading")
                    and candidate.get("text", "").strip()
                    and candidate.get("num_id") and candidate["num_id"] != "0"):
                previous = (j, candidate)
                break
        if previous is None:
            messagebox.showwarning("Match heading", "No earlier numbered heading found.")
            return
        idx = self.selected
        source = self._current_document_path()
        self._record_history(source, "match heading numbering")
        try:
            backup_path = engine.set_paragraph_numbering(
                source, idx, previous[1]["num_id"], previous[1]["ilvl"],
                out=self._output_target(), backup=self.backup_var.get())
        except Exception as exc:
            messagebox.showerror("Match heading", str(exc))
            return
        self.last_output = self._output_target() or source
        extra = "\nBackup: " + backup_path if backup_path else ""
        self.status.set("Heading #%d now follows heading #%d%s" % (idx, previous[0], extra))
        self.refresh()
        self.select_row(idx)
        self.preview.see("%d.0" % (self.display_rows.index(idx) + 1)
                         if idx in self.display_rows else "1.0")

    def fix_heading_lists(self):
        """Detect headings of one style on different lists and unify them."""
        source = self._current_document_path()
        if not source or not os.path.isfile(source):
            messagebox.showwarning("Fix headings", "No document loaded.")
            return
        try:
            _, data = engine.load(source)
            rows = engine.describe_paragraphs(data)
        except Exception as exc:
            messagebox.showerror("Fix headings", str(exc))
            return
        groups = {}
        for info in rows.values():
            style = info.get("style") or ""
            if style.startswith("Heading") and info.get("text", "").strip():
                groups.setdefault(style, set()).add(info.get("num_id"))
        mismatched = {s: ids for s, ids in groups.items()
                      if len({x for x in ids if x and x != "0"}) > 1}
        if not mismatched:
            messagebox.showinfo("Fix headings",
                                "Each heading style already uses a single list.")
            return
        detail = "\n".join(
            "%s: %s" % (style, ", ".join(str(x) for x in ids))
            for style, ids in sorted(mismatched.items()))
        if not messagebox.askyesno(
                "Fix headings",
                "These heading styles use several lists:\n\n" + detail +
                "\n\nUnify them onto one list per style?"):
            return
        self._record_history(source, "fix heading lists")
        try:
            fixed, master = engine.fix_heading_numbering(
                source, out=self._output_target(), backup=self.backup_var.get())
        except Exception as exc:
            messagebox.showerror("Fix headings", str(exc))
            return
        self.last_output = self._output_target() or source
        self.refresh()
        self.status.set("Fixed %d headings (list N%s)" % (len(fixed), master))

    def copy_style_to_selected(self):
        """Apply the active paragraph's style/numbering to Ctrl-selected lines."""
        targets = [i for i in self.multi_selection if i != self.selected]
        if self.selected is None or not targets:
            messagebox.showwarning(
                "Copy style", "Ctrl+click other paragraphs first, then click Copy style.")
            return
        source = self._current_document_path()
        self._record_history(source, "copy style to selection")
        try:
            changed, backup_path = engine.copy_paragraph_format(
                source, self.selected, targets,
                out=self._output_target(), backup=self.backup_var.get())
        except Exception as exc:
            messagebox.showerror("Copy style", str(exc))
            return
        self.last_output = self._output_target() or source
        self.refresh()
        self.status.set("Copied style to %d paragraph(s)" % changed)

    def open_backups(self):
        source = self._current_document_path()
        backups = engine.list_backups(source)
        if not backups:
            messagebox.showwarning("Backups", "No backups found for this document.")
            return
        BackupDialog(self, source, backups)

    def open_table_cell(self):
        source = self._current_document_path()
        if not source or not os.path.isfile(source):
            messagebox.showwarning("Table cell", "Choose a valid Word document first.")
            return
        cells = engine.list_table_paragraphs(source)
        if not cells:
            messagebox.showinfo("Table cell", "This document has no table paragraphs.")
            return
        TableCellDialog(self, source, cells)

    def open_replace(self):
        ReplaceDialog(self)

    def open_page_preview(self):
        """Opt-in: render the actual document pages through LibreOffice."""
        source = self._current_document_path()
        if not source or not os.path.isfile(source):
            messagebox.showwarning("Page preview", "Choose a valid Word document first.")
            return
        self.status.set("Rendering pages with LibreOffice…")
        self.update_idletasks()
        try:
            pdf = engine.render_pdf(source)
            images = engine.render_preview_images(pdf)
        except Exception as exc:
            messagebox.showerror("Page preview", str(exc))
            return
        PagePreviewWindow(self, images)

    def _on_fold_changed(self):
        """Toggling folding starts fresh: no block stays expanded."""
        self.expanded_blocks.clear()
        self._rebuild_preview_keeping_view()

    def rebuild_preview(self):
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.display_rows = []
        self.folded_rows = {}

        heading_colors = ["#1a5fb4", "#c01c28", "#26a269", "#813d9c", "#e5a50a", "#3584e4"]
        seen_lists = {}
        for info in self.para_info.values():
            style = info.get("style") or ""
            if not style.startswith("Heading"):
                continue
            key = info.get("num_id") or "none"
            if key not in seen_lists:
                seen_lists[key] = heading_colors[len(seen_lists) % len(heading_colors)]
            self.preview.tag_configure(
                "h_" + key, foreground=seen_lists[key],
                font=("TkDefaultFont", 9, "bold"))

        scores = (getattr(self, "_detection", None) or {}).get("scores") or {}
        likely_flags = {i for i in self.code_flags if scores.get(i, 1.0) < 1.0}

        def add_prefix(idx):
            self.display_rows.append(idx)
            mark = " ?" if idx in likely_flags else "  "
            self.preview.insert("end", "%4d%s" % (idx, mark), "gutter")

        code_tokens = {}
        if self.preview_highlight_var.get() and self.code_flags:
            i = 0
            while i < len(self.rows):
                if self.rows[i][0] not in self.code_flags:
                    i += 1
                    continue
                start = i
                while i < len(self.rows) and self.rows[i][0] in self.code_flags:
                    i += 1
                source = "\n".join(self.rows[k][1] for k in range(start, i))
                language = engine.guess_language(source)
                lines = self._tokens_for(source, language)
                for offset, index in enumerate(range(start, i)):
                    if offset < len(lines):
                        code_tokens[index] = lines[offset]

        i = 0
        while i < len(self.rows):
            idx, text, image = self.rows[i]
            starts_block = (i == 0 or self.rows[i - 1][0] not in self.code_flags)
            if (self.fold_var.get() and idx in self.code_flags and starts_block):
                j = i
                while j < len(self.rows) and self.rows[j][0] in self.code_flags:
                    j += 1
                if idx not in self.expanded_blocks:
                    add_prefix(idx)
                    self.folded_rows[len(self.display_rows)] = idx
                    self.preview.insert(
                        "end", "[%sCODE BLOCK · %d lines] (click to expand)\n"
                        % ("? " if idx in likely_flags else "", j - i), "code")
                    i = j
                    continue
            if self.skip_var.get() and not image and not text.strip():
                i += 1
                continue
            add_prefix(idx)
            info = self.para_info.get(idx, {})
            style = info.get("style") or ""
            if image:
                label, tag = "[IMAGE]", "image"
            elif not text.strip():
                label, tag = "(blank paragraph)", "blank"
            else:
                label, tag = " ".join(text.split()), None
            if idx in code_tokens:
                for value, ttype in code_tokens[idx]:
                    self.preview.insert("end", value, self._editor_token_tag(ttype))
                self.preview.insert("end", "\n")
                i += 1
                continue
            if style.startswith("Heading"):
                level = style[len("Heading"):] or "?"
                badge = "  [H%s · N%s]" % (level, info.get("num_id") or "none")
                label += badge
                tag = "h_" + (info.get("num_id") or "none")
            self.preview.insert("end", label + "\n", tag)
            i += 1
        self.preview.configure(state="disabled")
        self.refresh_matches()
        self._apply_current()
        self._apply_multi()
        self._update_context()

    def _rebuild_preview_keeping_view(self):
        view = self.preview.yview()
        self.rebuild_preview()
        self.after_idle(lambda: self.preview.yview("moveto", view[0]))

    def on_preview_click(self, event):
        line = int(self.preview.index("@%d,%d" % (event.x, event.y)).split(".")[0])
        if line in self.folded_rows:
            self.expanded_blocks.add(self.folded_rows[line])
            self._rebuild_preview_keeping_view()
            return
        if (self.fold_var.get() and 1 <= line <= len(self.display_rows)
                and self.display_rows[line - 1] in self.expanded_blocks
                and self.display_rows[line - 1] in self.code_flags):
            self.expanded_blocks.discard(self.display_rows[line - 1])
            self._rebuild_preview_keeping_view()
            return
        if 1 <= line <= len(self.display_rows):
            idx = self.display_rows[line - 1]
            if getattr(event, "state", 0) & 0x0004:  # Ctrl+click
                if idx in self.multi_selection:
                    self.multi_selection.discard(idx)
                else:
                    self.multi_selection.add(idx)
                self.selected = idx
                self._apply_multi()
                return
            self.multi_selection.clear()
            self._apply_multi()
            self.select_row(idx)

    def select_row(self, idx, scroll=False):
        self.selected = idx
        if self.code_block_target and idx not in self.code_flags:
            self.code_block_target = None
            self._update_code_block_state()
            self.status.set("Code block edit cancelled.")
        self._apply_current()
        if idx in self.display_rows:
            line = self.display_rows.index(idx) + 1
            if scroll:
                self.preview.see("%d.0" % line)
        self._update_context()

    def _apply_multi(self):
        self.preview.tag_remove("multi", "1.0", "end")
        for idx in self.multi_selection:
            if idx in self.display_rows:
                line = self.display_rows.index(idx) + 1
                self.preview.tag_add("multi", "%d.0" % line, "%d.end" % line)

    def _apply_current(self):
        self.preview.tag_remove("current", "1.0", "end")
        if self.selected is not None and self.selected in self.display_rows:
            line = self.display_rows.index(self.selected) + 1
            self.preview.tag_add("current", "%d.0" % line, "%d.end" % line)

    def _fit_text(self, text, width):
        """Truncate text with ... only when it exceeds the measured pixel width."""
        if self.context_font.measure(text) <= width:
            return text
        low, high = 0, len(text)
        while low < high:
            middle = (low + high + 1) // 2
            if self.context_font.measure(text[:middle] + "...") <= width:
                low = middle
            else:
                high = middle - 1
        return text[:low] + "..."

    def _render_context(self):
        width = self.context_label.winfo_width() - 6
        if width <= 40:
            width = max(40, self.context_frame.winfo_width() - 12)
        shown = [self._fit_text(line, width) for line in self.context_full]
        self.context_var.set("\n".join(shown))
        if getattr(self, "context_tip", None):
            self.context_tip.text = "\n".join(self.context_full)

    def _refresh_context_width(self):
        self._render_context()

    def _update_context(self):
        if self.selected is None:
            self.context_full = ["No paragraph selected", "", ""]
        else:
            idx = self.selected
            _, text, image = self.rows[idx]
            selected = "[IMAGE]" if image else (" ".join(text.split()) or "(empty paragraph)")

            def context_line(position):
                if position < 0 or position >= len(self.rows):
                    return "none"
                _, value, has_image = self.rows[position]
                return "[IMAGE]" if has_image else (
                    " ".join(value.split()) or "(empty paragraph)")

            self.context_full = ["Selected #%d: %s" % (idx, selected),
                                 "Before: %s" % context_line(idx - 1),
                                 "After: %s" % context_line(idx + 1)]
        self._render_context()

    def refresh_matches(self):
        self.preview.tag_remove("match", "1.0", "end")
        self.search_hits = []
        self.hit_pos = -1
        needle = self.search_var.get().strip().lower()
        if not needle:
            return
        for line, idx in enumerate(self.display_rows, start=1):
            _, text, image = self.rows[idx]
            label = "[IMAGE]" if image else " ".join(text.split()).lower()
            if needle in label or needle == str(idx):
                self.preview.tag_add("match", "%d.0" % line, "%d.end" % line)
                self.search_hits.append(idx)

    def find_next(self, step):
        if not self.search_hits:
            return
        self.hit_pos = (self.hit_pos + step) % len(self.search_hits)
        self.select_row(self.search_hits[self.hit_pos], scroll=True)

    # ---------- style, preview, insertion ----------

    def _on_theme(self, *_):
        theme = self.theme_var.get()
        if theme == "Dark":
            self.bg_var.set("1E1E1E")
        elif theme == "Plain black":
            self.bg_var.set("FFFFFF")
        elif theme == "Editor (Geany-like)":
            self.bg_var.set("F7F7F7")

    def pick_color(self):
        chosen = colorchooser.askcolor(
            title="Code background color",
            initialcolor="#" + (self.bg_var.get() or "F7F7F7"))
        if chosen and chosen[1]:
            self.bg_var.set(chosen[1].lstrip("#").upper())

    def _style(self):
        theme = self.theme_var.get()
        try:
            size = int(self.size_var.get())
        except ValueError:
            raise ValueError("Font size must be a whole number")
        fill = self.bg_var.get().strip().lstrip("#")
        if len(fill) != 6:
            raise ValueError("Background must be a 6-digit hex color, e.g. F7F7F7")
        return theme, self.font_var.get().strip() or default_font(), size * 2, fill

    def open_structured(self):
        if self.pdf_view:
            messagebox.showinfo("Structured text", "Structured editing of Word is unavailable while a PDF source is open.")
            return
        doc = self._current_document_path()
        if not doc or not os.path.isfile(doc):
            messagebox.showerror("Structured text", "Choose a valid Word document first.")
            return
        if self.selected is None:
            messagebox.showerror(
                "Structured text", "Click a line in the preview to choose where to insert.")
            return
        try:
            _, data = engine.load(doc)
            styles = ["Normal"] + engine.read_heading_styles(data)
            info = engine.paragraph_info(data, self.selected)
            style_info = engine.read_style_fonts(data)
        except Exception as exc:
            messagebox.showerror("Structured text", str(exc))
            return
        StructuredDialog(self, doc, self.selected, styles, info, style_info)

    def preview_colors(self):
        try:
            code = self._code()
            theme, font_name, size, fill = self._style()
        except Exception as exc:
            messagebox.showerror("Preview error", str(exc))
            return

        top = tk.Toplevel(self)
        top.title("Preview — " + theme)
        top.geometry("820x620")
        colors = engine.THEMES.get(theme, {})
        base_pt = max(6, size // 2)
        normal = tkfont.Font(family=font_name, size=base_pt)
        italic = normal.copy()
        italic.configure(slant="italic")

        text = tk.Text(top, wrap="none", font=normal, background="#" + fill,
                       foreground="#000000" if theme != "Dark" else "#D4D4D4",
                       padx=10, pady=10)
        sb = ttk.Scrollbar(top, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=sb.set)
        text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        configured = set()
        for line in engine.tokenize_lines(code, self.lang_var.get()):
            for value, ttype in line:
                color = engine.color_for(ttype, colors)
                tag = "tok_" + color
                if tag not in configured:
                    text.tag_configure(tag, foreground="#" + color,
                                       font=italic if engine.is_comment(ttype) else normal)
                    configured.add(tag)
                text.insert("end", value, tag)
            text.insert("end", "\n")
        text.configure(state="disabled")
        ttk.Button(top, text="Close", command=top.destroy).pack(pady=6)

    def insert(self):
        if self.pdf_view:
            messagebox.showinfo("Insert", "The preview shows a PDF (read-only). Use \"Back to the Word document\" "
                                          "first, then choose where to insert.")
            return
        doc = self._current_document_path()
        if not doc or not os.path.isfile(doc):
            messagebox.showerror("Insert", "Choose a valid Word document first.")
            return
        if self.selected is None:
            messagebox.showerror("Insert", "Click a line in the document preview to choose where to insert.")
            return
        inserted_at = self.selected
        replacing = self.code_block_target is not None
        start = self.code_block_target[0] if replacing else None
        old_count = self.code_block_target[1] if replacing else None
        source = doc
        try:
            code = self._code()
            if self.lang_var.get() == "python":
                try:
                    ast.parse(code)
                except SyntaxError as exc:
                    if not messagebox.askyesno(
                            "Syntax warning",
                            "The code has a syntax error on line %s:\n%s\n\nInsert anyway?"
                            % (exc.lineno, exc.msg)):
                        return
            theme, font_name, size, fill = self._style()
            out = self._output_target()
            self._record_history(source, "replace code block" if replacing else "insert code")
            self._manual_code_idx.clear()           # body indexes shift after an edit
            self._manual_not_code_idx.clear()
            if replacing:
                count, backup_path = engine.replace_code_block(
                    source, start, old_count, code, out=out, theme=theme,
                    font=font_name, size=size, fill=fill,
                    backup=self.backup_var.get(), language=self.lang_var.get())
            elif self.place_var.get() == "replace":
                info = self.para_info.get(self.selected, {}) or {}
                style = info.get("style") or None
                numbering = "keep"
                level = int(info.get("ilvl") or 0)
                changed, backup_path = engine.edit_paragraph(
                    source, inserted_at, text=code, style=style, numbering=numbering,
                    level=level, font=font_name, size=size, bold=False, color=None,
                    italic=False, out=out, backup=self.backup_var.get())
                count = 1 if changed else 0
            else:
                count, backup_path = engine.insert_code(
                    doc, code, inserted_at, out=out, theme=theme,
                    font=font_name, size=size, fill=fill,
                    backup=self.backup_var.get(), language=self.lang_var.get(),
                    position=self.place_var.get())
        except Exception as exc:
            messagebox.showerror("Insert failed", str(exc))
            return

        target = out or source
        if out:
            self._activate_document(target, keep_history=True)
            self.mode_var.set("backup")
            self.out_var.set("")
        else:
            self.last_output = None
            self.doc_var.set(target)
            self.code_block_target = None
            self._update_code_block_state()
            self.refresh()
        extra = "\nBackup saved as " + backup_path if backup_path else ""
        if replacing:
            messagebox.showinfo(
                "Done", "Replaced code block #%d with %d highlighted lines%s"
                % (start, count, extra))
            self.status.set("Replaced code block #%d (%d lines)" % (start, count))
            self.select_row(min(start + 1, len(self.rows) - 1), scroll=True)
            return
        if self.place_var.get() == "replace":
            messagebox.showinfo("Done", "Replaced paragraph #%d with inserted content%s"
                                % (inserted_at, extra))
            self.status.set("Replaced paragraph #%d" % inserted_at)
            self.select_row(inserted_at, scroll=True)
            return
        messagebox.showinfo("Done", "Inserted %d highlighted lines after paragraph #%d\ninto %s%s"
                            % (count, inserted_at, target, extra))
        self.status.set("Inserted %d lines into %s" % (count, os.path.basename(target)))
        self.select_row(inserted_at + 1, scroll=True)


NUMBERING_LABELS = [
    ("None", None),
    ("Keep existing", "keep"),
    ("Continue previous", "continue"),
    ("1. 2. 3.", "decimal"),
    ("1) 2) 3)", "1)"),
    ("(a) (b) (c)", "(a)"),
    ("a. b. c.", "a."),
    ("a) b) c)", "lowerLetter"),
    ("A. B. C.", "A."),
    ("A) B) C)", "upperLetter"),
    ("i) ii) iii)", "lowerRoman"),
    ("I. II. III.", "upperRoman"),
    ("1 / 1.1 / 1.1.1 (legal)", "legal"),
    ("• bullet", "bullet"),
]
NUMBERING_MAP = dict(NUMBERING_LABELS)
FORMAT_TO_LABEL = {value: label for label, value in NUMBERING_LABELS
                   if value not in (None, "keep", "continue")}


class StructuredDialog(tk.Toplevel):
    """Compose headings and numbered items in one insertion."""

    def __init__(self, parent, doc, insert_at, styles, info=None, style_info=None):
        super().__init__(parent)
        self.parent_app = parent
        self.doc = doc
        self.insert_at = insert_at
        self.styles = styles
        self.info = info or {}
        self.style_info = style_info or {}
        self.row_frames = []
        self.tooltips = {}
        self.title("Structured text — headings and lists")
        self.geometry("740x560")
        self.minsize(640, 430)
        self.transient(parent)
        self._build()
        self.add_row({"style": "Normal", "numbering": "A) B) C)", "level": "1"})
        self._apply_mode()

    def _tip(self, widget, text):
        self.tooltips[widget] = text
        Tooltip(widget, text)
        return widget

    def _build(self):
        ttk.Label(self, text="Edit the paragraph you selected, or insert new paragraphs "
                  "after it. Rows are applied in order.",
                  wraplength=700).pack(anchor="w", padx=12, pady=(10, 4))

        mode_bar = ttk.Frame(self)
        mode_bar.pack(fill="x", padx=12)
        self.mode_var = tk.StringVar(value="edit")
        self._tip(ttk.Radiobutton(mode_bar, text="Edit selected paragraph",
                                  variable=self.mode_var, value="edit",
                                  command=self._apply_mode),
                  "Restyle or rewrite the paragraph you clicked in the preview"
                  ).pack(side="left")
        self._tip(ttk.Radiobutton(mode_bar, text="Insert new paragraphs",
                                  variable=self.mode_var, value="insert",
                                  command=self._apply_mode),
                  "Add rows as new paragraphs at the chosen insertion point"
                  ).pack(side="left", padx=12)

        style_bar = ttk.LabelFrame(self, text=" Text style ", padding=6)
        style_bar.pack(fill="x", padx=12)
        font_list = ["Consolas", "Courier New", "DejaVu Sans Mono",
                     "Liberation Mono", "Menlo", "Times New Roman",
                     "Calibri", "Arial"]
        ttk.Label(style_bar, text="Body font:").grid(row=0, column=0, sticky="w", padx=(0, 5))
        self.font_var = tk.StringVar(value=self.parent_app.font_var.get() or default_font())
        self._tip(ttk.Combobox(style_bar, textvariable=self.font_var, width=20,
                               values=font_list),
                  "Font used for body/list rows").grid(row=0, column=1)
        ttk.Label(style_bar, text="Size (pt):").grid(row=0, column=2, sticky="w", padx=(14, 5))
        self.size_var = tk.StringVar(value=self.parent_app.size_var.get())
        self._tip(ttk.Spinbox(style_bar, from_=8, to=24, textvariable=self.size_var, width=5),
                  "Font size in points for body/list rows").grid(row=0, column=3)
        self.bold_var = tk.BooleanVar(value=True)
        self._tip(ttk.Checkbutton(style_bar, text="Bold headings", variable=self.bold_var),
                  "Make heading rows bold").grid(row=0, column=4, sticky="w", padx=(14, 0))

        ttk.Label(style_bar, text="Heading font:").grid(row=1, column=0, sticky="w", padx=(0, 5), pady=(6, 0))
        self.heading_font_var = tk.StringVar(value="")
        self._tip(ttk.Combobox(style_bar, textvariable=self.heading_font_var, width=20,
                               values=font_list),
                  "Fallback font for headings when not matching the document style"
                  ).grid(row=1, column=1, pady=(6, 0))
        ttk.Label(style_bar, text="Size (pt):").grid(row=1, column=2, sticky="w", padx=(14, 5), pady=(6, 0))
        self.heading_size_var = tk.StringVar(value="")
        self._tip(ttk.Spinbox(style_bar, from_=8, to=24,
                              textvariable=self.heading_size_var, width=5),
                  "Fallback heading size in points"
                  ).grid(row=1, column=3, pady=(6, 0))
        self.use_style_var = tk.BooleanVar(value=True)
        self._tip(ttk.Checkbutton(style_bar, text="Match heading style",
                                  variable=self.use_style_var),
                  "Use the document's Heading style font and size (e.g. Heading 4 = 13 pt)"
                  ).grid(row=1, column=4, sticky="w", padx=(14, 0), pady=(6, 0))

        ttk.Label(style_bar, text="Color:").grid(row=2, column=0, sticky="w", padx=(0, 5), pady=(6, 0))
        self.color_var = tk.StringVar(value="")
        self._tip(ttk.Entry(style_bar, textvariable=self.color_var, width=12),
                  "Optional text colour as six hex digits, without #"
                  ).grid(row=2, column=1, sticky="w", pady=(6, 0))
        ttk.Label(style_bar, text="optional hex, no #", foreground="#666666"
                  ).grid(row=2, column=2, columnspan=3, sticky="w", padx=(10, 0), pady=(6, 0))

        head = ttk.Frame(self)
        head.pack(fill="x", padx=12, pady=(10, 2))
        for label, width in (("Text", 36), ("Style", 14), ("Numbering", 16), ("Level", 5)):
            ttk.Label(head, text=label, width=width, anchor="w").pack(side="left", padx=4)
        ttk.Label(head, text="", width=3).pack(side="left")

        area = ttk.Frame(self)
        area.pack(fill="both", expand=True, padx=12, pady=4)
        self.row_canvas = tk.Canvas(area, highlightthickness=0)
        sb = ttk.Scrollbar(area, orient="vertical", command=self.row_canvas.yview)
        self.row_canvas.configure(yscrollcommand=sb.set)
        self.rows_frame = ttk.Frame(self.row_canvas)
        self.canvas_window = self.row_canvas.create_window(
            (0, 0), window=self.rows_frame, anchor="nw")
        self.row_canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.rows_frame.bind(
            "<Configure>", lambda e: self.row_canvas.configure(scrollregion=self.row_canvas.bbox("all")))
        self.row_canvas.bind(
            "<Configure>", lambda e: self.row_canvas.itemconfigure(self.canvas_window, width=e.width))

        buttons = ttk.Frame(self)
        buttons.pack(fill="x", padx=12, pady=(4, 10))
        self.add_btn = self._tip(ttk.Button(buttons, text="Add row",
                                            command=self.add_row),
                                 "Add another paragraph row")
        self.add_btn.pack(side="left")
        self._tip(ttk.Button(buttons, text="Apply", command=self.insert),
                  "Apply this edit or these insertions; save from the main window"
                  ).pack(side="left", padx=8)
        self._tip(ttk.Button(buttons, text="Cancel", command=self.destroy),
                  "Close without applying").pack(side="left")

    def _apply_mode(self):
        editing = self.mode_var.get() == "edit"
        self.add_btn.configure(state="disabled" if editing else "normal")
        if editing:
            for row in self.row_frames[1:]:
                row[0].destroy()
            self.row_frames = self.row_frames[:1]
            if not self.row_frames:
                return
            row0 = self.row_frames[0]
            _, text, style, numbering, level = row0[:5]
            start_widget = row0[5] if len(row0) > 5 else None
            text.delete(0, "end")
            text.insert(0, self.info.get("text", ""))
            current_style = self.info.get("style") or "Normal"
            if current_style not in self.styles:
                current_style = "Normal"
            style.set(current_style)
            if self.info.get("num_id") and self.info["num_id"] != "0":
                numbering.set(FORMAT_TO_LABEL.get(self.info.get("format"), "Keep existing"))
            else:
                numbering.set("None")
            level.set(str(int(self.info.get("level", 0)) + 1))
            if start_widget:
                start_widget.set(str(self.info.get("start", 1)))
        elif self.row_frames:
            self.row_frames[0][3].set("A) B) C)")

    def add_row(self, values=None):
        values = values or {}
        f = ttk.Frame(self.rows_frame)
        f.pack(fill="x", pady=2)
        text = ttk.Entry(f, width=36)
        text.insert(0, values.get("text", ""))
        text.pack(side="left", padx=4)
        style = self._tip(ttk.Combobox(f, values=self.styles, width=14,
                                       state="readonly"),
                          "Paragraph style: Normal or a heading style from the document")
        style.set(values.get("style", "Normal"))
        style.pack(side="left", padx=4)
        numbering = self._tip(
            ttk.Combobox(f, values=[label for label, _ in NUMBERING_LABELS],
                         width=16, state="readonly"),
            "Numbering format: None, Keep existing, Continue previous, or a list style")
        numbering.set(values.get("numbering", "None"))
        numbering.pack(side="left", padx=4)
        level = self._tip(ttk.Spinbox(f, from_=1, to=4, width=4),
                          "List level 1–4")
        level.set(values.get("level", "1"))
        level.pack(side="left", padx=4)
        ttk.Label(f, text="Start").pack(side="left", padx=(4, 0))
        start = self._tip(ttk.Spinbox(f, from_=1, to=999, width=4),
                          "Start number for a new list (default 1)")
        start.set(str(values.get("start", 1)))
        start.pack(side="left", padx=2)
        ttk.Button(f, text="×", width=3, command=lambda: self.remove_row(f)).pack(side="left")
        self.row_frames.append((f, text, style, numbering, level, start))

    def remove_row(self, frame):
        for i, row in enumerate(self.row_frames):
            if row[0] is frame:
                frame.destroy()
                self.row_frames.pop(i)
                return

    def _font_size(self, style):
        """Return (font, half-point size) suitable for this row's style."""
        body_font = self.font_var.get().strip() or default_font()
        body_size = int(self.size_var.get()) * 2
        heading = bool(style and style.startswith("Heading"))
        if heading and self.use_style_var.get():
            font, size = self.style_info.get(style, (None, None))
            return (font or self.heading_font_var.get().strip() or body_font,
                    size or (int(self.heading_size_var.get() or self.size_var.get()) * 2))
        if heading:
            return (self.heading_font_var.get().strip() or body_font,
                    int(self.heading_size_var.get() or self.size_var.get()) * 2)
        return body_font, body_size

    def _gather(self):
        blocks = []
        for row in self.row_frames:
            _, text, style, numbering, level = row[:5]
            start_widget = row[5] if len(row) > 5 else None
            value = text.get().strip()
            if not value:
                continue
            style_id = None if style.get() == "Normal" else style.get()
            font, size = self._font_size(style_id)
            try:
                start = int(start_widget.get()) if start_widget else 1
            except Exception:
                start = 1
            blocks.append({
                "text": value,
                "style": style_id,
                "numbering": NUMBERING_MAP.get(numbering.get()),
                "level": int(level.get()) - 1,
                "font": font,
                "size": size,
                "start": max(1, start),
            })
        return blocks

    def insert(self):
        """Apply the chosen edit or insertions."""
        blocks = self._gather()
        if not blocks:
            messagebox.showwarning("Structured text", "Add at least one non-empty row.")
            return
        editing = self.mode_var.get() == "edit"
        try:
            color = self.color_var.get().strip().lstrip("#") or None
            if color and len(color) != 6:
                raise ValueError("Color must be a 6-digit hex value")
            target = self.parent_app._output_target() or self.doc
            self.parent_app._record_history(
                target, "edit paragraph" if editing else "insert structured text")
            if editing:
                block = blocks[0]
                text_to_apply = (None if block["text"] == self.info.get("text")
                                 else block["text"])
                _, backup_path = engine.edit_paragraph(
                    self.parent_app._current_document_path(), self.insert_at, text=text_to_apply,
                    style=block["style"], numbering=block["numbering"],
                    level=block["level"], font=block["font"], size=block["size"],
                    bold=self.bold_var.get(), color=color,
                    out=self.parent_app._output_target(),
                    backup=self.parent_app.backup_var.get())
                count = None
                summary = "Edited paragraph #%d" % self.insert_at
            else:
                count, backup_path = engine.insert_structured(
                    self.parent_app._current_document_path(), self.insert_at, blocks,
                    out=self.parent_app._output_target(),
                    backup=self.parent_app.backup_var.get(),
                    font=self.font_var.get().strip() or default_font(),
                    size=int(self.size_var.get()) * 2,
                    bold_headings=self.bold_var.get(), color=color,
                    position=self.parent_app.place_var.get())
                summary = "Inserted %d structured paragraph(s)" % count
        except Exception as exc:
            messagebox.showerror("Structured text", str(exc))
            return

        self.parent_app.last_output = self.parent_app._output_target() or self.doc
        self.destroy()
        self.parent_app.status.set(summary)
        self.parent_app.refresh()
        if editing:
            self.parent_app.select_row(self.insert_at)
        else:
            self.parent_app.select_row(min(self.insert_at + count,
                                           len(self.parent_app.rows) - 1))


class PdfBlockDialog(tk.Toplevel):
    """Pick one of the code blocks found in a PDF."""

    def __init__(self, parent, blocks, filename):
        super().__init__(parent)
        self.blocks = blocks
        self.choice = None
        self.title("Code in " + filename)
        self.geometry("720x380")
        self.transient(parent)
        ttk.Label(self, text="%d code blocks found. Double-click or press Load to use one." % len(blocks),
                  padding=(12, 10, 12, 4)).pack(anchor="w")
        frame = ttk.Frame(self, padding=(12, 0))
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=("pages", "language", "lines", "first"),
                                 show="headings", height=10)
        for col, text, width in (("pages", "Pages", 70), ("language", "Language", 90),
                                 ("lines", "Lines", 60), ("first", "First line", 440)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w")
        self.tree.pack(side="left", fill="both", expand=True)
        for i, b in enumerate(blocks):
            pages = str(b["page_start"] + 1) if b["page_start"] == b["page_end"] else \
                "%d-%d" % (b["page_start"] + 1, b["page_end"] + 1)
            self.tree.insert("", "end", iid=str(i), values=(
                pages, b["language"], len(b["text"].splitlines()), b["first_line"][:70]))
        # the longest block is usually the one wanted
        best = max(range(len(blocks)), key=lambda i: len(blocks[i]["text"]))
        self.tree.selection_set(str(best))
        self.tree.focus(str(best))
        self.tree.bind("<Double-1>", lambda _e: self.accept())
        self.bind("<Return>", lambda _e: self.accept())
        self.bind("<Escape>", lambda _e: self.destroy())
        bar = ttk.Frame(self, padding=12)
        bar.pack(fill="x")
        ttk.Button(bar, text="Load", command=self.accept).pack(side="left")
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="left", padx=8)
        self.grab_set()

    def accept(self):
        sel = self.tree.selection()
        if sel:
            self.choice = int(sel[0])
            self.destroy()


class BackupDialog(tk.Toplevel):
    """List retained backups and restore a chosen one."""

    def __init__(self, parent, target, backups):
        super().__init__(parent)
        self.parent_app = parent
        self.target = target
        self.backups = backups
        self.title("Backups — " + os.path.basename(target))
        self.geometry("660x360")
        self.transient(parent)

        ttk.Label(self, text="Newest first. Restoring keeps a snapshot of the current file.",
                  padding=(12, 10, 12, 4)).pack(anchor="w")
        frame = ttk.Frame(self, padding=(12, 0))
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=("name", "when", "label"),
                                 show="headings", height=10)
        for col, text, width in (("name", "Backup file", 300),
                                 ("when", "Saved", 160), ("label", "Label", 130)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        import datetime
        for i, item in enumerate(backups):
            when = datetime.datetime.fromtimestamp(item["time"]).strftime("%Y-%m-%d %H:%M:%S")
            self.tree.insert("", "end", iid=str(i),
                             values=(item["name"], when, item["label"]))

        bar = ttk.Frame(self, padding=12)
        bar.pack(fill="x")
        ttk.Button(bar, text="Restore selected", command=self.restore).pack(side="left")
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="left", padx=8)

    def restore(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Backups", "Choose a backup first.")
            return
        item = self.backups[int(sel[0])]
        if not messagebox.askyesno(
                "Restore", "Replace the current document with\n" + item["name"] + "?"):
            return
        self.parent_app._record_history(self.target, "restore backup")
        try:
            engine.copy_document(item["path"], self.target)
        except Exception as exc:
            messagebox.showerror("Restore", str(exc))
            return
        self.parent_app.last_output = self.target
        self.parent_app.refresh()
        self.parent_app.status.set("Restored " + item["name"])
        self.destroy()


class ReplaceDialog(tk.Toplevel):
    """Find/replace across the document text."""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent_app = parent
        self.title("Replace text")
        self.geometry("420x190")
        self.transient(parent)
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Find:").grid(row=0, column=0, sticky="w")
        self.find_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.find_var, width=36).grid(row=0, column=1, pady=3)
        ttk.Label(f, text="Replace with:").grid(row=1, column=0, sticky="w")
        self.replace_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.replace_var, width=36).grid(row=1, column=1, pady=3)
        self.case_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Match case", variable=self.case_var
                        ).grid(row=2, column=1, sticky="w", pady=4)
        bar = ttk.Frame(f)
        bar.grid(row=3, column=0, columnspan=2, pady=(10, 0))
        ttk.Button(bar, text="Replace all", command=self.apply).pack(side="left")
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="left", padx=8)

    def apply(self):
        old = self.find_var.get()
        if not old:
            messagebox.showwarning("Replace", "Enter text to find.")
            return
        parent = self.parent_app
        source = parent.last_output or parent.doc_var.get().strip()
        parent._record_history(source, "replace text")
        try:
            changed, backup_path = engine.replace_text(
                source, old, self.replace_var.get(),
                out=parent._output_target(), backup=parent.backup_var.get(),
                match_case=self.case_var.get())
        except Exception as exc:
            messagebox.showerror("Replace", str(exc))
            return
        parent.last_output = parent._output_target() or source
        parent.refresh()
        parent.status.set("Replaced %d text node(s)" % changed)
        self.destroy()


class TableCellDialog(tk.Toplevel):
    """Work with paragraphs inside document tables."""

    def __init__(self, parent, source, cells):
        super().__init__(parent)
        self.parent_app = parent
        self.source = source
        self.cells = cells
        self.title("Table cells — " + os.path.basename(source))
        self.geometry("620x420")
        self.transient(parent)
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(f, columns=("cell", "text"), show="headings", height=10)
        self.tree.heading("cell", text="Table / row / cell / para")
        self.tree.heading("text", text="Text")
        self.tree.column("cell", width=150, anchor="w")
        self.tree.column("text", anchor="w")
        sb = ttk.Scrollbar(f, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for i, cell in enumerate(cells):
            loc = cell["location"]
            self.tree.insert("", "end", iid=str(i),
                             values=("%d / %d / %d / %d" % loc, cell["text"][:80]))
        self.tree.selection_set("0")

        form = ttk.LabelFrame(self, text=" Replace selected cell paragraph ", padding=8)
        form.pack(fill="x", padx=12, pady=8)
        self.text_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.text_var, width=52).pack(side="left", padx=(0, 8))
        self.style_var = tk.StringVar(value="Normal")
        ttk.Combobox(form, textvariable=self.style_var, values=["Normal", "Heading4"],
                     width=12, state="readonly").pack(side="left")

        bar = ttk.Frame(self, padding=12)
        bar.pack(fill="x")
        ttk.Button(bar, text="Insert code here", command=self.insert_code).pack(side="left")
        ttk.Button(bar, text="Replace text", command=self.replace_text).pack(side="left", padx=8)
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="left")

    def selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Table cell", "Select a cell paragraph first.")
            return None
        return self.cells[int(sel[0])]["location"]

    def insert_code(self):
        location = self.selected()
        if location is None:
            return
        parent = self.parent_app
        try:
            code = parent._code()
            theme, font, size, fill = parent._style()
            parent._record_history(self.source, "insert code in table cell")
            count, _ = engine.table_insert_code(
                parent._current_document_path(), location, code, out=parent._output_target(),
                theme=theme, font=font, size=size, fill=fill,
                backup=parent.backup_var.get(), language=parent.lang_var.get())
        except Exception as exc:
            messagebox.showerror("Table cell", str(exc))
            return
        parent.last_output = parent._output_target() or self.source
        parent.refresh()
        parent.status.set("Inserted %d line(s) in table cell" % count)
        self.destroy()

    def replace_text(self):
        location = self.selected()
        if location is None:
            return
        parent = self.parent_app
        style = None if self.style_var.get() == "Normal" else self.style_var.get()
        try:
            parent._record_history(self.source, "replace table cell text")
            out = parent._output_target()
            engine.table_edit_paragraph(
                parent._current_document_path(), location, text=self.text_var.get(), style=style,
                numbering=None, font=parent.font_var.get(),
                size=int(parent.size_var.get()) * 2, backup=parent.backup_var.get(),
                out=out)
        except Exception as exc:
            messagebox.showerror("Table cell", str(exc))
            return
        parent.last_output = out or self.source
        if out:
            parent._activate_document(out, keep_history=True)
        parent.refresh()
        parent.status.set("Replaced table cell paragraph")
        self.destroy()


class PagePreviewWindow(tk.Toplevel):
    """Show PDF-rendered pages of the document (opt-in)."""

    def __init__(self, parent, images):
        super().__init__(parent)
        self.title("Page preview — %d page(s)" % len(images))
        self.geometry("900x700")
        self.transient(parent)
        self.photos = []
        canvas = tk.Canvas(self, background="#555555", highlightthickness=0)
        bar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        y = 12
        widest = 0
        for path in images:
            image = Image.open(path)
            photo = ImageTk.PhotoImage(image)
            self.photos.append(photo)
            canvas.create_image(12, y, anchor="nw", image=photo)
            widest = max(widest, image.width)
            y += image.height + 24
        canvas.configure(scrollregion=(0, 0, widest + 24, y))


def main():
    try:
        App().mainloop()
    except tk.TclError as exc:
        print("Cannot start the GUI (no display available?):", exc)
        print("Use the command-line tool instead:")
        print("  python3 insert_highlighted_code.py --list report.docx")


if __name__ == "__main__":
    main()
