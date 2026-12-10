"""Settings for Urdu name translation (offline or user supplied online API)."""

from __future__ import annotations

import threading
import urllib.parse

import wx

from core.urdu_translator import (
    GOOGLE_FREE_JSON_PATH,
    GOOGLE_FREE_URL,
    TranslationSettings,
    make_translator,
)


class TranslationSettingsDialog(wx.Dialog):
    def __init__(self, parent: wx.Window, settings: TranslationSettings):
        super().__init__(
            parent,
            title="Urdu Translation Settings",
            size=(820, 620),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self._settings = settings

        panel = wx.Panel(self)
        root = wx.BoxSizer(wx.VERTICAL)

        warning = wx.StaticText(
            panel,
            label=(
                "⚠ Machine translation can be wrong. Always review the Urdu names.\n"
                "Online mode sends the names to the URL you configure - only use an API you trust."
            ),
        )
        warning.SetForegroundColour(wx.Colour(176, 42, 55))
        root.Add(warning, 0, wx.ALL, 10)

        mode_box = wx.StaticBox(panel, label="Translation mode")
        mode_sizer = wx.StaticBoxSizer(mode_box, wx.VERTICAL)
        self.mode_radio = wx.RadioBox(
            mode_box,
            choices=["Offline (built-in dictionary)", "Online API"],
            majorDimension=2,
            style=wx.RA_SPECIFY_COLS,
        )
        self.mode_radio.SetSelection(1 if settings.mode == "online" else 0)
        mode_sizer.Add(self.mode_radio, 0, wx.ALL, 8)
        root.Add(mode_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        api_box = wx.StaticBox(panel, label="Online API (optional)")
        api_sizer = wx.StaticBoxSizer(api_box, wx.VERTICAL)

        url_row = wx.BoxSizer(wx.HORIZONTAL)
        url_row.Add(wx.StaticText(api_box, label="URL template:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.url_ctrl = wx.TextCtrl(api_box, value=settings.url_template)
        url_row.Add(self.url_ctrl, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.btn_preset = wx.Button(api_box, label="Google Free Preset")
        url_row.Add(self.btn_preset, 0, wx.ALIGN_CENTER_VERTICAL)
        api_sizer.Add(url_row, 0, wx.EXPAND | wx.ALL, 6)

        path_row = wx.BoxSizer(wx.HORIZONTAL)
        path_row.Add(wx.StaticText(api_box, label="JSON response path:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.path_ctrl = wx.TextCtrl(api_box, value=settings.json_path)
        path_row.Add(self.path_ctrl, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
        path_row.Add(wx.StaticText(api_box, label="API key (optional):"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.api_key_ctrl = wx.TextCtrl(api_box, value=settings.api_key, style=wx.TE_PASSWORD)
        path_row.Add(self.api_key_ctrl, 0, wx.ALIGN_CENTER_VERTICAL)
        api_sizer.Add(path_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        help_text = wx.StaticText(
            api_box,
            label=(
                "Use {text} where the name should go and {api_key} for the key, e.g.\n"
                "https://example.com/translate?key={api_key}&q={text}\n"
                "Leave the JSON path empty if the API returns plain text. For nested JSON use dots, e.g. 0.0.0"
            ),
        )
        api_sizer.Add(help_text, 0, wx.ALL, 6)

        test_row = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_test = wx.Button(api_box, label="🧪 Test with 'Muhammad Ali'")
        test_row.Add(self.btn_test, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)
        self.test_result = wx.StaticText(api_box, label="")
        test_row.Add(self.test_result, 1, wx.ALIGN_CENTER_VERTICAL)
        api_sizer.Add(test_row, 0, wx.EXPAND | wx.ALL, 6)
        root.Add(api_sizer, 0, wx.EXPAND | wx.ALL, 8)

        panel.SetSizer(root)

        buttons = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        outer.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(outer)
        self.CentreOnParent()

        self.mode_radio.Bind(wx.EVT_RADIOBOX, lambda e: self._sync_enabled())
        self.btn_preset.Bind(wx.EVT_BUTTON, self._on_preset)
        self.btn_test.Bind(wx.EVT_BUTTON, self._on_test)
        ok_button = self.FindWindowById(wx.ID_OK)
        if ok_button:
            ok_button.Bind(wx.EVT_BUTTON, self._on_ok)

        self._sync_enabled()

    # ------------------------------------------------------------------
    def _sync_enabled(self) -> None:
        online = self.mode_radio.GetSelection() == 1
        for control in (self.url_ctrl, self.path_ctrl, self.api_key_ctrl, self.btn_preset, self.btn_test):
            control.Enable(online)

    def _on_preset(self, event: wx.CommandEvent) -> None:
        self.url_ctrl.SetValue(GOOGLE_FREE_URL)
        self.path_ctrl.SetValue(GOOGLE_FREE_JSON_PATH)
        self.test_result.SetLabel("")

    def _build_settings(self) -> TranslationSettings:
        return TranslationSettings(
            mode="online" if self.mode_radio.GetSelection() == 1 else "local",
            url_template=self.url_ctrl.GetValue().strip(),
            json_path=self.path_ctrl.GetValue().strip(),
            api_key=self.api_key_ctrl.GetValue().strip(),
        )

    def _on_test(self, event: wx.CommandEvent) -> None:
        settings = self._build_settings()
        if settings.mode == "online" and "{text}" not in settings.url_template:
            self.test_result.SetLabel("URL template must contain {text}.")
            return
        self.btn_test.Enable(False)
        self.test_result.SetLabel("Testing...")

        def worker() -> None:
            try:
                result = make_translator(settings).translate("Muhammad Ali")
                error = None
            except Exception as exc:
                result = ""
                error = exc
            wx.CallAfter(finish, result, error)

        def finish(result: str, error: Exception | None) -> None:
            try:
                self.btn_test.Enable(True)
                if error is not None:
                    self.test_result.SetLabel(f"Error: {error}")
                else:
                    self.test_result.SetLabel(f"Result: {result}")
            except RuntimeError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_ok(self, event: wx.CommandEvent) -> None:
        settings = self._build_settings()
        if settings.mode == "online" and "{text}" not in settings.url_template:
            wx.MessageBox(
                "The online URL template must contain {text}.",
                "Invalid URL",
                wx.OK | wx.ICON_WARNING,
                parent=self,
            )
            return
        self._settings = settings
        self.EndModal(wx.ID_OK)

    def get_settings(self) -> TranslationSettings:
        return self._settings

    def api_host(self) -> str:
        try:
            return urllib.parse.urlparse(self._settings.url_template).netloc or self._settings.url_template
        except Exception:
            return self._settings.url_template
