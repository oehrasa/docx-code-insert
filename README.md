# Insert Highlighted Code into DOCX

A small cross-platform tool that inserts a Python file or code blocks into a `.docx` document as
**editable, syntax-highlighted text** (colored keywords, strings, comments, etc.),
with a monospace font and a light code-block background.
I made this out of frustation with libre

## Screenshots

**Main window — heading badges and the document preview:**

![Main window with heading badges](docs/main-preview.png)

**Structured text dialog — edit a heading or insert list items:**

![Structured text dialog](docs/structured-dialog.png)

**Folded code block in the preview:**

![Folded code block](docs/folded-code.png)

## Features

- Graphical interface built with **Tkinter** (included with Python)
- Paste Python code directly into a text box, or load a `.py` file and edit it
- **Edit code block** loads an existing highlighted block back into the editor so
  you can change and replace it
- Drag a `.docx` or `.py` file onto the window to load it instantly
- Live syntax check with a warning before inserting invalid code
- Click any line in a plain-text document preview to choose the insertion point
- Find paragraph text (or a paragraph number) with ◀ / ▶ navigation
- Live **Preview colors** before writing anything
- **Backups…** dialog lists every retained backup and restores any one of them
- Ctrl+click multiple paragraphs, then **Copy style** applies one paragraph's
  style/numbering/font to all of them
- **Replace…** finds and replaces text across the document
- **Fix headings** detects heading styles using several numbering lists and unifies
  them in one click
- **Undo** and **Restore .bak** buttons for recovering from a bad change
- Keyboard shortcuts: Ctrl+S, Ctrl+Shift+S, Ctrl+R, Ctrl+F
- **Refresh** button reloads the document from disk to pick up external edits
- Headings are colour-coded in the preview with their numbering ID, plus
  **Match prev heading** to connect broken A/B/C sequences
- **Fold code blocks** in the document preview; click a folded block to expand it
- **Save As…** button writes a copy of the current document to a new file
- Remembers your theme, font, size, background, and output choice between runs
- **Structured text** dialog for inserting headings and numbered lists (including
  mixed A/B/C lists and headings in one insertion)
- Three themes: `Editor (Geany-like)`, `Dark`, and `Plain black`
- Adjustable font, font size, and background color
- Overwrite the document (optional `.bak` backup) or save to a new file
- Atomic writes: a failure never leaves a half-written document
- Also has a command-line interface for scripting

## Requirements

- Python 3.8 or newer
- `lxml`, `Pygments`, and `tkinterdnd2` (see `requirements.txt`)

`tkinterdnd2` provides file drag & drop. If it isn't installed, the GUI still works
normally — only drag & drop is disabled.

## Setup and launch for Linux

Tkinter is sometimes packaged separately:

```bash
# Debian / Ubuntu
sudo apt install python3-tk
# Fedora
sudo dnf install python3-tkinter
```

Then, from this folder:

```bash
cd /home/oehrasa/insert-code
python3 -m pip install -r requirements.txt
chmod +x run_gui.sh
./run_gui.sh
```

Or simply:

```bash
python3 insert_code_gui.py
```

`run_gui.sh` changes to the script's own directory first, so it also works when
launched from another location via a full path or a desktop shortcut.

## Setup and launch for Windows

