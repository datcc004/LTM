"""Apple macOS Human Interface Guidelines (HIG) theme & components cho Tkinter."""
from __future__ import annotations

import ctypes
import tkinter as tk
from tkinter import ttk
from typing import Callable

# Apple macOS Light Mode Color Tokens
APPLE = {
    "bg": "#F5F5F7",             # Window background
    "surface": "#FFFFFF",        # Card / surface
    "surface_alt": "#FAFAFC",    # Striped table row
    "sidebar": "#ECECEE",        # macOS sidebar rail
    "border": "#E5E5EA",         # Hairline separator
    "border_strong": "#D1D1D6",  # Input border
    "text": "#1D1D1F",           # Primary label
    "text_secondary": "#6E6E73", # Secondary label
    "text_muted": "#86868B",     # Tertiary / caption
    "blue": "#007AFF",           # Primary accent
    "blue_hover": "#0066D6",
    "blue_soft": "#E8F2FF",
    "green": "#34C759",
    "green_soft": "#E8F8ED",
    "green_text": "#1B7A34",
    "orange": "#FF9500",
    "orange_soft": "#FFF4E5",
    "orange_text": "#A65B00",
    "red": "#FF3B30",
    "red_hover": "#E03126",
    "red_soft": "#FFEBEA",
    "red_text": "#C62828",
    "console_bg": "#1C1C1E",     # macOS Terminal / Console dark card
    "console_fg": "#F2F2F7",
}

FONT_FAMILY = "Segoe UI"


def enable_hidpi() -> None:
    """Bật High-DPI trên Windows để chữ và khung Tkinter sắc nét."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass


def apply_apple_theme(root: tk.Tk) -> ttk.Style:
    """Áp dụng cấu hình màu sắc & ttk.Style chuẩn Apple cho cửa sổ gốc."""
    enable_hidpi()
    root.configure(bg=APPLE["bg"])

    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(".", background=APPLE["bg"], foreground=APPLE["text"], font=(FONT_FAMILY, 10))
    style.configure("TFrame", background=APPLE["bg"])
    style.configure("Card.TFrame", background=APPLE["surface"])
    style.configure("TLabel", background=APPLE["bg"], foreground=APPLE["text"], font=(FONT_FAMILY, 10))
    style.configure("Card.TLabel", background=APPLE["surface"], foreground=APPLE["text"], font=(FONT_FAMILY, 10))
    style.configure("Muted.TLabel", background=APPLE["surface"], foreground=APPLE["text_secondary"], font=(FONT_FAMILY, 9))

    # Apple-style Treeview
    style.configure(
        "Apple.Treeview",
        background=APPLE["surface"],
        foreground=APPLE["text"],
        fieldbackground=APPLE["surface"],
        borderwidth=0,
        relief="flat",
        rowheight=34,
        font=(FONT_FAMILY, 10),
    )
    style.configure(
        "Apple.Treeview.Heading",
        background=APPLE["bg"],
        foreground=APPLE["text_secondary"],
        borderwidth=0,
        relief="flat",
        padding=(10, 8),
        font=(FONT_FAMILY, 9, "bold"),
    )
    style.map(
        "Apple.Treeview",
        background=[("selected", APPLE["blue_soft"])],
        foreground=[("selected", APPLE["blue"])],
    )
    style.map("Apple.Treeview.Heading", background=[("active", APPLE["border"])])

    # Apple-style Combobox
    style.configure(
        "Apple.TCombobox",
        fieldbackground=APPLE["surface"],
        background=APPLE["surface"],
        foreground=APPLE["text"],
        bordercolor=APPLE["border_strong"],
        lightcolor=APPLE["border_strong"],
        darkcolor=APPLE["border_strong"],
        padding=6,
    )
    return style


def _round_rect_points(x1: int, y1: int, x2: int, y2: int, r: int) -> list[int]:
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


class AppleButton(tk.Canvas):
    """Nút bấm bo tròn phong cách Apple macOS."""

    VARIANTS = {
        "primary": (APPLE["blue"], APPLE["blue_hover"], "#FFFFFF", APPLE["blue"]),
        "secondary": ("#E5E5EA", "#D8D8DF", APPLE["text"], "#D1D1D6"),
        "danger": (APPLE["red_soft"], "#FFD8D6", APPLE["red_text"], "#FFBDB9"),
        "success": (APPLE["green"], "#2AB34E", "#FFFFFF", APPLE["green"]),
        "ghost": (APPLE["surface"], APPLE["bg"], APPLE["blue"], APPLE["border"]),
    }

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], None] | None = None,
        variant: str = "primary",
        width: int = 140,
        height: int = 36,
        radius: int = 10,
        font_size: int = 10,
    ) -> None:
        bg_parent = parent.cget("bg") if "bg" in parent.keys() else APPLE["surface"]
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=bg_parent,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.command = command
        self._bg_norm, self._bg_hover, self._fg, self._outline = self.VARIANTS.get(
            variant, self.VARIANTS["primary"]
        )
        self._btn_w = width
        self._btn_h = height
        self._btn_r = radius
        self._text = text
        self._font = (FONT_FAMILY, font_size, "bold")
        self._rect_id = self.create_polygon(
            *_round_rect_points(1, 1, width - 1, height - 1, radius),
            smooth=True,
            fill=self._bg_norm,
            outline=self._outline,
            width=1,
        )
        self._text_id = self.create_text(
            width // 2,
            height // 2,
            text=text,
            fill=self._fg,
            font=self._font,
        )
        self.bind("<Enter>", lambda _e: self.itemconfigure(self._rect_id, fill=self._bg_hover))
        self.bind("<Leave>", lambda _e: self.itemconfigure(self._rect_id, fill=self._bg_norm))
        self.bind("<Button-1>", self._on_click)

    def _on_click(self, _event: tk.Event) -> None:
        if self.command:
            self.command()

    def set_text(self, text: str) -> None:
        self.itemconfigure(self._text_id, text=text)


class AppleCard(tk.Frame):
    """Thẻ nội dung nền trắng có viền hairline #E5E5EA chuẩn Apple."""

    def __init__(self, parent: tk.Misc, padding: int = 16, **kwargs) -> None:
        super().__init__(
            parent,
            bg=APPLE["surface"],
            highlightbackground=APPLE["border"],
            highlightthickness=1,
            bd=0,
            padx=padding,
            pady=padding,
            **kwargs,
        )


