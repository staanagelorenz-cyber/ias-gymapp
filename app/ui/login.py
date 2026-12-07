"""Sign-in screen."""

from collections.abc import Callable
import math
import time

import flet as ft

from app.ui.common import GENERIC_ERROR


MAX_WINDOW_FAILURES = 5
PAUSE_SECONDS = 15 * 60


def login_view(svc: object, on_success: Callable[[str], None], notice: str = "") -> ft.Control:
    """Sign in with generic backend failures and per-window cooldown feedback."""
    username = ft.TextField(label="Username", autofocus=True)
    password = ft.TextField(label="Password", password=True, can_reveal_password=True)
    message = ft.Text(notice, color=ft.Colors.AMBER)
    status = ft.Text("Five failed attempts can lock an account for 15 minutes.", color=ft.Colors.GREY_400, size=12)
    failures: dict[str, int] = {}
    paused_until: dict[str, float] = {}

    def account_key() -> str:
        return (username.value or "").strip().casefold()

    def refresh_status() -> bool:
        """Show attempts made here; never reveal whether the username exists."""
        key = account_key()
        remaining = paused_until.get(key, 0) - time.monotonic()
        if remaining > 0:
            minutes = max(1, math.ceil(remaining / 60))
            unit = "minute" if minutes == 1 else "minutes"
            status.value = f"Sign-in temporarily locked in this window. Try again in about {minutes} {unit}."
            status.color = ft.Colors.AMBER
            paused = True
        else:
            if key in paused_until:
                paused_until.pop(key)
                failures.pop(key, None)
            count = failures.get(key, 0)
            status.value = (
                f"{count} failed {'attempt' if count == 1 else 'attempts'} in this window. Earlier attempts may still count."
                if count else "Five failed attempts can lock an account for 15 minutes."
            )
            status.color = ft.Colors.GREY_400
            paused = False
        status.update()
        return paused

    def submit(e=None):
        """Pause repeated attempts here without changing the backend's generic error."""
        key = account_key()
        if refresh_status():
            message.value = "Sign-in is temporarily locked. Try again later."
            password.value = ""
            message.update()
            password.update()
            return
        try:
            token = svc.login((username.value or "").strip(), password.value or "")
        except svc.AuthError as err:
            message.value = str(err)
            failures[key] = failures.get(key, 0) + 1
            if failures[key] >= MAX_WINDOW_FAILURES:
                paused_until[key] = time.monotonic() + PAUSE_SECONDS
        except Exception:  # never show internals on the sign-in screen
            message.value = GENERIC_ERROR
        else:
            on_success(token)
            return
        password.value = ""  # don't leave a wrong password sitting in the box
        refresh_status()
        message.update()
        password.update()

    username.on_change = lambda e: refresh_status()
    password.on_submit = submit
    return ft.Container(
        ft.Column(
            [
                ft.Text("AWXCEND Gym Access", size=26, weight=ft.FontWeight.BOLD),
                ft.Text(
                    "Sign in with the account your administrator gave you.",
                    color=ft.Colors.GREY_400,
                ),
                username,
                password,
                message,
                status,
                ft.FilledButton("Sign in", on_click=submit, width=320),
            ],
            spacing=14,
            width=320,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        alignment=ft.Alignment.CENTER,
        expand=True,
    )