1. Install Python from [python.org](https://www.python.org/downloads/) and tick
   **"Add Python to PATH"** during setup. The standard installer includes Tkinter.
2. Open Command Prompt in the copied folder and run:

   ```bat
   python -m pip install -r requirements.txt
   ```

3. Start the GUI by double-clicking `run_gui.bat`, or:

   ```bat
   python insert_code_gui.py
   ```

   If `python` is not recognized, use `py -3` instead. The `run_gui.bat` launcher
   handles both cases and keeps the window open if something goes wrong.

## GUI usage

1. **Word document** — click **Browse…** and pick the `.docx` file, or drag it onto
   the window. Its paragraphs appear immediately in the preview pane on the right.
2. **Python code** — paste your code straight into the large box, click
   **Load .py file…**, or drag a `.py` file onto the window. **Clear** empties the
   box. A live **Syntax: OK / error** indicator appears above the box; inserting
   invalid code asks for confirmation.
3. **Insertion point** — click any line in the document preview. The code is
   inserted **after** the selected paragraph; the selected line is highlighted and
   its before/after context appears underneath. `[IMAGE]` marks a picture, and
   blank paragraphs are dimmed (tick **Hide blank** to skip them). Ctrl+click to
   select several paragraphs (green highlight); **Copy style** applies the active
   paragraph's formatting to them. **Fold code** collapses inserted code into one
   line; click to expand it.
   **Edit code block** loads a block you clicked into the code box; edit it and
   click **Insert code** to replace the block (clicking another, non-code line
   cancels block editing). Use the **Find** box plus ◀ / ▶ to jump to matching
   paragraphs — you can search by text or by paragraph number.
4. **Code style** — choose the theme, font, size, and background. On Windows the
   default font is Consolas; on Linux it is DejaVu Sans Mono; on macOS it is Menlo.
5. **Output** — overwrite the original or tick **Save as** and choose a new file.
   **Create .bak backup** is checked by default; untick it to overwrite without a
   backup (no backup is ever made when saving to a different file).
6. Click **Preview colors** to check the result, then **Insert code**.
7. **Save** atomically rewrites the current result to its path; **Save As…**
   writes a copy to a new file. Insert and edit actions commit immediately to the
   output target chosen in section 5, so Save is mainly for explicitly committing
   the current state. The structured-text dialog has only **Apply** — saving is
   done from the main window. **Backups…** restores any retained snapshot, and
   **Replace…** changes text throughout the document.

## Headings and lists

Click **Structured text…** in the button bar to open a small dialog. It has two
modes:

- **Edit selected paragraph** (default) — restyle or rewrite the paragraph you
  clicked in the preview. The row is prefilled with its current text and formatting.
  Change the text, Style, Numbering, or font settings and click **Insert** to apply.
  Paragraphs containing images, links, or fields are refused to avoid data loss.
- **Insert new paragraphs** — each row becomes a new paragraph after the selected
  one, so you can mix an `A., B., C.` list with a heading in a single operation.

| Field | Meaning |
| --- | --- |
| Text | The paragraph text |
| Style | `Normal` or a Heading style detected in your document |
| Numbering | `None`, `Keep existing`, `Continue previous`, `1. 2. 3.`, `a) b) c)`, `A) B) C)`, `i) ii) iii)`, bullet |
| Level | List level 1–4 |

The dialog has separate font/size controls for body text and headings. With
**Match heading style** checked (default), heading font and size come from the
document's own Heading style — for example Heading 4 here is 13 pt. Uncheck it to
use the Heading font/size fields instead. Optional text color and **Bold headings**
apply as well. Click **Apply** to commit; saving is done from the main window.

**Continue previous** reuses the numbering instance beside the insertion point (or
earlier in the same batch). If a format is not yet defined in the document, the
tool adds a minimal numbering definition to `numbering.xml`.

### Fixing heading numbering

Headings only continue A, B, C… when they share the same `numId`. In the preview,
each heading is highlighted and shows a badge like `[H4 · N17]`:

- `H4` is the Heading style level.
- `N17` is the numbering instance. Headings with the **same N** and the **same
  colour** belong to the same list; identical-looking headings with a different
  N are *not* connected.

To connect one, select it and click **Match prev heading** — it re-points the
selected heading at the previous heading's list. **Fix headings** scans the whole
document and unifies every heading style onto one list. **Undo** rolls back the
last change made in this session, and **Restore .bak** replaces the document with
its backup. Click **Refresh** to reload the document from disk after editing it
in LibreOffice or Word.

Keyboard shortcuts: **Ctrl+S** save, **Ctrl+Shift+S** save as, **Ctrl+R**
refresh, **Ctrl+F** focus the Find box. Font lists include Consolas, Courier New,
DejaVu Sans Mono, Liberation Mono, Menlo, **Times New Roman**, Calibri and Arial.

This feature is currently validated for **LibreOffice** rendering; Microsoft Word
may render list indentation slightly differently.

## Settings

Style preferences, the backup checkbox, **Fold code blocks**, **Hide blanks**, and
the last folder used for browsing are remembered in a JSON file:

- Windows: `%APPDATA%\insert-code\settings.json`
- Linux: `~/.config/insert-code/settings.json` (or `$XDG_CONFIG_HOME`)
- macOS: `~/Library/Application Support/insert-code/settings.json`

Delete that file to return to the defaults. Documents, code files, and save paths
are never stored there — the GUI starts empty and Save As opens in the current
document's folder on every launch.

## Command-line usage

Run these from `/home/oehrasa/insert-code` (Linux) or from the copied folder
(Windows):

```bash
# List document paragraphs with their indexes
python3 insert_highlighted_code.py --list report.docx

# Insert after paragraph index 12
python3 insert_highlighted_code.py report.docx snippet.py --after-index 12

# Insert after the last paragraph containing some text
python3 insert_highlighted_code.py report.docx snippet.py --after-text "Introduction"

# Write to a separate file (no backup made)
python3 insert_highlighted_code.py report.docx snippet.py --after-index 12 --out preview.docx

# Overwrite the original without creating a .bak
python3 insert_highlighted_code.py report.docx snippet.py --after-index 12 --no-backup
```

On Windows, replace `python3` with `python` or `py -3`. The CLI uses the same
engine as the GUI, including atomic writes and the retained backup folder.

## Repository layout

| File | Purpose |
| --- | --- |
| `insert_code_gui.py` | Graphical interface — main entry point |
| `insert_highlighted_code.py` | Shared engine (tokenizing, styling, DOCX editing) |
| `requirements.txt` | Python dependencies |
| `run_gui.bat` / `run_gui.sh` | Optional one-click launchers |
| `.gitignore` | Keeps generated documents and caches out of Git |

## How it works

A `.docx` file is a ZIP archive containing `word/document.xml`. The tool splits
the Python code into tokens with Pygments, converts each token into a Word run
with its own `<w:color>` and `<w:rFonts>`, groups the runs into one paragraph per
line, inserts those paragraphs at the chosen position, and repacks the ZIP.
All other parts of the document (images, styles, numbering) are copied through
unchanged.

## Safety

- The input is validated as a ZIP package containing `word/document.xml` with a
  `<w:body>` before any write happens.
- The result is written to a temporary file in the same folder and then moved into
  place atomically, so an interrupted run cannot corrupt the target document.
- Per-entry ZIP metadata (compression, timestamps) is preserved.
- Backups are kept, never removed: overwriting the original updates `<file>.bak`
  and also adds a timestamped copy in a `backups/` folder beside the document.
  Undo snapshots are kept in that same folder. Backups are made only when the
  backup option is enabled and the result goes back to the original path.

## Customizing colors

Edit the `THEMES` dictionary in `insert_highlighted_code.py`. Keys are Pygments
token types and values are six-digit hex colors without `#`.

```python
"My theme": {
    Token.Keyword: "0000CC",
    Token.Literal.String: "008000",
    Token.Comment: "808080",
},
```

Then add the theme name to the `values=` list of the theme combobox in
`insert_code_gui.py`.
