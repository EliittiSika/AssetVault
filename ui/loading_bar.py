import time
import customtkinter as ctk


def format_elapsed(seconds: float) -> str:
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    return f"{mins:02d}:{secs:02d}"


class LoadingStatusBar(ctk.CTkFrame):
    """Uudelleenkäytettävä lataus- ja tilapalkki eri näkymille."""

    def __init__(self, parent, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(0, weight=1)

        self._active = False
        self._start_ts = 0.0
        self._base_text = "Idle"
        self._timer_id: str | None = None

        self.bar = ctk.CTkProgressBar(self, height=8)
        self.bar.grid(row=0, column=0, sticky="ew")
        self.bar.set(0.0)

        self.label = ctk.CTkLabel(
            self,
            text="Idle",
            font=("Consolas", 11),
            anchor="w",
        )
        self.label.grid(row=1, column=0, sticky="ew", pady=(2, 0))

    def start(self, text: str = "Loading...", progress: float = 0.05) -> None:
        self._active = True
        self._start_ts = time.monotonic()
        self._base_text = text
        self.bar.set(max(0.0, min(1.0, progress)))
        self._refresh_label()
        if self._timer_id is None:
            self._timer_id = self.after(500, self._tick)

    def update_progress(self, text: str, progress: float) -> None:
        self._base_text = text
        self.bar.set(max(0.0, min(1.0, progress)))
        self._refresh_label()

    def finish(self, text: str = "Ready", progress: float = 1.0) -> None:
        self._active = False
        if self._timer_id is not None:
            self.after_cancel(self._timer_id)
            self._timer_id = None
        self._base_text = text
        self.bar.set(max(0.0, min(1.0, progress)))
        self.label.configure(text=text)

    def _refresh_label(self) -> None:
        if self._active:
            elapsed = format_elapsed(time.monotonic() - self._start_ts)
            self.label.configure(text=f"{self._base_text} | Elapsed {elapsed}")
        else:
            self.label.configure(text=self._base_text)

    def _tick(self) -> None:
        if not self._active:
            self._timer_id = None
            return
        self._refresh_label()
        self._timer_id = self.after(500, self._tick)