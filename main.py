"""
Clock app with multiple deadline countdowns.
Press [a] to add a countdown.
"""

from datetime import datetime
from typing import Optional

from textual.app import App, ComposeResult
from textual.widgets import Digits, ProgressBar, Label, Input, Button, Static
from textual.containers import Center, Middle, Vertical, Horizontal
from textual.timer import Timer
from textual.color import Gradient
from textual.screen import ModalScreen
from textual import on


# -------------------- Modal dialog --------------------

class DeadlineDialog(ModalScreen[tuple[str, datetime] | None]):
    """Modal that returns (label, deadline) or None if cancelled."""

    DEFAULT_CSS = """
    DeadlineDialog { align: center middle; }
    #card { width: 60; padding: 2; border: tall $accent; background: $panel; }
    .row { width: 100%; padding: 0 1; }
    .prompt { width: 100%; padding-bottom: 1; }
    Input { width: 100%; }
    .buttons { width: 100%; align-horizontal: right; padding-top: 1; }
    .error { color: $error; min-height: 1; padding-top: 1; }
    """

    def compose(self) -> ComposeResult:
        with Vertical(id="card"):
            yield Static("New Countdown", classes="prompt")
            yield Label("Label", classes="row")
            self.label_input = Input(placeholder="e.g., Project demo")
            yield self.label_input

            yield Label("Deadline (YYYY-MM-DD HH:MM[:SS])", classes="row")
            self.dt_input = Input(placeholder="e.g., 2025-12-31 23:59")
            yield self.dt_input

            self.error_label = Label("", classes="error")
            yield self.error_label

            with Horizontal(classes="buttons"):
                yield Button("Cancel", id="cancel")
                yield Button("OK", id="ok", variant="primary")

    def on_mount(self) -> None:
        self.label_input.focus()

    @on(Button.Pressed, "#cancel")
    def _cancel(self) -> None:
        self.dismiss(None)

    @on(Button.Pressed, "#ok")
    def _ok(self) -> None:
        label = self.label_input.value.strip()
        raw = self.dt_input.value.strip().replace("T", " ")

        fmt_candidates = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M")
        dt = None
        for fmt in fmt_candidates:
            try:
                dt = datetime.strptime(raw, fmt)
                break
            except ValueError:
                pass

        if not label:
            self.error_label.update("Please enter a label.")
            return
        if dt is None:
            self.error_label.update("Invalid date/time format.")
            return
        if dt <= datetime.now():
            self.error_label.update("Deadline must be in the future.")
            return

        self.dismiss((label, dt))


# -------------------- Countdown row widget --------------------

class CountdownRow(Vertical):
    """A single countdown row with its own timer and progress bar."""

    DEFAULT_CSS = """
    CountdownRow {
        padding: 1;
        border: round $primary;
        background: $panel 10%;
        width: 80;
    }
    .topline {
        width: 100%;
        align: left middle;
        padding-bottom: 1;
    }
    .label   { text-style: bold; }
    .when    { color: $text-muted; padding-left: 2; }
    .remain  { padding-left: 2; }
    ProgressBar { width: 100%; }
    """

    def __init__(self, label: str, deadline: datetime) -> None:
        super().__init__()
        self.label_text = label
        self.deadline = deadline
        self._timer: Optional[Timer] = None
        self._start: Optional[datetime] = None
        self.expired: bool = False


    def compose(self) -> ComposeResult:

        gradient = Gradient.from_colors(
            "#881177",
            "#aa3355",
            "#cc6666",
            "#ee9944",
            "#eedd00",
            "#99dd55",
            "#44dd88",
            "#22ccbb",
            "#00bbcc",
            "#0099cc",
            "#3366bb",
            "#663399",
        )

        with Horizontal(classes="topline"):
            self.label_widget = Label(self.label_text, classes="label")
            yield self.label_widget
            self.when_widget = Label(f"ends {self.deadline:%Y-%m-%d %H:%M:%S}", classes="when")
            yield self.when_widget
            self.remain_widget = Label("", classes="remain")
            yield self.remain_widget
        self.bar = ProgressBar(total=1000, gradient=gradient, show_eta=False)  # start full; count down
        yield self.bar

    def on_mount(self) -> None:
        self._start = datetime.now()
        # Update 10x/second
        self._timer = self.set_interval(0.1, self._tick)

    def _tick(self) -> None:
        assert self._start is not None
        now = datetime.now()
        total = (self.deadline - self._start).total_seconds()
        remaining = (self.deadline - now).total_seconds()

        if total <= 0:
            # Edge case: if someone passed "now", just expire immediately.
            self.bar.update(progress=0)
            self.remain_widget.update("expired")
            if self._timer:
                self._timer.pause()
            return

        # Update progress (downwards)
        frac = max(min(remaining / total, 1.0), 0.0)
        self.bar.update(progress=int(frac * self.bar.total))

        # Human-friendly remaining text
        if remaining <= 0:
            self.remain_widget.update("expired")
            self.expired = True
            if self._timer:
                self._timer.pause()
            return
        else:
            self.remain_widget.update(format_remaining(remaining))


def format_remaining(seconds: float) -> str:
    s = int(max(0, seconds))
    mm, ss = divmod(s, 60)
    hh, mm = divmod(mm, 60)
    dd, hh = divmod(hh, 24)
    if dd:
        return f"{dd}d {hh:02d}:{mm:02d}:{ss:02d} remaining"
    if hh:
        return f"{hh}:{mm:02d}:{ss:02d} remaining"
    return f"{mm:02d}:{ss:02d} remaining"


# -------------------- Main App --------------------

class ClockApp(App):
    """A clock with multiple countdowns."""
    BINDINGS = [
            ("a", "add_deadline", "Add countdown"),
            ("d", "delete_expired", "Delete expired"),
    ]

    CSS = """
    Screen { align: center middle; }
    Digits { width: auto; }
    #list { width: auto; padding-top: 1; content-align: center middle; }
    #hint { padding-top: 1; color: $text-muted; }
    """

    def compose(self) -> ComposeResult:
        with Center():
            with Middle():
                yield Digits("")
                self.list_container = Vertical(id="list")
                yield self.list_container

    def on_ready(self) -> None:
        # Update the clock at 1 Hz
        self.set_interval(1, self.update_clock)
        self.update_clock()

    def update_clock(self) -> None:
        self.query_one(Digits).update(f"{datetime.now().time():%H:%M}")

    # ---------- Add multiple countdowns ----------
    def action_add_deadline(self) -> None:
        self.push_screen(DeadlineDialog(), self._on_new_countdown)            

    def action_delete_expired(self) -> None:
        # Collect then remove to avoid mutating during iteration
        expired_rows = [row for row in self.query(CountdownRow) if row.expired]
        for row in expired_rows:
            row.remove()

    def _on_new_countdown(self, result: tuple[str, datetime] | None) -> None:
        if result is None:
            return
        label, dt = result
        self.list_container.mount(CountdownRow(label, dt))


if __name__ == "__main__":
    ClockApp().run()

