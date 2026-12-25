# AGENTS.md — Web App to Standalone Portable wxPython Migration

## 1. Mission & Core Principles

- **Goal:** Migrate an existing web application into a native desktop application built with **wxPython**, packaged into a **single, standalone portable executable** (`.exe` / binary) with zero external runtime dependencies.
- **Native Desktop First:** Translate web UI patterns (DOM, CSS Flexbox/Grid, async `fetch`) into idiomatic wxPython widgets, sizers, and background worker threads—do not simply embed a browser unless explicitly instructed.
- **Portability Guarantee:** Every file path, asset lookup, database file, and config write must work identically when run from source (`python main.py`) and when frozen inside a single-file bundle (`sys._MEIPASS` / executable directory).
- **Minimal, Incremental Migration:** Port feature-by-feature in vertical slices (UI + state + backend logic + tests) rather than attempting a big-bang rewrite.

---

## 2. Project Context & Commands

> *Update the bracketed fields to match your repository structure.*

- **Source Web App Path:** `[e.g., ./web/ or ./frontend/ & ./backend/]`
- **Target wxPython App Path:** `[e.g., ./desktop/]`
- **Python Version:** `[e.g., Python 3.11+]`
- **Virtual Environment / Runner:** `[e.g., uv run / .venv/Scripts/python]`
- **Run Desktop App (Dev):** `[e.g., python desktop/main.py]`
- **Run Tests:** `[e.g., pytest desktop/tests]`
- **Lint & Typecheck:** `[e.g., ruff check desktop && mypy desktop]`
- **Build Portable Executable:** `[e.g., pyinstaller desktop/app.spec --clean --noconfirm]`

---

## 3. Architecture & Web-to-wxPython Translation Rules

### Separation of Concerns (MVP / MVVM)

- Keep all business logic, API clients, data validation, and storage strictly decoupled from `wx` UI classes so core logic can be unit-tested headlessly without a GUI display.
- UI frames/panels should only bind `wx` events, delegate actions to controllers/services, and render state updates.

### Web-to-wxPython Component Mapping

- **CSS Flexbox / Grid** → Use `wx.BoxSizer`, `wx.FlexGridSizer`, and `wx.GridBagSizer`. **Never use hardcoded pixel coordinates** (`pos=(x, y)`), as they break across OS DPI scaling and font sizes.
- **HTML Forms & Inputs** → `wx.TextCtrl`, `wx.ComboBox`, `wx.Choice`, `wx.CheckBox`, `wx.SpinCtrl`, `wx.DatePickerCtrl`.
- **Tables / Data Grids** → `wx.dataview.DataViewListCtrl` or virtual `wx.ListCtrl` (`wx.LC_VIRTUAL`) for large datasets.
- **Routing / Multi-Page Views** → `wx.Notebook`, `wx.Simplebook`, or panel swapping inside a master `wx.BoxSizer`.
- **Modals / Toasts** → `wx.Dialog` (always call `.Destroy()` after `.ShowModal()`), `wx.MessageDialog`, or `wx.StatusBar`.

### Threading & Responsiveness (Critical)

- **Never block the wxPython MainLoop:** Any network request, file I/O, database query, or heavy computation (equivalent to `async/await` or `fetch` in the web app) MUST run in a background `threading.Thread` or `concurrent.futures.ThreadPoolExecutor`.
- **Thread-Safe UI Updates:** Never touch or mutate a `wx` widget from a background thread. Always marshal updates back to the main GUI thread using `wx.CallAfter(...)` or `wx.PostEvent(...)`.

---

## 4. Standalone Portable Packaging Rules (PyInstaller / Nuitka)

All code written must be compatible with single-file frozen builds (`--onefile`):

1. **Read-Only Bundled Assets (Icons, Images, SQL schemas):**
   Always resolve bundled resources via a dedicated path helper that checks `sys._MEIPASS`:
   
   ```python
   import sys
   from pathlib import Path
   
   def resource_path(relative_path: str) -> Path:
       base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
       return base / relative_path
   ```

2. **Writable Portable Data (SQLite DBs, Configs, Logs, Exports):**
   Never write runtime data inside `sys._MEIPASS` (it is a temporary folder deleted on exit). Store portable user data next to the executable:
   
   ```python
   def portable_data_dir() -> Path:
       if getattr(sys, "frozen", False):
           return Path(sys.executable).resolve().parent / "data"
       return Path(__file__).resolve().parent / "data"
   ```

3. **High-DPI Awareness:**
   Enable DPI awareness on Windows before initializing `wx.App` (via manifest or `ctypes.windll.shcore.SetProcessDpiAwareness(1)`) so text and icons do not appear blurry on 4K/laptop screens.

4. **Hidden Imports & Clean `.spec`:**
   Keep PyInstaller configuration in a version-controlled `.spec` file (with `console=False` for GUI builds). Explicitly register any dynamic imports (e.g., `wx.adv`, `wx.dataview`, `sqlite3`, SSL certificates via `certifi`).

---

## 5. Execution Workflow

For every feature or screen migrated from the web app:

1. **Audit Source Feature:** Inspect the web app's component, state transitions, API endpoints/logic, and edge cases.
2. **Port Logic First:** Implement and unit-test the pure-Python service/model layer.
3. **Build wxPython View:** Construct the responsive sizer-based UI and wire background workers with `wx.CallAfter`.
4. **Verify Dev & Frozen Compatibility:**
   - Run `pytest`, linter, and typechecker.
   - Verify no hardcoded paths, blocking main-thread calls, or leaked `wx.Dialog` instances exist.
   - When packaging changes occur, test the built single-file executable from a clean directory (outside the project folder) to confirm true portability.

---

## 6. Code Quality & Safety Guardrails

- **Explicit Typing:** Use Python type annotations on all functions, models, and event handlers.
- **Graceful Error Handling:** Catch exceptions in background worker threads and surface user-friendly error dialogs via `wx.CallAfter` rather than letting threads fail silently.
- **No Unnecessary Dependencies:** Prefer Python's standard library (`sqlite3`, `json`, `urllib`/`httpx`, `pathlib`, `threading`) and native `wx` controls to keep the final portable executable small and fast to start.
- **Resource Cleanup:** Properly unbind events, stop `wx.Timer` instances, close background threads, and destroy dialogs on window close (`wx.EVT_CLOSE`).
