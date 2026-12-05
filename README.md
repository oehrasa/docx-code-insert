[![Tests](https://github.com/oehrasa/docx-code-insert/actions/workflows/tests.yml/badge.svg)](https://github.com/oehrasa/docx-code-insert/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-blue)](README.md)
[![Python](https://img.shields.io/badge/Python-3.8%2B-blue)](requirements.txt)

# Insert Highlighted Code into DOCX

A small cross-platform GUI and CLI that edits **existing** `.docx` files in place.
Paste syntax-highlighted Python (or other languages), fix A/B/C heading lists,
detect code already in a document, import code from a PDF,
and keep every change recoverable. Built for lab reports edited in LibreOffice.

```
    ┌──────────────┐                              ┌──────────────┐
    │  report.docx ├────── insert / edit ───────► │  report.docx │
    └──────┬───────┘                              └──────┬───────┘
           │                                             │
           │                                             │
           └────────────► backups/ + undo snapshots ◄────┘
```

<img width="750" src="docs/main-preview.png" alt="Main window with heading badges" align="center">

*Main window.*

## Contents

- [Install and run](#install-and-run)
- [Features](#features)
- [Typical lab-report workflow](#typical-lab-report-workflow)
- [Usage notes](#usage-notes)
- [Headings and lists](#headings-and-lists)
- [Command line](#command-line)
- [Safety and settings](#safety-and-settings)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
  - [Windows manual checklist](#windows-manual-checklist)
  - [Manual Word check](#manual-word-check)
- [License](#license)

## Install and run

### Linux / macOS

```bash
# Debian / Ubuntu: sudo apt install python3-tk
# Fedora:          sudo dnf install python3-tkinter
cd /path/to/insert-code
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip certifi
pip install -r requirements.txt
./run_gui.sh
```

### Windows

1. Install Python 3.8+ from [python.org](https://www.python.org/downloads/)
   and tick **"Add Python to PATH"** (the installer includes Tkinter).
   Make sure no other Python virtual environment is active first.
2. Open Command Prompt in the cloned folder and install dependencies in a
   project virtual environment:

   ```bat
   python -m venv .venv
   .venv\Scripts\activate.bat
   python -m pip install --upgrade pip certifi
   python -m pip install -r requirements.txt
   ```

   If `python` is not recognised, use `py -3` instead of `python` above.
   In PowerShell, run `.venv\Scripts\Activate.ps1` instead of `activate.bat`.
3. Start the GUI by double-clicking `run_gui.bat`, or run:

   ```bat
   python insert_code_gui.py
   ```

You never need to type the venv's folder yourself: `Scripts\` (Windows) /
`bin\` (Linux/macOS) is simply where `python -m venv` puts the venv's
executables, and activating the venv makes plain `python`/`pip` point at them.
Only if activation fails should you call them by full path, e.g.
`.venv\Scripts\python …` (Windows) or `.venv/bin/python …` (Linux/macOS).

The GUI opens empty. Pick a `.docx`, click the paragraph before your insertion
point, paste or load code, then click **Insert code**. Use **Structured text…**
for headings and lists, **Save** / **Save As…** to write the result.

## Features

- Paste code into an editor with line numbers, live syntax colours and optional inline ghost suggestions
- 16 programming languages; IDLE-like colours for Python
- Auto-indent and bracket/quote pairing, all toggleable in **Editor settings…**
- Syntax-highlighted, editable code blocks; click a block in the preview to edit it
- Code blocks in the document preview are highlighted too; folding keeps your scroll position
- Insert before or after the clicked paragraph
- Fold code blocks in the preview; click a folded block to expand
- Plain-text document preview with search, paragraph numbers and click-to-select
- Headings shown with their numbering ID and colour: same colour = same list
- Fix headings, match previous heading, or copy one paragraph's style to many
- Structured-text dialog: mix headings, A/B/C lists and bullets in one insertion
- Find/replace text across the document, including phrases split across coloured runs
- Table-cell paragraphs can be edited or receive code via **Table cell…**
- Ctrl+S save, Ctrl+Shift+S save as, Ctrl+R refresh, Ctrl+F find
- Undo/Redo, Open result, Help/About and tooltips across the main and dialog controls
- Session log with Clear/Copy, plus preview font zoom
- Opt-in page preview rendered through headless LibreOffice
- Timestamped backups are kept; Undo, Redo and Restore are always available
- Style presets can be exported/imported as JSON
- CLI shares the same engine, including safe writes and backups
- Detects code blocks written by someone else in the preview (document-relative scoring,
  certain vs likely; **Mark selection as code** / **Not code** override for this session),
  with pasted running headers and page furniture filtered out as noise
- **Normalize this block…** repairs lost indentation in a detected Python block
  (other languages are never re-indented) and asks before removing noise paragraphs
- Import code from a PDF via **From PDF…** (read-only; PDFs are never written)

<img width="600" src="docs/structured-dialog.png" alt="Structured text dialog" align="center">

*Structured text dialog.*

<img width="750" src="docs/folded-code.png" alt="Folded code block" align="center">

*Folded code blocks preview.*

## Typical lab-report workflow

1. Load the report with **Browse…** or drag the `.docx` onto the window. The
   preview lists every paragraph with an index.
2. Click the paragraph next to the new content and choose `after` or `before`
   in the **Insert** dropdown.
3. Paste your code, or load a file, pick the language, then click **Insert code**.
   The new block is highlighted and folded if **Fold code blocks** is enabled.
4. To change it later, click a line inside the block → **Edit block** → edit
   the text → **Insert code**. That replaces the block instead of adding another.
5. For a heading followed by a numbered list, open **Structured text…**. Each row
   is one paragraph. For example: a `Heading4` row with `None`, then a `Normal`
   row with `A) B) C)`, then another with `Continue previous`. A/B/C is only an
   example — decimal, lower-letter, Roman and bullet formats are also available.
   Click **Apply**, then save from the main window.
6. If a heading sequence looks wrong, see **Headings and lists** below. Use
   **More… → Refresh** after editing the file in LibreOffice, and **Undo** / **Redo**
   / **Restore .bak** if a change goes wrong. **Open result** launches the file.

## Usage notes

- **Drag & drop:** drop a `.docx` anywhere on the window, or a code file into the
  code box. Language is detected from the file extension.
- **Live syntax check:** the code box shows `Syntax: OK` or an error line;
  invalid Python asks for confirmation before inserting.
- **Insert before/after:** choose `after` or `before` in the **Insert** dropdown
  next to the preview; it applies to code and structured text.
- **Edit a code block:** click a line inside it → **Edit block** → edit the
  text → **Insert code** replaces that block instead of inserting a new one.
- **Structured text:** each row is one paragraph. Set Text, Style, Numbering and
  Level, then **Apply**. Save from the main window, not the dialog.
- **More… menu:** Editor settings, Preview colors, Refresh, Undo/Redo, Restore,
  Replace, Open result and Help. The bottom bar keeps only primary actions.
- **Editor settings:** toggles for live highlighting, line numbers, pairing,
  preview highlighting and inline ghost suggestions, plus `Context lines`.
  All are on by default **except ghost suggestions (off)**. While enabled, type a
  keyword prefix, press **Tab** to accept the grey inline completion or **Esc**
  to dismiss it; the suggestion is never written into the document unless accepted.
- **Tooltips / Help:** hover a control for a short explanation, or open
  **More… → Help / shortcuts** / **About…** for the full list and version.
- **Log:** the latest message appears in **Output**; **Log…** opens the full
  session history with **Clear** and **Copy**.
- **Preview zoom:** use the `−` / `+` buttons next to Find; the size is remembered.
- **Presets:** **Export preset** / **Import preset** save and load theme, font,
  language, size, background and backup mode as JSON.
- **Table cells:** **Table cell** lists every paragraph inside tables; insert
  code after it or replace its text.
- **Foreign code:** right-click a paragraph in the preview to **Mark selection as code**
  or **Not code**, or **Normalize this block…** to repair its indentation. **From PDF…**
  (in the code-box menu) imports a code block from a PDF into the code box.
- **Page preview:** needs LibreOffice installed. The button renders the current
  document to PDF with a private profile and shows the pages; nothing is rendered
  until you click it.
- **Remembered view:** the fold/hide-blank checkboxes, window size and pane split
  are restored on the next launch. **Reset settings** clears them all.
- **Undo after restart:** the Undo list is rebuilt from `backups/` on launch.

## Headings and lists

Each heading in the preview shows `[H4 · N7]`: `H4` is the style level, `N7` is
the numbering instance. Headings with the same N and colour share a list;
different N values mean they look alike but are not connected.

- **Match head** connects the selected heading to the previous one.
- **Fix heads** unifies every heading style onto one list.
- **Copy style** copies the active paragraph's style to Ctrl+click selections.

Heading font and size come from the document's Heading style by default;
uncheck **Match heading style** to set them manually.

## Command line

Activate `.venv` first (`.venv/bin/activate` on Linux/macOS, `.venv\Scripts\activate`
on Windows); otherwise call `.venv/bin/python` (`.venv\Scripts\python`) instead of
`python3`/`python` below. On Windows use `python` or `py -3` instead of `python3`
once activated. Structured-text editing, heading repair and page preview are GUI-only.

```bash
python3 insert_highlighted_code.py --list report.docx
python3 insert_highlighted_code.py report.docx snippet.py --after-index 12
python3 insert_highlighted_code.py report.docx snippet.py --after-index 12 --no-backup
python3 insert_highlighted_code.py report.docx snippet.py --after-index 12 \
  --theme Dark --font "Courier New" --size 12 --background ABCDEF --language python
```

## Safety and settings

Every write is atomic: the document is validated first, written to a temp file,
then moved into place. Overwriting also keeps `<file>.bak` plus a timestamped
copy in `backups/`; nothing is deleted. **Undo** restores the last session
snapshot and **Backups…** restores any saved snapshot.

Preferences live in a per-user JSON file (`~/.config/insert-code/settings.json`
on Linux, `%APPDATA%\insert-code\settings.json` on Windows). Document paths and
save paths are never stored.

## Troubleshooting

- A list shows `B, B, C` → headings use different numbering IDs → **Fix heads**.
- A code block cannot be edited → click a line inside it before **Edit block**.
- Page preview fails → LibreOffice is not installed or not detected.
- Inserted text is not highlighted → check the **Language** dropdown.
- `ModuleNotFoundError: No module named 'PIL' / 'pygments' / 'lxml' /
  'tkinterdnd2'` → you're running system Python, not the project `.venv`.
  Check `which python3`, run `deactivate`, then `./run_gui.sh` (or
  `.venv/bin/python …`); re-run `.venv/bin/pip install -r requirements.txt`.
  Don't nest one virtual environment inside another.
- `SSL: CERTIFICATE_VERIFY_FAILED … EE certificate key too weak` during
  `pip install` → `.venv/bin/pip install --upgrade pip certifi`, or repair your
  trust store / use an approved CA bundle with `--cert`.
- **From PDF…** is disabled / finds nothing → PyMuPDF is not installed
  (`pip install PyMuPDF`), or the PDF is scanned (no extractable text).
- `_tkinter.TclError` / Tk missing → install Tk separately (`sudo apt install
  python3-tk` on Debian/Ubuntu; `python3-tkinter` on Fedora; the Python
  installer on Windows).

## Development

Self-contained tests live in `tests/` and generate their own DOCX fixtures:

```bash
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt   # pytest, python-docx (test-only)
python -m pytest tests -q
```

GitHub Actions runs the same suite on Windows and Linux.

`scripts/validate_docx.py` checks a generated `.docx` for OOXML structure
problems (element order, numbering references, `w:sectPr` placement,
control characters in `w:t`): `python scripts/validate_docx.py output.docx`
— prints nothing and exits 0 when clean.

### Windows manual checklist

CI covers the engine on Windows, but verify these interactively there:

- drag a `.docx` onto the window and a `.py` into the code box
- **Page preview** with LibreOffice installed (`soffice.exe` detection)
- Consolas font rendering
- **Save** while the document is open in Word (atomic replace)

### Manual Word check

- open the output in Word
- confirm numbered lists restart for each new list
- confirm legal numbering shows 1 / 1.1 / 1.1.1
- confirm line breaks and tabs look right in text and in code
- confirm there is no "unreadable content" prompt
- run `python scripts/validate_docx.py output.docx` and expect no output and exit code 0
- if Word complains, note which part (numbering, styles, a table, media)

## License

[MIT](LICENSE) — free to use, modify and distribute, with attribution.
