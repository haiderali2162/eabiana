"""Consumer bill preview / print dialog."""

from __future__ import annotations

import html
from pathlib import Path

import wx
from wx.html import HtmlEasyPrinting, HtmlWindow

from core.models import Bill


def _fmt_amount(value: str) -> str:
    raw = str(value or "").replace(",", "").strip()
    if not raw:
        return "0"
    try:
        return f"{float(raw):,.0f}"
    except ValueError:
        return raw


class BillDialog(wx.Dialog):
    def __init__(self, parent: wx.Window, bill: Bill):
        super().__init__(
            parent,
            title="Abiana Bill - Preview & Print",
            size=(760, 680),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.bill = bill

        panel = wx.Panel(self)
        root = wx.BoxSizer(wx.VERTICAL)

        self.html = HtmlWindow(panel, style=wx.html.HW_SCROLLBAR_AUTO)
        self.html.SetPage(self._build_html())
        root.Add(self.html, 1, wx.EXPAND | wx.ALL, 8)

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_print = wx.Button(panel, label="🖨 Print Bill")
        self.btn_close = wx.Button(panel, id=wx.ID_CANCEL, label="Close")
        buttons.AddStretchSpacer()
        buttons.Add(self.btn_print, 0, wx.RIGHT, 8)
        buttons.Add(self.btn_close, 0)
        root.Add(buttons, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        panel.SetSizer(root)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.CentreOnParent()

        self.btn_print.Bind(wx.EVT_BUTTON, self._on_print)

    def _fields(self) -> list[tuple[str, str]]:
        bill = self.bill
        source = "—"
        if bill.pdf_path:
            source = f"{Path(bill.pdf_path).name} (page {bill.page_number})"
        return [
            ("Mouza Name / موضع", bill.mouza or "N/A"),
            ("Year", bill.year or "—"),
            ("Crop Season", bill.season or "—"),
            ("PSID Number", bill.psid or "N/A"),
            ("Khata No / کھاتہ", bill.khata or "N/A"),
            ("Consumer Name / نام", bill.name or "N/A"),
            ("Father Name / ولدیت", bill.father or "N/A"),
            ("Within Due / مقررہ تاریخ تک", _fmt_amount(bill.amount)),
            ("After Due / بعد از تاریخ", _fmt_amount(bill.late)),
            ("Area / رقبہ", bill.area or "—"),
            ("Status", bill.status or "UNPAID"),
            ("Reason", bill.reason or "—"),
            ("Consumer Name (Urdu)", bill.name_urdu or "—"),
            ("Father Name (Urdu)", bill.father_urdu or "—"),
            ("Source PDF", source),
        ]

    def _build_html(self) -> str:
        rows = "\n".join(
            f"<tr><th align='left' style='padding:7px;background:#f1f5f9;border:1px solid #cbd5e1;width:38%'>{html.escape(label)}</th>"
            f"<td style='padding:7px;border:1px solid #cbd5e1'>{html.escape(str(value))}</td></tr>"
            for label, value in self._fields()
        )
        return f"""
        <html><body style="font-family: Segoe UI, Arial, sans-serif; color:#1f2937">
            <div style="background:#0f5132;color:#ffffff;padding:14px;text-align:center;border-radius:6px">
                <div style="font-size:11px;opacity:.85">GOVERNMENT OF THE PUNJAB - IRRIGATION DEPARTMENT</div>
                <h2 style="margin:4px 0">Punjab Irrigation Department - Abiana Bill</h2>
            </div>
            <h3 style="text-align:center;margin:14px 0 8px">Mouza: {html.escape(self.bill.mouza or 'N/A')}</h3>
            <table width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse">
                {rows}
            </table>
            <p style="text-align:center;color:#6b7280;font-size:11px;margin-top:14px">
                Abiana Pro - Offline Desktop Edition
            </p>
        </body></html>
        """

    def _on_print(self, event: wx.CommandEvent) -> None:
        printer = HtmlEasyPrinting(name="Abiana Bill", parentWindow=self)
        printer.GetPrintData().SetOrientation(wx.PORTRAIT)
        printer.PrintText(self._build_html(), "Abiana Consumer Bill")
