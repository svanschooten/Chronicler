import flet as ft

# What Flet raises when a control is used before it is on a page, or after it left one:
# RuntimeError from `update()` and `.page`, AssertionError from older code paths. A view
# that repaints from a background task can always race its own unmount.
DETACHED = (RuntimeError, AssertionError)


def on_screen(control: ft.Control) -> bool:
    """Whether `control` is still on a page, for work that waited long enough to be left."""
    try:
        return control.page is not None
    except DETACHED:
        return False


def repaint(*controls: ft.Control) -> None:
    """Updates each control, skipping any that is not on a page."""
    for control in controls:
        try:
            control.update()
        except DETACHED:
            pass


# Flet controls are dataclasses that compare by value: two new FilePickers are `==`, and
# so are two dialogs built alike. `in` and `list.remove` would then mistake one view's
# control for another's, so registering in `page.services` or `page.overlay` goes by
# identity instead.


def add_once(controls: list, control: object) -> None:
    """Appends `control` unless this very object is already in `controls`."""
    if not any(item is control for item in controls):
        controls.append(control)


def remove_exact(controls: list, control: object) -> None:
    """Removes this very object from `controls`, leaving any equal one in place."""
    for index, item in enumerate(controls):
        if item is control:
            del controls[index]
            return


AMBER_BUTTON_PADDING = ft.Padding(left=16, top=8, right=16, bottom=8)


def amber_button(
    label: str,
    icon: ft.IconData,
    on_click=None,
    dropdown: bool = False,
) -> ft.Container:
    """
    A single styling source for every amber action button (New Chronicle, Import, Export,
    ...) so they render identically instead of each call site hand-rolling its own
    Container/Row and drifting apart.
    """
    row_controls: list[ft.Control] = [
        ft.Icon(icon, color=ft.Colors.BROWN_900),
        ft.Text(label, color=ft.Colors.BROWN_900, weight=ft.FontWeight.BOLD),
    ]
    if dropdown:
        row_controls += [
            ft.Container(width=1, height=16, bgcolor=ft.Colors.BROWN_900, opacity=0.4),
            ft.Icon(ft.Icons.EXPAND_MORE, color=ft.Colors.BROWN_900, size=18),
        ]

    return ft.Container(
        content=ft.Row(row_controls, alignment=ft.MainAxisAlignment.CENTER, spacing=8),
        bgcolor=ft.Colors.AMBER_700,
        padding=AMBER_BUTTON_PADDING,
        border_radius=8,
        on_click=on_click,
        ink=True,
    )


MENU_HEIGHT = 280


def searchable_dropdown(
    options: list[str],
    value: str | None = None,
    label: str | None = None,
    width: int | None = None,
    data: str | None = None,
    on_select=None,
) -> ft.Dropdown:
    """
    A dropdown for a list nobody wants to scroll: models, speakers, anything open-ended.

    Two things make one usable that a plain `ft.Dropdown` does not do on its own.

    `menu_height` is the important one. Without it the menu grows to fit every option, so
    a provider offering seventy models produces a menu taller than the window - covering
    the text field you would have typed a filter into, which leaves no way to narrow the
    list at all. Capped, the menu scrolls and the field stays visible.

    Emptying the field on focus is the other. It arrives holding the current selection, so
    typing inserts into the middle of that ("venice/llama-3b" + "qwen") and matches
    nothing. Clearing is done through `value`, not `text`: in Flet 0.86 `text` is reported
    by the client and writing it back changes nothing on screen, while `value` is the
    selection and does repaint the field. While the field is empty, the selection it held
    is shown as `hint_text`, so a click never makes the current choice look deleted.

    Leaving without choosing puts the selection back. Whether anything was typed is
    tracked from `on_text_change` since this focus, not read from `text`: `text` keeps
    whatever the client last reported, so a field typed into once and then cleared for
    filtering would still look typed into, and would stay blank.

    See docs/desktop.md.
    """
    remembered = value
    typed_since_focus = False

    def clear_for_typing(event):
        nonlocal remembered, typed_since_focus
        control = event.control
        remembered = control.value
        typed_since_focus = False
        control.hint_text = remembered
        control.value = None
        repaint(control)

    def note_typing(event):
        nonlocal typed_since_focus
        typed_since_focus = bool(_reported_text(event).strip())

    def restore_if_nothing_chosen(event):
        control = event.control
        control.hint_text = None
        if control.value is None and not typed_since_focus:
            control.value = remembered
            # Bookkeeping only: what the client last reported is not what it shows now,
            # and `chosen_value` must not read it as typed.
            control.text = None
        repaint(control)

    return ft.Dropdown(
        label=label,
        width=width,
        data=data,
        value=value,
        options=[ft.DropdownOption(key=option, text=option) for option in options],
        editable=True,
        enable_filter=True,
        menu_height=MENU_HEIGHT,
        on_select=on_select,
        on_focus=clear_for_typing,
        on_text_change=note_typing,
        on_blur=restore_if_nothing_chosen,
    )


def chosen_value(control: ft.Control) -> str:
    """
    What the user actually settled on, typed or picked.

    An editable Dropdown keeps the two apart: `text` tracks the field, `value` holds the
    option last *selected*. Reading `value` alone silently ignores a name typed over it,
    which is how a transcription could run as the wrong speaker. Reading `text` alone is
    no better: it is empty both before the client has reported anything and while the
    field is cleared for filtering, so an untouched field would read as blank.

    Typed text wins when there is any; otherwise the selection does. A plain TextField has
    `value` alone and no such split.
    """
    typed = (getattr(control, "text", None) or "").strip()
    if typed:
        return typed
    return (getattr(control, "value", None) or "").strip()


def _reported_text(event) -> str:
    """
    The text an `on_text_change` event reports: the event's data when it carries the text
    as a string, otherwise `text`, which the client patches before the event arrives.
    """
    data = getattr(event, "data", None)
    if isinstance(data, str):
        return data
    return getattr(event.control, "text", None) or ""