class AppleEntry(tk.Frame):
    """Ô nhập liệu viền mảnh chuyển xanh #007AFF khi focus."""

    def __init__(
        self,
        parent: tk.Misc,
        textvariable: tk.StringVar,
        show: str = "",
        width: int = 24,
        font_size: int = 10,
    ) -> None:
        super().__init__(
            parent,
            bg=APPLE["surface"],
            highlightbackground=APPLE["border_strong"],
            highlightthickness=1,
            bd=0,
            padx=10,
            pady=6,
        )
        self.entry = tk.Entry(
            self,
            textvariable=textvariable,
            show=show,
            width=width,
            bg=APPLE["surface"],
            fg=APPLE["text"],
            insertbackground=APPLE["blue"],
            relief="flat",
            bd=0,
            font=(FONT_FAMILY, font_size),
        )
        self.entry.pack(fill="x", expand=True)
        self.entry.bind("<FocusIn>", lambda _e: self.configure(highlightbackground=APPLE["blue"], highlightthickness=2))
        self.entry.bind("<FocusOut>", lambda _e: self.configure(highlightbackground=APPLE["border_strong"], highlightthickness=1))


class StatusPill(tk.Label):
    """Nhãn trạng thái dạng viên thuốc (pill badge)."""

    TONES = {
        "green": (APPLE["green_soft"], APPLE["green_text"]),
        "blue": (APPLE["blue_soft"], APPLE["blue"]),
        "orange": (APPLE["orange_soft"], APPLE["orange_text"]),
        "red": (APPLE["red_soft"], APPLE["red_text"]),
        "gray": (APPLE["sidebar"], APPLE["text_secondary"]),
    }

    def __init__(self, parent: tk.Misc, text: str = "", tone: str = "green", textvariable: tk.StringVar | None = None) -> None:
        bg, fg = self.TONES.get(tone, self.TONES["gray"])
        super().__init__(
            parent,
            text=text,
            textvariable=textvariable,
            bg=bg,
            fg=fg,
            font=(FONT_FAMILY, 9, "bold"),
            padx=10,
            pady=4,
        )

    def set_tone(self, tone: str) -> None:
        bg, fg = self.TONES.get(tone, self.TONES["gray"])
        self.configure(bg=bg, fg=fg)
