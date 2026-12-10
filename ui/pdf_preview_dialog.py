"""PDF preview dialog rendered with PyMuPDF and wx bitmaps."""

from __future__ import annotations

import shutil
from pathlib import Path

import pymupdf
import wx

from core.paths import exports_dir
from ui.scroll_guard import install_scroll_guard


_ZOOM_OPTIONS = ("Fit width", "75%", "100%", "150%", "200%")


class PdfPreviewDialog(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window,
        pdf_path: str | Path,
        title: str = "PDF Preview",
        allow_save: bool = False,
        default_save_name: str | None = None,
    ):
        super().__init__(
            parent,
            title=title,
            size=(1040, 840),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.pdf_path = Path(pdf_path)
        self.allow_save = allow_save
        self.default_save_name = default_save_name or self.pdf_path.name
        self.saved_path: Path | None = None
        self.document = pymupdf.open(self.pdf_path)
        self.current_page = 0
        self._resize_timer = wx.Timer(self)
        self._resize_timer_id = self._resize_timer.GetId()
        self.Bind(wx.EVT_TIMER, self._on_resize_timer, self._resize_timer)

        root = wx.BoxSizer(wx.VERTICAL)

        nav = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_first = wx.Button(self, label="⏮ First", style=wx.BU_EXACTFIT)
        self.btn_prev = wx.Button(self, label="◀ Previous", style=wx.BU_EXACTFIT)
        self.btn_next = wx.Button(self, label="Next ▶", style=wx.BU_EXACTFIT)
        self.btn_last = wx.Button(self, label="Last ⏭", style=wx.BU_EXACTFIT)
        self.page_label = wx.StaticText(self, label="")
        nav.Add(self.btn_first, 0, wx.RIGHT, 4)
        nav.Add(self.btn_prev, 0, wx.RIGHT, 4)
        nav.Add(self.btn_next, 0, wx.RIGHT, 4)
        nav.Add(self.btn_last, 0, wx.RIGHT, 12)
        nav.Add(self.page_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
        nav.Add(wx.StaticText(self, label="Go to page:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.page_spin = wx.SpinCtrl(self, min=1, max=max(1, self.document.page_count), initial=1, size=(70, -1))
        nav.Add(self.page_spin, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 20)
        nav.Add(wx.StaticText(self, label="Zoom:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.zoom_choice = wx.Choice(self, choices=list(_ZOOM_OPTIONS))
        self.zoom_choice.SetSelection(0)
        nav.Add(self.zoom_choice, 0, wx.ALIGN_CENTER_VERTICAL)
        root.Add(nav, 0, wx.EXPAND | wx.ALL, 8)

        self.scroll = wx.ScrolledWindow(self, style=wx.VSCROLL | wx.HSCROLL)
        self.scroll.SetScrollRate(12, 12)
        self.scroll.SetBackgroundColour(wx.Colour(225, 228, 232))
        install_scroll_guard(self.scroll)
        self.bitmap = wx.StaticBitmap(self.scroll, bitmap=wx.Bitmap(1, 1))
        scroll_sizer = wx.BoxSizer(wx.VERTICAL)
        scroll_sizer.Add(self.bitmap, 0, wx.ALL | wx.ALIGN_CENTER_HORIZONTAL, 10)
        self.scroll.SetSizer(scroll_sizer)
        root.Add(self.scroll, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        bottom = wx.BoxSizer(wx.HORIZONTAL)
        if self.allow_save:
            self.btn_save = wx.Button(self, label="💾 Save PDF As...")
            bottom.Add(self.btn_save, 0, wx.RIGHT, 8)
        bottom.AddStretchSpacer()
        bottom.Add(wx.Button(self, id=wx.ID_CANCEL, label="Close"), 0)
        root.Add(bottom, 0, wx.EXPAND | wx.ALL, 8)

        self.SetSizer(root)
        self.CentreOnParent()

        self.btn_first.Bind(wx.EVT_BUTTON, lambda e: self._go_to(0))
        self.btn_prev.Bind(wx.EVT_BUTTON, lambda e: self._go_to(self.current_page - 1))
        self.btn_next.Bind(wx.EVT_BUTTON, lambda e: self._go_to(self.current_page + 1))
        self.btn_last.Bind(wx.EVT_BUTTON, lambda e: self._go_to(self.document.page_count - 1))
        self.page_spin.Bind(wx.EVT_SPINCTRL, self._on_page_spin)
        self.page_spin.Bind(wx.EVT_TEXT, self._on_page_spin)
        self.zoom_choice.Bind(wx.EVT_CHOICE, lambda e: self._render_page())
        self.scroll.Bind(wx.EVT_SIZE, self._on_resize)
        if self.allow_save:
            self.btn_save.Bind(wx.EVT_BUTTON, self._on_save)
        self.Bind(wx.EVT_SHOW, self._on_show)

    # ------------------------------------------------------------------
    def _on_show(self, event: wx.ShowEvent) -> None:
        if event.IsShown():
            self.Raise()
            wx.CallAfter(self._render_page)
        event.Skip()

    def _on_page_spin(self, event: wx.CommandEvent) -> None:
        self._go_to(self.page_spin.GetValue() - 1)

    # ------------------------------------------------------------------
    def _on_resize(self, event: wx.SizeEvent) -> None:
        event.Skip()
        self._resize_timer.Start(250, oneShot=True)

    def _on_resize_timer(self, event: wx.TimerEvent) -> None:
        self._render_page()

    def _zoom_scale(self, page: pymupdf.Page) -> float:
        selection = self.zoom_choice.GetStringSelection()
        if selection == "Fit width":
            width = self.scroll.GetClientSize().width or 900
            return max(0.2, (width - 24) / max(1.0, page.rect.width))
        try:
            return float(selection.rstrip("%")) / 100.0
        except ValueError:
            return 1.0

    def _render_page(self) -> None:
        if self.document is None or self.document.page_count == 0:
            return
        self.current_page = max(0, min(self.current_page, self.document.page_count - 1))
        try:
            with wx.BusyCursor():
                page = self.document.load_page(self.current_page)
                scale = self._zoom_scale(page)
                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                image = wx.Image(pixmap.width, pixmap.height, pixmap.samples)
                self.bitmap.SetBitmap(wx.Bitmap(image))
                self.bitmap.SetMinSize((pixmap.width, pixmap.height))
                self.scroll.FitInside()
                self.scroll.Layout()
        except Exception as exc:
            wx.MessageBox(f"Could not render this PDF page:\n{exc}", "PDF Preview", wx.OK | wx.ICON_ERROR, parent=self)
            return
        self._update_nav()

    def _update_nav(self) -> None:
        total = self.document.page_count if self.document else 0
        self.page_label.SetLabel(f"Page {self.current_page + 1:,} / {total:,}")
        self.page_spin.SetRange(1, max(1, total))
        self.page_spin.SetValue(self.current_page + 1)
        self.btn_first.Enable(self.current_page > 0)
        self.btn_prev.Enable(self.current_page > 0)
        self.btn_next.Enable(self.current_page < total - 1)
        self.btn_last.Enable(self.current_page < total - 1)

    def _go_to(self, page_index: int) -> None:
        if self.document is None:
            return
        page_index = max(0, min(page_index, self.document.page_count - 1))
        if page_index == self.current_page:
            return
        self.current_page = page_index
        self._render_page()
        self.scroll.Scroll(0, 0)

    # ------------------------------------------------------------------
    def _on_save(self, event: wx.CommandEvent) -> None:
        with wx.FileDialog(
            self,
            "Save PDF As",
            defaultDir=str(exports_dir()),
            defaultFile=self.default_save_name,
            wildcard="PDF files (*.pdf)|*.pdf",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return
            destination = Path(dialog.GetPath())

        try:
            if destination.resolve() != self.pdf_path.resolve():
                shutil.copyfile(self.pdf_path, destination)
        except Exception as exc:
            wx.MessageBox(f"Could not save the PDF:\n{exc}", "Save Error", wx.OK | wx.ICON_ERROR, parent=self)
            return
        self.saved_path = destination
        wx.MessageBox(f"PDF saved:\n{destination}", "Saved", wx.OK | wx.ICON_INFORMATION, parent=self)
        self.EndModal(wx.ID_OK)

    # ------------------------------------------------------------------
    def Destroy(self) -> bool:
        try:
            self._resize_timer.Stop()
        except Exception:
            pass
        if self.document is not None:
            try:
                self.document.close()
            except Exception:
                pass
            self.document = None
        return super().Destroy()
