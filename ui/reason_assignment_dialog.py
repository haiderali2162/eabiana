"""Dialog for automatic remand reason assignment.

Two modes are offered in tabs:

* Random - apply random reasons to all selected bills, to a random subset of
  bills (count or percentage), or one random reason to every selected bill.
* By Amount Criteria - assign a reason per amount range (first match wins).
"""

from __future__ import annotations

import wx
from wx.lib.scrolledpanel import ScrolledPanel

from core.reason_assignment import ReasonRule


def _parse_optional_float(ctrl: wx.TextCtrl) -> float | None:
    text = ctrl.GetValue().strip().replace(",", "")
    if not text:
        return None
    return float(text)


class ReasonAssignmentDialog(wx.Dialog):
    """Collects the automatic reason assignment mode and parameters."""

    MODE_RANDOM_ALL = "random_all"
    MODE_RANDOM_SUBSET = "random_subset"
    MODE_RANDOM_ONE = "random_one"
    MODE_RULES = "rules"

    def __init__(
        self,
        parent: wx.Window,
        reasons: list[str],
        bill_count: int,
        initial_rules: list[ReasonRule] | None = None,
    ):
        super().__init__(
            parent,
            title="Auto-Assign Remission Reasons",
            size=(760, 560),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.reasons = [r for r in reasons if r]
        self.bill_count = bill_count
        self.mode = self.MODE_RANDOM_ALL
        self.count: int | None = None
        self.percent: float | None = None
        self.rules: list[ReasonRule] = []
        self._rule_rows: list[dict] = []

        panel = wx.Panel(self)
        root = wx.BoxSizer(wx.VERTICAL)

        info = wx.StaticText(
            panel,
            label=(
                f"{bill_count:,} selected bill(s) and {len(self.reasons)} reason(s) available. "
                "Existing reasons will be overwritten."
            ),
        )
        root.Add(info, 0, wx.ALL, 8)

        self.notebook = wx.Notebook(panel)
        self.notebook.AddPage(self._build_random_page(self.notebook), "Random")
        self.notebook.AddPage(self._build_rules_page(self.notebook), "By Amount Criteria")
        root.Add(self.notebook, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        panel.SetSizer(root)
        buttons = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        outer.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(outer)
        self.CentreOnParent()

        self.rb_random_all.Bind(wx.EVT_RADIOBUTTON, self._on_random_mode_changed)
        self.rb_random_subset.Bind(wx.EVT_RADIOBUTTON, self._on_random_mode_changed)
        self.rb_random_one.Bind(wx.EVT_RADIOBUTTON, self._on_random_mode_changed)
        self.btn_add_rule.Bind(wx.EVT_BUTTON, self._on_add_rule)

        ok_button = self.FindWindowById(wx.ID_OK)
        if ok_button:
            ok_button.Bind(wx.EVT_BUTTON, self._on_ok)

        for rule in initial_rules or []:
            self._add_rule_row(rule)
        if not self._rule_rows:
            self._add_rule_row()
        self._update_random_controls()

    # ------------------------------------------------------------------
    def _build_random_page(self, parent: wx.Window) -> wx.Panel:
        page = wx.Panel(parent)
        sizer = wx.BoxSizer(wx.VERTICAL)

        self.rb_random_all = wx.RadioButton(
            page,
            label="Give every selected bill its own random reason",
            style=wx.RB_GROUP,
        )
        self.rb_random_all.SetValue(True)
        sizer.Add(self.rb_random_all, 0, wx.ALL, 10)

        self.rb_random_subset = wx.RadioButton(
            page,
            label="Give random reasons to random bills only:",
        )
        sizer.Add(self.rb_random_subset, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)

        subset_row = wx.BoxSizer(wx.HORIZONTAL)
        subset_row.Add(
            wx.StaticText(page, label="Number of bills:"),
            0,
            wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            6,
        )
        self.subset_count_ctrl = wx.TextCtrl(page, size=(100, -1))
        subset_row.Add(self.subset_count_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 18)
        subset_row.Add(
            wx.StaticText(page, label="or Bills %:"),
            0,
            wx.ALIGN_CENTER_VERTICAL | wx.RIGHT,
            6,
        )
        self.subset_percent_ctrl = wx.TextCtrl(page, size=(80, -1))
        subset_row.Add(self.subset_percent_ctrl, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer.Add(subset_row, 0, wx.LEFT | wx.RIGHT | wx.TOP, 34)

        self.rb_random_one = wx.RadioButton(
            page,
            label="Pick ONE random reason and give it to every selected bill",
        )
        sizer.Add(self.rb_random_one, 0, wx.ALL, 10)

        hint = wx.StaticText(
            page,
            label=(
                "Random modes use the reasons list from the Remission Calculator. "
                "For 'random bills only', fill either the number of bills or the percentage."
            ),
        )
        sizer.Add(hint, 0, wx.ALL, 10)
        page.SetSizer(sizer)
        return page

    def _build_rules_page(self, parent: wx.Window) -> wx.Panel:
        page = wx.Panel(parent)
        sizer = wx.BoxSizer(wx.VERTICAL)

        hint = wx.StaticText(
            page,
            label=(
                "Assign a reason based on the bill amount (PKR). Min and max are inclusive; "
                "leave either empty for no bound.\nRules are checked top to bottom - the first "
                "matching rule wins. Bills that match no rule keep their existing reason."
            ),
        )
        sizer.Add(hint, 0, wx.ALL, 8)

        header = wx.BoxSizer(wx.HORIZONTAL)
        header.Add(wx.StaticText(page, label="Reason", size=(230, -1)), 0, wx.RIGHT, 8)
        header.Add(wx.StaticText(page, label="Min amount (PKR)", size=(110, -1)), 0, wx.RIGHT, 8)
        header.Add(wx.StaticText(page, label="Max amount (PKR)", size=(110, -1)), 0, wx.RIGHT, 8)
        sizer.Add(header, 0, wx.LEFT | wx.RIGHT | wx.TOP, 14)

        self.rules_host = ScrolledPanel(page)
        self.rules_explicit_sizer = wx.BoxSizer(wx.VERTICAL)
        self.rules_host.SetSizer(self.rules_explicit_sizer)
        self.rules_host.SetMinSize((-1, 220))
        sizer.Add(self.rules_host, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)

        self.btn_add_rule = wx.Button(page, label="+ Add Rule")
        sizer.Add(self.btn_add_rule, 0, wx.ALL, 8)

        page.SetSizer(sizer)
        return page

    # ------------------------------------------------------------------
    def _add_rule_row(self, rule: ReasonRule | None = None) -> None:
        row_sizer = wx.BoxSizer(wx.HORIZONTAL)
        choice = wx.Choice(self.rules_host, choices=self.reasons)
        choice.SetMinSize((230, -1))
        if self.reasons:
            if rule is not None and rule.reason in self.reasons:
                choice.SetSelection(self.reasons.index(rule.reason))
            else:
                choice.SetSelection(0)
        min_ctrl = wx.TextCtrl(self.rules_host, size=(110, -1))
        max_ctrl = wx.TextCtrl(self.rules_host, size=(110, -1))
        if rule is not None:
            if rule.min_amount is not None:
                min_ctrl.SetValue(f"{rule.min_amount:g}")
            if rule.max_amount is not None:
                max_ctrl.SetValue(f"{rule.max_amount:g}")
        btn_remove = wx.Button(self.rules_host, label="Remove")

        row_sizer.Add(choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        row_sizer.Add(min_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        row_sizer.Add(max_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        row_sizer.Add(btn_remove, 0, wx.ALIGN_CENTER_VERTICAL)

        row = {
            "sizer": row_sizer,
            "choice": choice,
            "min": min_ctrl,
            "max": max_ctrl,
            "remove": btn_remove,
        }
        self._rule_rows.append(row)
        self.rules_explicit_sizer.Add(row_sizer, 0, wx.EXPAND | wx.BOTTOM, 6)
        btn_remove.Bind(wx.EVT_BUTTON, lambda e, r=row: self._remove_rule_row(r))
        self.rules_host.Layout()
        self.rules_host.SetupScrolling(scroll_x=False, scroll_y=True)
        self.Layout()

    def _remove_rule_row(self, row: dict) -> None:
        if row not in self._rule_rows:
            return
        self._rule_rows.remove(row)
        self.rules_explicit_sizer.Remove(row["sizer"])
        row["sizer"].Clear(delete_windows=True)
        self.rules_host.Layout()
        self.rules_host.SetupScrolling(scroll_x=False, scroll_y=True)
        self.Layout()

    def _on_add_rule(self, event: wx.CommandEvent) -> None:
        self._add_rule_row()

    # ------------------------------------------------------------------
    def _on_random_mode_changed(self, event: wx.CommandEvent) -> None:
        self._update_random_controls()

    def _update_random_controls(self) -> None:
        subset = self.rb_random_subset.GetValue()
        self.subset_count_ctrl.Enable(subset)
        self.subset_percent_ctrl.Enable(subset)

    def _parse_rules(self) -> list[ReasonRule]:
        parsed: list[ReasonRule] = []
        for index, row in enumerate(self._rule_rows, start=1):
            selection = row["choice"].GetSelection()
            reason = self.reasons[selection].strip() if 0 <= selection < len(self.reasons) else ""
            if not reason:
                raise ValueError(f"Rule {index}: choose a reason.")
            try:
                min_amount = _parse_optional_float(row["min"])
                max_amount = _parse_optional_float(row["max"])
            except ValueError:
                raise ValueError(f"Rule {index}: amount values must be numbers.")
            rule = ReasonRule(reason=reason, min_amount=min_amount, max_amount=max_amount)
            if min_amount is not None and min_amount < 0:
                raise ValueError(f"Rule {index}: minimum amount cannot be negative.")
            if max_amount is not None and max_amount < 0:
                raise ValueError(f"Rule {index}: maximum amount cannot be negative.")
            if min_amount is not None and max_amount is not None and min_amount > max_amount:
                raise ValueError(f"Rule {index}: minimum amount cannot be greater than maximum.")
            if not rule.is_valid():
                raise ValueError(f"Rule {index}: invalid rule.")
            parsed.append(rule)
        if not parsed:
            raise ValueError("Add at least one reason rule.")
        return parsed

    def _on_ok(self, event: wx.CommandEvent) -> None:
        if self.notebook.GetSelection() == 1:
            try:
                rules = self._parse_rules()
            except ValueError as exc:
                wx.MessageBox(str(exc), "Invalid Rule", wx.OK | wx.ICON_WARNING, parent=self)
                return
            self.mode = self.MODE_RULES
            self.rules = rules
            self.count = None
            self.percent = None
            self.EndModal(wx.ID_OK)
            return

        if self.rb_random_subset.GetValue():
            try:
                count = _parse_optional_float(self.subset_count_ctrl)
                percent = _parse_optional_float(self.subset_percent_ctrl)
            except ValueError:
                wx.MessageBox("Enter valid numbers only.", "Invalid Input", wx.OK | wx.ICON_WARNING, parent=self)
                return
            if count is None and percent is None:
                wx.MessageBox(
                    "Enter a number of bills or a bill percentage.",
                    "Invalid Input",
                    wx.OK | wx.ICON_WARNING,
                    parent=self,
                )
                return
            if count is not None and percent is not None:
                wx.MessageBox(
                    "Choose either a number of bills or a bill percentage, not both.",
                    "Invalid Input",
                    wx.OK | wx.ICON_WARNING,
                    parent=self,
                )
                return
            if percent is not None and (percent < 0 or percent > 100):
                wx.MessageBox("Bill percentage must be between 0 and 100.", "Invalid Input", wx.OK | wx.ICON_WARNING, parent=self)
                return
            if count is not None and count < 0:
                wx.MessageBox("Number of bills cannot be negative.", "Invalid Input", wx.OK | wx.ICON_WARNING, parent=self)
                return
            self.mode = self.MODE_RANDOM_SUBSET
            self.count = int(count) if count is not None else None
            self.percent = percent
        elif self.rb_random_one.GetValue():
            self.mode = self.MODE_RANDOM_ONE
            self.count = None
            self.percent = None
        else:
            self.mode = self.MODE_RANDOM_ALL
            self.count = None
            self.percent = None
        self.rules = []
        self.EndModal(wx.ID_OK)

    # ------------------------------------------------------------------
    def get_mode(self) -> str:
        return self.mode

    def get_count(self) -> int | None:
        return self.count

    def get_percent(self) -> float | None:
        return self.percent

    def get_rules(self) -> list[ReasonRule]:
        return list(self.rules)
