"""
The archive view's form dialogs - create a chronicle, edit its metadata, and configure a
transcript import.
"""

import flet as ft

from chronicler.core.models import Chronicle
from chronicler.core.processing.importers import DEFAULT_PATTERN
from chronicler.desktop.imports import TranscriptImportOptions
from chronicler.desktop.widgets import add_once, remove_exact
from chronicler.i18n import t


class OverlayForm:
    """Shared plumbing for a form dialog kept in `page.overlay`."""

    def __init__(self, dialog: ft.AlertDialog):
        self.dialog = dialog

    def attach(self, page: ft.Page) -> None:
        add_once(page.overlay, self.dialog)

    def detach(self, page: ft.Page) -> None:
        remove_exact(page.overlay, self.dialog)

    def open(self, page: ft.Page) -> None:
        self.dialog.open = True
        page.update()

    def close(self, page: ft.Page) -> None:
        self.dialog.open = False
        page.update()


class CreateChronicleForm(OverlayForm):
    def __init__(self, on_cancel, on_create):
        self.title_field = ft.TextField(label=t("forms.chronicle_title"))
        super().__init__(
            ft.AlertDialog(
                title=ft.Text(t("forms.create_title")),
                content=self.title_field,
                actions=[
                    ft.TextButton(t("common.cancel"), on_click=on_cancel),
                    ft.TextButton(t("forms.create"), on_click=on_create),
                ],
            )
        )

    @property
    def title(self) -> str | None:
        return self.title_field.value

    def clear(self) -> None:
        self.title_field.value = ""


class EditChronicleForm(OverlayForm):
    def __init__(self, on_cancel, on_save):
        self._filled = ("", "", "", "")
        self.title_field = ft.TextField(label=t("forms.title"))
        self.description_field = ft.TextField(label=t("forms.description"), multiline=True)
        self.kind_field = ft.TextField(label=t("forms.kind"), hint_text=t("forms.kind_hint"))
        self.duration_field = ft.TextField(
            label=t("forms.duration"), hint_text=t("forms.duration_hint")
        )
        super().__init__(
            ft.AlertDialog(
                title=ft.Text(t("forms.edit_title")),
                content=ft.Column(
                    [
                        self.title_field,
                        self.description_field,
                        self.kind_field,
                        self.duration_field,
                    ],
                    tight=True,
                ),
                actions=[
                    ft.TextButton(t("common.cancel"), on_click=on_cancel),
                    ft.TextButton(t("common.save"), on_click=on_save),
                ],
            )
        )

    def fill_from(self, chronicle: Chronicle) -> None:
        self._filled = (
            chronicle.title,
            chronicle.description or "",
            "" if chronicle.kind == "Unknown" else chronicle.kind,
            chronicle.duration or "",
        )
        self.title_field.value = chronicle.title
        self.description_field.value = chronicle.description or ""
        self.kind_field.value = "" if chronicle.kind == "Unknown" else chronicle.kind
        self.duration_field.value = chronicle.duration or ""

    def changes(self) -> dict[str, str]:
        """
        The fields the user changed since the form was filled, by `edit_chronicle`'s
        argument names. A field left alone is not sent, so a duration a task computed while
        the dialog was open is not written over; a field cleared by hand is sent as "".
        """
        shown = (
            self.title_field.value or "",
            self.description_field.value or "",
            self.kind_field.value or "",
            self.duration_field.value or "",
        )
        names = ("title", "description", "kind", "duration")
        return {
            name: value
            for name, value, before in zip(names, shown, self._filled, strict=True)
            if value != before
        }


class TranscriptImportForm(OverlayForm):
    def __init__(self, on_cancel, on_import):
        self.regex_field = ft.TextField(
            label=t("forms.regex"),
            value=DEFAULT_PATTERN,
            hint_text=t("forms.regex_hint"),
        )
        self.speaker_group_field = ft.TextField(label=t("forms.speaker_group"), value="1")
        self.text_group_field = ft.TextField(label=t("forms.text_group"), value="2")
        self.timestamp_group_field = ft.TextField(
            label=t("forms.timestamp_group"),
            hint_text=t("forms.timestamp_group_hint"),
        )
        super().__init__(
            ft.AlertDialog(
                title=ft.Text(t("actions.import_transcript")),
                content=ft.Column(
                    [
                        self.regex_field,
                        self.speaker_group_field,
                        self.text_group_field,
                        self.timestamp_group_field,
                    ],
                    tight=True,
                ),
                actions=[
                    ft.TextButton(t("common.cancel"), on_click=on_cancel),
                    ft.TextButton(t("forms.select_and_import"), on_click=on_import),
                ],
            )
        )

    def options(self) -> TranscriptImportOptions:
        """The fields as the coordinator wants them."""
        timestamp_value = (self.timestamp_group_field.value or "").strip()
        return TranscriptImportOptions(
            regex=self.regex_field.value,
            speaker_group=int(self.speaker_group_field.value or 1),
            text_group=int(self.text_group_field.value or 2),
            timestamp_group=int(timestamp_value) if timestamp_value else None,
        )
