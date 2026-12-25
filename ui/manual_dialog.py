"""Professional in-app user guide with a search box."""

from __future__ import annotations

import html
import re

import wx
from wx.html import HtmlWindow

from core.version import APP_NAME, APP_VERSION
from ui.scroll_guard import install_scroll_guard


def _section(title: str, body: str) -> tuple[str, str]:
    return title, f"""
        <h1 style="color:#084298; border-bottom: 2px solid #0d6efd; padding-bottom: 6px;">{html.escape(title)}</h1>
        {body}
        <p>&nbsp;</p>
    """


MANUAL_SECTIONS: list[tuple[str, str]] = [
    _section("Getting Started", """
        <p><b>Abiana Pro</b> is an offline desktop extractor for Punjab Abiana bills.
        Everything runs on your computer - there is no login, no cloud account and no internet connection required.</p>
        <table bgcolor="#eef4ff" cellpadding="10" width="100%"><tr><td>
            <b>Typical workflow</b><br>
            1. Open one or more Abiana PDF files.<br>
            2. Check / edit the Mouza name for each file.<br>
            3. Press <b>FETCH PDF DATA</b> and wait for extraction.<br>
            4. Review the bills in the table.<br>
            5. Use the Remission or Recovery calculator, then export to Excel / ODF / PDF.
        </td></tr></table>
        <p>Your saved bills are kept in <b>data\\abiana_bills.sqlite3</b> next to the executable, so you can close the app and continue later.</p>
    """),

    _section("Importing PDF Bills", """
        <p>Press <b>Open PDFs</b> in the toolbar (or File -&gt; Open PDFs, Ctrl+O). You can select several PDF files at once.</p>
        <h3>Selected PDFs window</h3>
        <ul>
            <li>Every file name is used as its <b>Mouza name</b> by default.</li>
            <li>Select a file in the list and correct its Mouza in the <b>Selected file Mouza</b> field.</li>
            <li>Double-click the Mouza cell in the list to edit it directly.</li>
            <li>Use <b>Apply to All</b> when several files belong to the same Mouza.</li>
            <li>Set an optional <b>Year</b> and <b>Crop Season</b> (Kharif / Rabi). These are stored with every bill.</li>
        </ul>
        <p>Extraction runs in the background. The progress bar and status text show the current file and page.</p>
    """),

    _section("Bills Table", """
        <h3>Filters</h3>
        <ul>
            <li><b>Search</b> - matches name, father name, Urdu name, Mouza, PSID, Khata, area and amounts.</li>
            <li><b>Min Amt</b> - hides bills with an amount below the entered value. Leave it empty to show all.</li>
            <li><b>Mouza</b> - shows one Mouza or all Mouzas.</li>
        </ul>
        <h3>Editing</h3>
        <p>Click a cell (Mouza, Name, Father, PSID, Khata, Within Due, After Due, Area, Urdu Name) and type the new value.
        Press <b>Enter</b> or click elsewhere to save it to the local database.</p>
        <h3>Urdu names</h3>
        <ul>
            <li>The <b>اردو نام / Urdu Names</b> toggle button shows or hides the
                <b>Consumer Name (Urdu)</b> and <b>Father Name (Urdu)</b> columns.</li>
            <li>Saved translations appear automatically after you return from
                Tools -&gt; Translate Names to Urdu. You can also fix an Urdu cell directly in the table.</li>
            <li>Your choice is remembered the next time the app starts.</li>
        </ul>
        <h3>Showing / hiding columns</h3>
        <p>Press <b>⚙ Hide/Show Columns...</b> above the table. Tick the columns you want and press OK.
        Use <b>Show All</b> to bring everything back. The SR column is always visible, and your selection
        is saved in <b>data\\settings.json</b>.</p>
        <h3>Actions</h3>
        <ul>
            <li><b>View / Print Bill</b> - previews the selected bill and offers printing.</li>
            <li><b>Delete Selected</b> - deletes the selected bill.</li>
            <li><b>Clear All</b> - deletes every saved bill (or only the selected Mouza if a Mouza filter is active).</li>
            <li><b>Remove Duplicate PSIDs</b> - keeps the first bill for each PSID.</li>
        </ul>
    """),

    _section("Remission Calculator", """
        <p>Open it with the <b>Remission Calculator</b> button or Tools -&gt; Remission Calculator.</p>
        <h3>1. Scope</h3>
        <p>Choose <b>All Mouzas</b> or one specific Mouza. <b>Exclude bills below</b> removes small bills before calculating.</p>
        <h3>2. Goal</h3>
        <ul>
            <li>Enter a remission <b>amount</b> OR an <b>amount %</b>.</li>
            <li>Optionally enter a <b>number of bills</b> OR a <b>bills %</b>.</li>
            <li>If the bill count is empty, it is estimated from the average bill amount.</li>
        </ul>
        <h3>3. Per-Mouza limits (All Mouzas)</h3>
        <p>The <b>Per-Mouza Limits...</b> button opens a table where each Mouza can have a
        <b>Max Bills</b>, <b>Bills %</b>, <b>Max Amount</b> and <b>Amount %</b>. Empty fields mean no limit.
        Quick apply fields let you set the same percentage for every Mouza.</p>
        <h3>4. Result</h3>
        <p>The summary shows the target, selected amount/count, accuracy and remaining totals.
        The calculator tries to get close to the goal but does not guarantee 100% accuracy.</p>
        <h3>5. Save / Load</h3>
        <p><b>Save Remission</b> stores the criteria and the selected bills in SQLite.
        <b>Load Saved</b> restores a saved criteria and recalculates it.</p>
        <h3>6. Export</h3>
        <p>Excel, ODF and PDF buttons appear below the preview table. PDF export first opens the
        <b>PDF Export Options</b> window and then a preview before saving.</p>
    """),

    _section("Remission Reasons (optional)", """
        <p>Reasons let you record why a bill was included in a remission. They are completely optional -
        you can calculate and export a remission without any reason.</p>
        <ul>
            <li>Type a reason (for example <i>Flood damage</i>) and press <b>Add Reason</b>.</li>
            <li>Select one or more bills in the preview table, choose a reason and press
                <b>Assign to Selected Bills</b>.</li>
            <li><b>Clear Reason</b> removes the reason from the selected bills.</li>
            <li><b>Auto-Assign Reasons...</b> fills reasons automatically for the selected remission bills:
                <ul>
                    <li><b>Random</b> tab - give every bill its own random reason, give random reasons to a
                        random number/percentage of bills, or pick one random reason for all bills.</li>
                    <li><b>By Amount Criteria</b> tab - add rules that assign a reason when a bill's amount
                        falls within a minimum/maximum range (first matching rule wins).</li>
                </ul></li>
            <li>The reason is stored with the bill in SQLite, included in saved remission criteria and
                can be exported (select the <b>Reason</b> column in the PDF options; Excel/ODF add it
                automatically when a reason exists).</li>
        </ul>
    """),

    _section("Translate Names to Urdu", """
        <p>Open <b>Tools -&gt; Translate Names to Urdu...</b>. The dialog lists the bills in the current view.</p>
        <table bgcolor="#fff8e6" cellpadding="10" width="100%"><tr><td>
            <b>Warning:</b> machine translation is not perfect. Names can be transliterated incorrectly.
            Always review the Urdu text before applying it.
        </td></tr></table>
        <h3>Offline mode</h3>
        <p>Uses a built-in name dictionary and a rule-based transliterator. It needs no internet connection.</p>
        <h3>Online mode (optional)</h3>
        <ul>
            <li>Open <b>Translation Settings</b> and choose <b>Online API</b>.</li>
            <li>The <b>Google Free Preset</b> fills the free Google Translate endpoint. It is unofficial and may be
                rate-limited or stop working.</li>
            <li>You can provide your own URL instead. Use <b>{text}</b> where the name goes and
                <b>{api_key}</b> for an optional key, for example:
                <tt>https://example.com/translate?key={api_key}&amp;q={text}</tt></li>
            <li><b>JSON response path</b> tells the app where the translated text is in a JSON response
                (dots for nesting, numbers for list indexes, e.g. <tt>0.0.0</tt>). Leave it empty for a plain-text response.</li>
            <li>Use <b>Test</b> to check the API before translating.</li>
        </ul>
        <h3>Applying results</h3>
        <p>You can edit the Urdu name cells directly, then press <b>Save Urdu Names to DB</b> to store them in the local
        SQLite database (columns <tt>name_urdu</tt> and <tt>father_urdu</tt> in <tt>data\\abiana_bills.sqlite3</tt>).
        Saved Urdu names appear in the bill details and can be used in the Urdu bills PDF.</p>
    """),

    _section("Bills PDF (English / Urdu)", """
        <p>Use the <b>🖨 Bills PDF</b> button or <b>File -&gt; Export Bills PDF...</b>.</p>
        <ul>
            <li>If rows are selected in the table, those bills are exported. Otherwise the current filtered view is used.</li>
            <li>Choose <b>English</b> or <b>Urdu</b>.</li>
            <li>English uses Consumer Name and Father Name. Urdu uses the saved Urdu names when available and falls
                back to the English value otherwise.</li>
            <li>One bill slip is written per page, with Mouza, PSID, Khata, amounts, area, year, season and status.</li>
            <li>A PDF preview opens first. Press <b>Save PDF As...</b> to keep it or close the preview to discard it.</li>
        </ul>
        <table bgcolor="#eef4ff" cellpadding="10" width="100%"><tr><td>
            <b>Tip:</b> if the Urdu names look wrong, go back to Translate Names to Urdu, correct them and save again.
        </td></tr></table>
    """),

    _section("PDF Export Options", """
        <p>These options apply to the remission PDF report:</p>
        <table border="1" cellpadding="6" bordercolor="#ced4da" width="100%">
            <tr bgcolor="#eef4ff"><th align="left" width="32%">Option</th><th align="left">What it does</th></tr>
            <tr><td>Columns to print</td><td>Tick any field: SR, Mouza, Consumer Name, Father Name, PSID, Khata, Within Due, After Due, Area, Year, Season, Status. Edit the heading text next to each field.</td></tr>
            <tr><td>Report title</td><td>The main heading printed on the report.</td></tr>
            <tr><td>Details block</td><td>Free text shown below the title. Edit or untick it to hide it.</td></tr>
            <tr><td>Fonts</td><td>Separate font family and size for the title, table header and body text. All installed Windows fonts are listed.</td></tr>
            <tr><td>Title heading</td><td>Print the title on the first page only or on every page.</td></tr>
            <tr><td>Table heading</td><td>Print the column headings on every page or on the first page only.</td></tr>
            <tr><td>Totals</td><td>Show or hide the totals row and change its label.</td></tr>
            <tr><td>Page numbers / footer</td><td>Show page numbers and add an optional footer note.</td></tr>
            <tr><td>Orientation</td><td>Portrait or Landscape.</td></tr>
        </table>
        <p>After the PDF is generated, a <b>preview window</b> opens. Use <b>Save PDF As...</b> to keep it or Close to discard it.</p>
    """),

    _section("Recovery Calculator", """
        <p>Open it with the <b>Recovery Calculator</b> button or Tools -&gt; Recovery Calculator.</p>
        <ul>
            <li>Filter by <b>Mouza</b>, <b>Year</b>, <b>Crop Season</b>, <b>Status</b> and <b>Min Amount</b>.</li>
            <li>Select rows and press <b>Mark Selected Collected (Paid)</b> or <b>Mark Selected Pending (Unpaid)</b>.</li>
            <li>The summary shows total, recovered and pending bills and amounts.</li>
            <li><b>Save Calculation</b> stores a snapshot in the database; see it in the <b>Saved Calculations</b> tab.</li>
            <li><b>Export Excel</b> writes the current scope with status information.</li>
        </ul>
        <p>Because bills are already stored in SQLite, you never need to import the same PDF again.</p>
    """),

    _section("Data Storage & Backup", """
        <table bgcolor="#fff8e6" cellpadding="10" width="100%"><tr><td>
            <b>Important:</b> all data is local. Back up the <b>data</b> folder if you want to keep a copy.
        </td></tr></table>
        <ul>
            <li><b>data\\abiana_bills.sqlite3</b> - bills, recovery snapshots and saved remissions.</li>
            <li><b>data\\settings.json</b> - translation settings (offline/online URL, optional API key).</li>
            <li><b>data\\exports\\</b> - default folder for exported Excel / ODF / PDF files.</li>
        </ul>
        <p>The app is portable: copy the executable and the data folder together to another computer to keep your records.</p>
    """),

    _section("Troubleshooting & Tips", """
        <h3>No bills were extracted</h3>
        <p>The PDF may be a scanned image without a text layer. Abiana Pro needs a text-based PDF.</p>
        <h3>A PDF could not be processed</h3>
        <p>Check that the file is a valid, unencrypted PDF. Other files in the same selection continue processing.</p>
        <h3>Touchpad keeps scrolling</h3>
        <p>Click once in the table to stop the inertia. The app also suppresses the remaining touchpad inertia events after a click or key press.</p>
        <h3>Excel PSID looks wrong</h3>
        <p>PSIDs are written as text, so 17-digit numbers keep all their digits.</p>
        <h3>Where is my old data?</h3>
        <p>Data from a previous version is migrated automatically when the new version opens the same SQLite file.</p>
    """),

    _section("Developer & Contact", f"""
        <table border="1" cellpadding="8" bordercolor="#ced4da" width="100%">
            <tr bgcolor="#eef4ff"><th align="left" width="30%">Field</th><th align="left">Details</th></tr>
            <tr><td><b>Name</b></td><td>Haider Ali</td></tr>
            <tr><td><b>E-Mail</b></td><td>haider.ali2162@yahoo.com<br>nhdeveloper1@gmail.com</td></tr>
            <tr><td><b>Phone</b></td><td>+92300-6593188</td></tr>
            <tr><td><b>Application</b></td><td>{html.escape(APP_NAME)} v{html.escape(APP_VERSION)}</td></tr>
        </table>
        <p>For questions, bug reports or feature requests please contact the developer using the details above.</p>
    """),
]


