# Abiana Pro - Offline Desktop Edition (wxPython)

Native desktop port of the Abiana Pro PDF extractor. It runs completely
offline: no login, no Firebase, no internet connection.

Current version: **1.8.0**

## Features

- Select **multiple PDF files** at once (file picker).
- Every PDF file name is used as its **Mouza name** by default.
- The Mouza name can be edited **before extraction** (per file, with a
  dedicated field for the selected file and a "Apply to All" option) and
  **after extraction** directly in the bills table.
- Optional **Year** and **Crop Season** (Kharif / Rabi) are stored with every
  imported bill, so data is kept Mouza, year and season wise.
- Extracts PSID, Consumer Name, Father Name, Khata No, Within Due, After Due
  and Area from every page.
- Search, Mouza filter, minimum-amount filter, sortable columns and editable table cells.
- Live dashboard: total bills, duplicate PSIDs and total collection.
- **Urdu names on the dashboard**: the saved Urdu consumer/father names appear
  in the main bills table. A toggle button shows or hides them, and the choice
  is remembered between sessions.
- **Column visibility**: a `Hide/Show Columns...` button lets you hide any
  dashboard column; the selection is saved in `data/settings.json`.
- **Excel export always contains a `Mouza Name` column.**
- View / print a consumer bill.
- **Remission Calculator**: calculate remission for one Mouza or all saved
  bills. Goals can be an amount and/or percentage, and a bill count and/or
  bill percentage. Bills below a minimum amount can be excluded. Per-Mouza
  limits (max bills, bills %, max amount, amount %) can be configured when
  working across all Mouzas. Criteria/results can be saved and loaded again.
  Results can be exported to Excel, ODF or PDF.
- **Customisable PDF report**: choose which columns to print (Mouza, Consumer
  Name, Father Name, PSID, Khata, Within Due, After Due, Area, Year, Season,
  Status), edit every column heading, the title, details block, totals label
  and footer. Separate font family/size for the title, table header and body.
  Choose whether the title and table header repeat on every page or only the
  first page. Portrait or landscape.
- **PDF preview** before saving any remission PDF (a Preview button is also
  available inside the export options dialog), plus a general
  Tools -> Preview PDF for any PDF file. The preview supports page navigation
  and "go to page".
- **Export progress in %** for Excel, ODF and PDF exports.
- All installed Windows fonts are available in the PDF font selectors.
- **In-app User Guide** (Help -> User Guide, F1) with full-text search.
- **Recovery Calculator**: filter saved bills by Mouza / year / crop season /
  minimum amount, mark bills as collected (PAID) or pending (UNPAID), see
  recovered and pending amounts, save the calculation in SQLite and export it
  to Excel.
- **Optional remission reasons**: create reusable reasons and assign them to
  individual bills, or auto-assign them to selected remission bills - randomly
  (per bill, to a random count/percentage, or one random reason for all) or by
  amount-range rules. Reasons are saved in SQLite, included in saved remission
  criteria and can be exported.
- **Urdu name translation**: fully offline dictionary/transliteration mode, or
  an optional online mode using the free Google preset or your own URL/API
  (with `{text}`, `{api_key}` and an optional JSON response path). The app warns
  that machine translation may be wrong, lets you edit the Urdu text and saves
  it to the bills in SQLite (`name_urdu`, `father_urdu`).
- **Bills PDF in English or Urdu**: exports one bill slip per page for the
  selected bills (or the current filtered view), with a preview before saving.
  Urdu mode uses the saved Urdu names when available.
- Progress indicator shown during every export.
- All data is stored locally in `data/abiana_bills.sqlite3` next to the app.

## Requirements

- Python 3.11+
- wxPython, PyMuPDF and openpyxl (see `requirements.txt`)

## Run from source

```powershell
python -m pip install -r requirements.txt
python main.py
```

## Run tests

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

## Build the portable single-file executable

Easiest way (installs requirements and builds in one step):

```powershell
build.bat
```

Or manually:

```powershell
python -m pip install -r requirements-dev.txt
pyinstaller AbianaPro.spec --clean --noconfirm
```

The executable is written to `dist/AbianaPro.exe`. It is a single portable
file; copy it anywhere and run it. The version number is embedded in the EXE
metadata and shown in the window title / About dialog. User data is created in
a `data` folder next to the executable, so the app stays portable and never
writes into the temporary PyInstaller extraction folder.

## Project layout

```
main.py                 entry point
core/                   headless business logic (no wx imports)
  models.py             Bill / RecoverySnapshot / SavedRemission dataclasses
  pdf_extractor.py      PyMuPDF extraction engine (port of js/extractor.js)
  storage.py            SQLite repository (bills, recovery + saved remissions)
  excel_export.py       Excel export with Mouza Name column
  report_export.py      ODF and PDF exports (customisable PDF options)
  bill_pdf.py           English / Urdu bill-slip PDF generator
  remission.py          approximate remission subset selection + Mouza limits
  numbers.py            numeric / area parsing helpers
  fonts.py              installed Windows font discovery
  urdu_translator.py    offline transliteration + optional online API
  settings.py           portable JSON settings
  paths.py              portable resource/data paths
  version.py            application name and version
ui/                     wxPython views
  main_frame.py         main window
  columns_dialog.py     dashboard column visibility chooser
  mouza_dialog.py       per-file Mouza name editor + year/season
  bill_dialog.py        bill preview / print dialog
  remission_dialog.py   remission calculator + reasons + save/load + exports
  mouza_limits_dialog.py per-Mouza remission caps editor
  saved_remission_dialog.py saved remission browser
  pdf_options_dialog.py custom PDF columns, headings and fonts
  pdf_preview_dialog.py PDF preview for any PDF
  recovery_dialog.py    recovery calculator + saved calculations
  translation_dialog.py Urdu name translation workspace
  translation_settings_dialog.py offline/online API settings
  manual_dialog.py      searchable in-app user guide
  progress.py           percentage export progress window
  scroll_guard.py       touchpad inertia guard
tests/                  pytest tests for the core layer
AbianaPro.spec          PyInstaller single-file build
version_info.txt        Windows EXE version metadata
build.bat               one-step portable EXE build
```

## Offline note

The original web app used Google Translate for the Urdu name mode and Firebase
for storage. The desktop version is fully offline, so it uses local SQLite
storage and does not perform online translation. The Excel/PDF parsing and all
Mouza features work without a network connection.

## Developer

- **Name:** Haider Ali
- **E-Mail:** haider.ali2162@yahoo.com | nhdeveloper1@gmail.com
- **Phone:** +92300-6593188
