"""Dialog for choosing which dashboard columns are visible."""

from __future__ import annotations

import wx


class ColumnsDialog(wx.Dialog):
    """Checklist dialog used to hide or show dashboard columns."""

    def __init__(
        self,
        parent: wx.Window,
        columns: list[tuple[str, str]],
        hidden: set[str],
    ) -> None:
        super().__init__(parent, title="Dashboard Columns", size=(420, 500))
        self._columns = list(columns)
        self._checks: dict[str, wx.CheckBox] = {}

        root = wx.BoxSizer(wx.VERTICAL)
        intro = wx.StaticText(
            self,
            label="Tick the columns you want to show. The SR column is always visible.",
        )
        root.Add(intro, 0, wx.ALL, 12)

        box = wx.StaticBox(self, label="Columns")
        box_sizer = wx.StaticBoxSizer(box, wx.VERTICAL)
        for key, label in self._columns:
            check = wx.CheckBox(box, label=label)
            check.SetValue(key not in hidden)
            self._checks[key] = check
            box_sizer.Add(check, 0, wx.ALL, 6)
        root.Add(box_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        show_all = wx.Button(self, label="Show All")
        show_all.Bind(wx.EVT_BUTTON, self._on_show_all)
        buttons.Add(show_all, 0, wx.ALIGN_CENTER_VERTICAL)
        buttons.AddStretchSpacer()
        std_buttons = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
        if std_buttons is not None:
            buttons.Add(std_buttons, 0, wx.ALIGN_CENTER_VERTICAL)
        root.Add(buttons, 0, wx.EXPAND | wx.ALL, 12)

        self.SetSizer(root)
        self.Bind(wx.EVT_BUTTON, self._on_ok, id=wx.ID_OK)
        self.CentreOnParent()

    def _on_show_all(self, event: wx.CommandEvent) -> None:
        for check in self._checks.values():
            check.SetValue(True)

    def _on_ok(self, event: wx.CommandEvent) -> None:
        if not any(check.GetValue() for check in self._checks.values()):
            wx.MessageBox(
                "Keep at least one column visible.",
                "Dashboard Columns",
                wx.OK | wx.ICON_INFORMATION,
                parent=self,
            )
            return
        self.EndModal(wx.ID_OK)

    def hidden_columns(self) -> set[str]:
        return {key for key, check in self._checks.items() if not check.GetValue()}