def _plain_text(markup: str) -> str:
    text = re.sub(r"<[^>]+>", " ", markup)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip().lower()


class ManualDialog(wx.Dialog):
    def __init__(self, parent: wx.Window):
        super().__init__(
            parent,
            title=f"{APP_NAME} v{APP_VERSION} - User Guide",
            size=(1120, 820),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self._sections = MANUAL_SECTIONS
        self._section_text = [_plain_text(title + " " + body) for title, body in self._sections]
        self._visible_indices: list[int] = []

        root = wx.BoxSizer(wx.VERTICAL)

        header = wx.Panel(self)
        header_sizer = wx.BoxSizer(wx.HORIZONTAL)
        title = wx.StaticText(header, label=f"📘 {APP_NAME} - User Guide")
        font = title.GetFont()
        font.SetPointSize(font.GetPointSize() + 5)
        font.MakeBold()
        title.SetFont(font)
        header_sizer.Add(title, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 24)
        self.search_ctrl = wx.SearchCtrl(header, style=wx.TE_PROCESS_ENTER)
        self.search_ctrl.SetMinSize((330, -1))
        self.search_ctrl.SetDescriptiveText("Search the guide (e.g. remission, font, backup)...")
        header_sizer.Add(self.search_ctrl, 1, wx.ALIGN_CENTER_VERTICAL)
        header.SetSizer(header_sizer)
        root.Add(header, 0, wx.EXPAND | wx.ALL, 10)

        splitter = wx.SplitterWindow(self, style=wx.SP_LIVE_UPDATE | wx.SP_3DSASH)
        left = wx.Panel(splitter)
        left_sizer = wx.BoxSizer(wx.VERTICAL)
        self.topic_list = wx.ListBox(left)
        left_sizer.Add(self.topic_list, 1, wx.EXPAND)
        left.SetSizer(left_sizer)

        right = wx.Panel(splitter)
        right_sizer = wx.BoxSizer(wx.VERTICAL)
        self.html = HtmlWindow(right, style=wx.html.HW_SCROLLBAR_AUTO)
        self.html.SetStandardFonts(11, "Segoe UI", "Consolas")
        install_scroll_guard(self.html)
        right_sizer.Add(self.html, 1, wx.EXPAND)
        right.SetSizer(right_sizer)

        splitter.SplitVertically(left, right, 300)
        splitter.SetMinimumPaneSize(220)
        root.Add(splitter, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)

        bottom = wx.BoxSizer(wx.HORIZONTAL)
        self.result_label = wx.StaticText(self, label="")
        bottom.Add(self.result_label, 0, wx.ALIGN_CENTER_VERTICAL)
        bottom.AddStretchSpacer()
        bottom.Add(wx.Button(self, id=wx.ID_CANCEL, label="Close"), 0)
        root.Add(bottom, 0, wx.EXPAND | wx.ALL, 10)

        self.SetSizer(root)
        self.CentreOnParent()

        self.search_ctrl.Bind(wx.EVT_TEXT, lambda e: self._apply_search())
        self.topic_list.Bind(wx.EVT_LISTBOX, self._on_topic_selected)

        self._apply_search()

    # ------------------------------------------------------------------
    def _apply_search(self) -> None:
        query = self.search_ctrl.GetValue().strip().lower()
        if query:
            self._visible_indices = [i for i, text in enumerate(self._section_text) if query in text]
        else:
            self._visible_indices = list(range(len(self._sections)))

        self.topic_list.Set([self._sections[i][0] for i in self._visible_indices])
        self.result_label.SetLabel(
            f"{len(self._visible_indices)} topic(s) found" if query else f"{len(self._visible_indices)} topics"
        )

        if not self._visible_indices:
            self.html.SetPage(
                "<html><body style='font-family: Segoe UI; padding: 20px'>"
                "<h2 style='color:#b02a37'>No matching topic</h2>"
                "<p>Try a different word, for example <b>remission</b>, <b>font</b>, <b>excel</b>, <b>mouza</b> or <b>backup</b>.</p>"
                "</body></html>"
            )
            return

        self.topic_list.SetSelection(0)
        self._show_section(self._visible_indices[0])

    def _on_topic_selected(self, event: wx.CommandEvent) -> None:
        index = self.topic_list.GetSelection()
        if 0 <= index < len(self._visible_indices):
            self._show_section(self._visible_indices[index])

    def _show_section(self, section_index: int) -> None:
        _, body = self._sections[section_index]
        self.html.SetPage(
            "<html><body style='font-family: Segoe UI; font-size: 10pt; color: #212529;'>"
            + body
            + "</body></html>"
        )
        self.html.Scroll(0, 0)
