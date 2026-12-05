# Changelog

## 1.14.0

- Review fixes: legal-numbering recognition follows OOXML booleans (bare `<w:isLgl/>`, levels 1-8); footnote marks, superscripts and PAGE/NUMPAGES fields no longer leak into detected text; `normalize_block(apply_noise_removal=True)` really removes the confirmed lines; a font *name* alone no longer makes PDF text fixed-pitch; `clear_manual_marks()` ends element-based marks when the document changes.

- **PDF source view**: "PDF source…" (or drop a PDF) shows the whole PDF in the preview, prose and headings as paragraphs and every code block clickable; double-click or right-click loads a block into the code box, "Save all PDF blocks as files…" exports them, "Back to document" returns. The PDF is never changed and Insert/Replace are blocked while it is shown.
- PDF extraction now also finds code set in a **proportional font** (Google Docs exports): content shape, indentation spaces, font family/size against the body text; fixed-pitch detection no longer fires on short words in tables.
- `numPr` is now inserted in schema order inside `w:pPr` (it was appended last, which Word may reject).

- Import code from PDF (button, drop, right-click): whole blocks across page breaks, running headers and footnotes dropped, two-column pages, line-number gutters removed, language guessed. PDFs are only read.
- The preview now uses the document-relative code detector, so listings written by other tools show as code; SQL, HTML, shell prompts/commands and YAML-style lines are recognised, not only Python/C-like code.
- Mark as code / Not code now survive a refresh; Normalize and Replace work on any detected block, asking before removing pasted page-header noise.
- Code typed into one paragraph with Shift+Enter keeps its lines when loaded for editing.
- New: "Load table text into code box" for listings kept in a one-cell Word table (read-only).

## 1.13.0

- Moved Insert placement, Fold code and Hide into the Find row, giving the preview more height.
- Made the selected-paragraph context a fixed-height, pixel-truncated three-line label.
- Replaced the autocomplete popup with optional inline ghost suggestions (default off; Tab accepts, Esc dismisses).
- Fixed ghost text so typing, Backspace and punctuation no longer combine with or block it.
- Preserved the preview scroll position when clicking a folded block or toggling Fold code.

## 1.12.6

- GUI tests now skip cleanly when tkinterdnd2 cannot load on Windows CI.

## 1.12.5

- Added an IDLE-like live syntax-highlighted editor with line numbers and current-line highlight.
- Added auto-indent, bracket/quote pairing and Ctrl+Space keyword autocomplete.
- Added Editor settings in More… with all features default-on and persisted.
- Applied syntax highlighting to detected code blocks in the document preview.
- Rewrote paragraph context with explicit labels and width-aware trimming.
- Preserved the preview scroll position when folding or expanding code blocks.

## 1.12.4 (unreleased)

- Compacted Code style into one row with tooltips replacing the inline hint.
- Widened the document preview pane and increased its text area.
- Grouped Save As Browse with Log and Page preview in Output.
- Put all five preview tools on one row with shorter labels and full tooltips.
- Set a fixed 35/65 left/right column ratio and aligned the log box with the preview scrollbar.

## 1.12.3

- Realigned Output into a controls group and a status/log/Page preview group.
- Replaced the cramped status label with a two-line read-only status textbox.
- Evenly distributed bottom-bar buttons and grouped preview actions into two rows.
- Promoted Page preview to Output and added Ctrl+Z / Ctrl+Y shortcuts.

## 1.12.2

- Fixed the tooltip corner flash by creating the tooltip window hidden and only
  showing it after its position has been clamped to the screen.

## 1.12.1

- Reverted: delayed tooltip positioning did not fix the corner flash.

## 1.12.0

- Moved the status/log control into **Output**, beside **Create .bak backup**, with a full session log dialog (Clear / Copy).
- Added action-state awareness: Insert, Save, Save As and More… entries disable when unavailable.
- Added preview font zoom (`−` / `+`) and persisted it in settings.
- Added tooltips to the structured-text dialog and wrapped tooltips to the screen.
- Added **About…** with the application version.
- Refreshed README screenshots and added captions describing each image.

## 1.11.1

- Corrected the README tooltip wording and made GUI tests skip cleanly when Tk cannot start.

## 1.11.0

- Reduced bottom-bar clutter with a **More…** menu.
- Added before/after insertion, Open result, Redo, Help popup and main-control tooltips.

## 1.10.0

- Added CLI style options, undo history rebuilt from backups and Reset settings.

## 1.9.0

- Added in-repo pytest suite, Windows/Linux CI, table-cell support and split-run find/replace.

## 1.8.0

- Added window-view persistence, language selector, style presets and opt-in page preview.

## 1.7.0

- Added backup browser, Ctrl+click multi-select styling and find/replace.

## 1.6.0 and earlier

- Code insertion/editing, structured text dialog, heading numbering repair,
  atomic writes, timestamped backups and the original GUI/CLI.

