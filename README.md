# Abiana Pro - Offline Desktop Edition (wxPython)

Native desktop port of the Abiana Pro PDF extractor. It runs completely
offline: no login, no Firebase, no internet connection.

## Features

- Select **multiple PDF files** at once (file picker).
- Every PDF file name is used as its **Mouza name** by default.
- The Mouza name can be edited **before extraction** (per file) and **after
  extraction** directly in the bills table.
- Extracts PSID, Consumer Name, Father Name, Khata No, Within Due, After Due
  and Area from every page.
- Search, Mouza filter, sortable columns and editable table cells.
- Live dashboard: total bills, duplicate PSIDs and total collection.
- **Excel export always contains a `Mouza Name` column.**
- View / print a consumer bill.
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

```powershell
python -m pip install -r requirements-dev.txt
pyinstaller AbianaPro.spec --clean --noconfirm
```

The executable is written to `dist/AbianaPro.exe`. It is a single portable
file; copy it anywhere and run it. User data is created in a `data` folder next
to the executable, so the app stays portable and never writes into the
temporary PyInstaller extraction folder.

## Project layout

```
main.py                 entry point
core/                   headless business logic (no wx imports)
  models.py             Bill dataclass
  pdf_extractor.py      PyMuPDF extraction engine (port of js/extractor.js)
  storage.py            SQLite repository
  excel_export.py       Excel export with Mouza Name column
  paths.py              portable resource/data paths
ui/                     wxPython views
  main_frame.py         main window
  mouza_dialog.py       per-file Mouza name editor
  bill_dialog.py        bill preview / print dialog
tests/                  pytest tests for the core layer
AbianaPro.spec          PyInstaller single-file build
```

## Offline note

The original web app used Google Translate for the Urdu name mode and Firebase
for storage. The desktop version is fully offline, so it uses local SQLite
storage and does not perform online translation. The Excel/PDF parsing and all
Mouza features work without a network connection.
