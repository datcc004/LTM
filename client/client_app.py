"""KIDS PARK Attendance — Standalone Desktop Client (Apple macOS UI + Cam Laptop + TCP Socket).

Khởi chạy:
    python client/client_app.py
"""
from __future__ import annotations

import base64
import datetime
import os
import socket
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any, Callable

import cv2
from PIL import Image, ImageTk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common.apple_theme import (
    APPLE,
    FONT_FAMILY,
    AppleButton,
    AppleCard,
    AppleEntry,
    StatusPill,
    apply_apple_theme,
)
from common.net_protocol import recv_packet, send_packet

SHIFT_CODES = ("A", "C", "T", "AC", "AT", "OFF")
SHIFT_LEGEND = (
    "Quy ước mã ca:  A = Ca Sáng (08:00–17:00)  ·  C = Ca Chiều (13:00–22:00)  ·  "
    "T = Ca Tối (22:00–06:00)  ·  AC = Sáng + Chiều  ·  AT = Sáng + Tối  ·  OFF = Nghỉ"
)
DAYS = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASCADE_PATH = os.path.join(
    ROOT_DIR,
    "models",
    "haarcascade_frontalface_default.xml",
)


class SocketClient:
    """Quản lý kết nối TCP Socket tới Server."""

    def __init__(self) -> None:
        self.sock: socket.socket | None = None
        self.host = "127.0.0.1"
        self.port = 5000
        self._lock = threading.Lock()

    def connect(self, host: str, port: int) -> None:
        self.close()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(15.0)
        sock.connect((host, port))
        self.sock = sock
        self.host = host
        self.port = port

    def request(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.sock:
            raise ConnectionError("Chưa kết nối tới Server.")
        with self._lock:
            send_packet(self.sock, payload)
            resp, _ = recv_packet(self.sock)
            if resp is None:
                raise ConnectionError("Server đã đóng kết nối.")
            return resp

    def close(self) -> None:
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None


class ClientApp:
    """Ứng dụng Desktop Client phong cách Apple macOS cho Nhân viên và Quản lý."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("KIDS PARK · Attendance")
        self.root.geometry("1120x700")
        self.root.minsize(960, 620)
        apply_apple_theme(self.root)

        self.net = SocketClient()
        self.user: dict[str, Any] | None = None
        self.cap: cv2.VideoCapture | None = None
        self.cam_running = False
        self.last_frame = None
        self.cascade = cv2.CascadeClassifier(CASCADE_PATH)

        self._nav_items: dict[str, tk.Label] = {}
        self._pages: dict[str, tk.Frame] = {}
        self._active_page: str = ""
        self._hb_after_id: str | None = None

        self.container = tk.Frame(self.root, bg=APPLE["bg"])
        self.container.pack(fill="both", expand=True)
        self._show_login()

    def _safe_request(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        """Gửi gói tin qua socket và hiển thị thông báo thân thiện nếu mất kết nối."""
        try:
            return self.net.request(payload)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Lỗi kết nối Socket", str(exc))
            return None

    def _clear(self) -> None:
        if self._hb_after_id is not None:
            self.root.after_cancel(self._hb_after_id)
            self._hb_after_id = None
        self._stop_camera()
        self._nav_items.clear()
        self._pages.clear()
        self.root.unbind("<Return>")
        for w in self.container.winfo_children():
            w.destroy()

    # ---------------------------------------------------------
    # MÀN HÌNH ĐĂNG NHẬP PHONG CÁCH APPLE
    # ---------------------------------------------------------
    def _show_login(self) -> None:
        self._clear()

        card = AppleCard(self.container, padding=32)
        card.place(relx=0.5, rely=0.5, anchor="center")

        # Traffic-light dots (macOS window detail)
        dots = tk.Canvas(card, width=54, height=14, bg=APPLE["surface"], highlightthickness=0, bd=0)
        dots.pack(anchor="w", pady=(0, 14))
        for idx, color in enumerate(("#FF5F56", "#FFBD2E", "#27C93F")):
            x = idx * 18
            dots.create_oval(x, 1, x + 12, 13, fill=color, outline=color)

        tk.Label(
            card,
            text="KIDS PARK",
            bg=APPLE["surface"],
            fg=APPLE["text"],
            font=(FONT_FAMILY, 22, "bold"),
        ).pack(anchor="w")
        tk.Label(
            card,
            text="Đăng nhập qua TCP Socket (Standalone)",
            bg=APPLE["surface"],
            fg=APPLE["text_secondary"],
            font=(FONT_FAMILY, 10),
        ).pack(anchor="w", pady=(2, 20))

        self.ip_var = tk.StringVar(value=self.net.host)
        self.port_var = tk.StringVar(value=str(self.net.port))
        self.ma_nv_var = tk.StringVar(value="NV01")
        self.pass_var = tk.StringVar(value="123456")

        net_row = tk.Frame(card, bg=APPLE["surface"])
        net_row.pack(fill="x", pady=(0, 12))
        net_row.columnconfigure(0, weight=3)
        net_row.columnconfigure(1, weight=1)

        ip_col = tk.Frame(net_row, bg=APPLE["surface"])
        ip_col.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        tk.Label(ip_col, text="IP Server", bg=APPLE["surface"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 9, "bold")).pack(
            anchor="w", pady=(0, 4)
        )
        AppleEntry(ip_col, self.ip_var, width=20).pack(fill="x")

        port_col = tk.Frame(net_row, bg=APPLE["surface"])
        port_col.grid(row=0, column=1, sticky="ew")
        tk.Label(port_col, text="Port", bg=APPLE["surface"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 9, "bold")).pack(
            anchor="w", pady=(0, 4)
        )
        AppleEntry(port_col, self.port_var, width=8).pack(fill="x")

        for label, var, show in (
            ("Mã nhân viên", self.ma_nv_var, ""),
            ("Mật khẩu", self.pass_var, "•"),
        ):
            tk.Label(card, text=label, bg=APPLE["surface"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 9, "bold")).pack(
                anchor="w", pady=(0, 4)
            )
            AppleEntry(card, var, show=show, width=32).pack(fill="x", pady=(0, 12))

        AppleButton(
            card,
            "Kết nối & Đăng nhập",
            command=self._do_login,
            variant="primary",
            width=320,
            height=40,
            radius=10,
            font_size=10,
        ).pack(pady=(6, 14))

        tk.Label(
            card,
            text="Mẫu: Quản lý QL01 / 123456  ·  Nhân viên NV01 / 123456",
            bg=APPLE["surface"],
            fg=APPLE["text_muted"],
            font=(FONT_FAMILY, 9),
        ).pack()

        self.root.bind("<Return>", lambda _e: self._do_login())

    def _do_login(self) -> None:
        host = self.ip_var.get().strip()
        try:
            port = int(self.port_var.get().strip())
        except ValueError:
            messagebox.showerror("Lỗi", "Port phải là số nguyên.")
            return

        try:
            self.net.connect(host, port)
            resp = self.net.request({
                "action": "LOGIN",
                "ma_nv": self.ma_nv_var.get().strip(),
                "mat_khau": self.pass_var.get(),
            })
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Lỗi kết nối Socket", str(exc))
            return

        if not resp.get("ok"):
            messagebox.showwarning("Đăng nhập thất bại", resp.get("message", "Sai thông tin."))
            return

        self.user = resp["data"]
        self._show_main()

    def _logout(self) -> None:
        self.net.close()
        self.user = None
        self._show_login()

    # ---------------------------------------------------------
    # GIAO DIỆN CHÍNH (MACOS SIDEBAR + CONTENT)
    # ---------------------------------------------------------
    def _show_main(self) -> None:
        self._clear()
        assert self.user is not None

        shell = tk.Frame(self.container, bg=APPLE["bg"])
        shell.pack(fill="both", expand=True)

        # Left macOS Sidebar
        sidebar = tk.Frame(shell, bg=APPLE["sidebar"], width=236)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        # Hairline divider between sidebar & content
        tk.Frame(shell, bg=APPLE["border"], width=1).pack(side="left", fill="y")

        # Right content area
        self.content_area = tk.Frame(shell, bg=APPLE["bg"], padx=24, pady=20)
        self.content_area.pack(side="left", fill="both", expand=True)

        # Sidebar Top: Brand + User Profile
        brand = tk.Frame(sidebar, bg=APPLE["sidebar"], padx=18, pady=18)
        brand.pack(fill="x")
        tk.Label(brand, text="KIDS PARK", bg=APPLE["sidebar"], fg=APPLE["text"], font=(FONT_FAMILY, 15, "bold")).pack(
            anchor="w"
        )
        tk.Label(
            brand,
            text=self.user["ho_ten"],
            bg=APPLE["sidebar"],
            fg=APPLE["text"],
            font=(FONT_FAMILY, 11, "bold"),
        ).pack(anchor="w", pady=(10, 2))
        tk.Label(
            brand,
            text=f"Mã NV: {self.user['ma_nv']}",
            bg=APPLE["sidebar"],
            fg=APPLE["text_secondary"],
            font=(FONT_FAMILY, 9),
        ).pack(anchor="w", pady=(0, 6))
        role_label = "Quản lý" if self.user["vai_tro"] == "Quan_ly" else "Nhân viên"
        StatusPill(brand, text=role_label, tone="blue").pack(anchor="w")

        tk.Frame(sidebar, bg=APPLE["border_strong"], height=1).pack(fill="x", padx=16, pady=(4, 12))

        self.nav_wrap = tk.Frame(sidebar, bg=APPLE["sidebar"], padx=12)
        self.nav_wrap.pack(fill="x")

        # Sidebar Bottom: Socket status + Heartbeat + Logout
        footer = tk.Frame(sidebar, bg=APPLE["sidebar"], padx=16, pady=16)
        footer.pack(side="bottom", fill="x")
        StatusPill(footer, text=f"● {self.net.host}:{self.net.port} · ♥ 5s", tone="green").pack(anchor="w", pady=(0, 10))
        AppleButton(footer, "Đăng xuất", command=self._logout, variant="secondary", width=200, height=34).pack()

        if self.user["vai_tro"] == "Quan_ly":
            self._build_manager_pages()
        else:
            self._build_staff_pages()
        self._schedule_heartbeat()

    def _schedule_heartbeat(self) -> None:
        if not self.user or not self.net.sock:
            return
        user_snapshot = self.user

        def _beat() -> None:
            try:
                self.net.request({
                    "action": "HEARTBEAT",
                    "ma_nv": user_snapshot["ma_nv"],
                    "ho_ten": user_snapshot["ho_ten"],
                    "vai_tro": user_snapshot["vai_tro"],
                })
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=_beat, daemon=True).start()
        self._hb_after_id = self.root.after(5000, self._schedule_heartbeat)

    def _add_page(self, key: str, title: str, builder: Callable[[tk.Frame], None]) -> None:
        nav = tk.Label(
            self.nav_wrap,
            text=f"  {title}",
            bg=APPLE["sidebar"],
            fg=APPLE["text"],
            anchor="w",
            padx=10,
            pady=9,
            font=(FONT_FAMILY, 10, "bold"),
            cursor="hand2",
        )
        nav.pack(fill="x", pady=2)
        nav.bind("<Button-1>", lambda _e, k=key: self._select_page(k))
        self._nav_items[key] = nav

        page = tk.Frame(self.content_area, bg=APPLE["bg"])
        builder(page)
        self._pages[key] = page

    def _select_page(self, key: str) -> None:
        if self._active_page == key:
            return
        if self._active_page and self._active_page != "cam":
            pass
        if key != "cam":
            self._stop_camera()

        for k, page in self._pages.items():
            if k == key:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()

        for k, lbl in self._nav_items.items():
            if k == key:
                lbl.configure(bg=APPLE["blue"], fg="#FFFFFF")
            else:
                lbl.configure(bg=APPLE["sidebar"], fg=APPLE["text"])

        self._active_page = key

    def _page_header(self, parent: tk.Frame, title: str, subtitle: str) -> None:
        hdr = tk.Frame(parent, bg=APPLE["bg"])
        hdr.pack(fill="x", pady=(0, 16))
        tk.Label(hdr, text=title, bg=APPLE["bg"], fg=APPLE["text"], font=(FONT_FAMILY, 18, "bold")).pack(anchor="w")
        tk.Label(hdr, text=subtitle, bg=APPLE["bg"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 10)).pack(
            anchor="w", pady=(2, 0)
        )

    # ---------------------------------------------------------
    # PHÂN HỆ NHÂN VIÊN (CAM LAPTOP + LỊCH + LỊCH SỬ)
    # ---------------------------------------------------------
    def _build_staff_pages(self) -> None:
        self._add_page("cam", "Điểm danh Camera", self._build_cam_page)
        self._add_page("my_sched", "Lịch của tôi", self._build_my_sched_page)
        self._add_page("my_hist", "Lịch sử của tôi", self._build_my_hist_page)
        self._select_page("cam")

    def _build_cam_page(self, page: tk.Frame) -> None:
        self._page_header(page, "Điểm danh bằng Camera Laptop", "Chụp ảnh khuôn mặt và gửi trực tiếp qua TCP Socket lên Server")

        card = AppleCard(page, padding=18)
        card.pack(fill="both", expand=True)

        ctrl = tk.Frame(card, bg=APPLE["surface"])
        ctrl.pack(fill="x", pady=(0, 14))

        AppleButton(ctrl, "Bật Camera", command=self._start_camera, variant="secondary", width=116, height=34).pack(
            side="left", padx=(0, 8)
        )
        AppleButton(ctrl, "Tắt Camera", command=self._stop_camera, variant="secondary", width=110, height=34).pack(
            side="left", padx=(0, 12)
        )
        AppleButton(ctrl, "Chụp & Điểm danh", command=self._capture_and_checkin, variant="primary", width=164, height=36).pack(
            side="left"
        )

        self.cam_status_var = tk.StringVar(value="Chưa bật camera")
        self.cam_pill = StatusPill(ctrl, textvariable=self.cam_status_var, tone="gray")
        self.cam_pill.pack(side="right")

        cam_box = tk.Frame(card, bg="#111113", highlightbackground=APPLE["border"], highlightthickness=1)
        cam_box.pack(fill="both", expand=True)
        self.cam_label = tk.Label(
            cam_box,
            text="Bấm 'Bật Camera' để khởi động webcam laptop",
            bg="#111113",
            fg="#AEAEB2",
            font=(FONT_FAMILY, 11),
        )
        self.cam_label.pack(fill="both", expand=True)

    def _build_my_sched_page(self, page: tk.Frame) -> None:
        self._page_header(page, "Lịch phân ca tuần", "Lịch làm việc cá nhân từ Thứ 2 đến Chủ nhật")
        card = AppleCard(page, padding=16)
        card.pack(fill="both", expand=True)

        bar = tk.Frame(card, bg=APPLE["surface"])
        bar.pack(fill="x", pady=(0, 8))
        AppleButton(bar, "Tải lịch tuần này", command=self._load_my_schedule, variant="primary", width=150, height=34).pack(
            side="left"
        )
        tk.Label(card, text=SHIFT_LEGEND, bg=APPLE["surface"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 9)).pack(
            anchor="w", pady=(0, 10)
        )

        self.my_sched_tree = self._make_tree(card, ("Mã NV", "Họ và Tên", *DAYS))
        self._load_my_schedule()

    def _build_my_hist_page(self, page: tk.Frame) -> None:
        self._page_header(page, "Lịch sử điểm danh cá nhân", "Các lượt check-in đã được Server ghi nhận vào MySQL")
        card = AppleCard(page, padding=16)
        card.pack(fill="both", expand=True)

        bar = tk.Frame(card, bg=APPLE["surface"])
        bar.pack(fill="x", pady=(0, 12))
        AppleButton(bar, "Làm mới", command=self._load_my_history, variant="secondary", width=110, height=34).pack(
            side="left"
        )

        self.my_hist_tree = self._make_tree(card, ("STT", "Thời gian Check-in", "Trạng thái"))
        self._load_my_history()

    def _start_camera(self) -> None:
        if self.cam_running:
            return
        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            messagebox.showerror("Lỗi Camera", "Không mở được camera laptop (index 0).")
            return
        self.cap = cap
        self.cam_running = True
        self.cam_status_var.set("● Camera sẵn sàng")
        self.cam_pill.set_tone("green")
        self._update_camera_frame()

    def _stop_camera(self) -> None:
        self.cam_running = False
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        self.last_frame = None
        if hasattr(self, "cam_pill") and self.cam_pill.winfo_exists():
            self.cam_status_var.set("Đã tắt camera")
            self.cam_pill.set_tone("gray")

    def _update_camera_frame(self) -> None:
        if not self.cam_running or self.cap is None:
            return
        ok, frame = self.cap.read()
        if ok:
            self.last_frame = frame.copy()
            display = cv2.flip(frame, 1)
            if not self.cascade.empty():
                gray = cv2.cvtColor(display, cv2.COLOR_BGR2GRAY)
                faces = self.cascade.detectMultiScale(gray, 1.1, 5, minSize=(40, 40))
                for (x, y, w, h) in faces:
                    cv2.rectangle(display, (x, y), (x + w, y + h), (52, 199, 89), 2)
            rgb = cv2.cvtColor(display, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb).resize((680, 440))
            imgtk = ImageTk.PhotoImage(image=img)
            self.cam_label.imgtk = imgtk
            self.cam_label.configure(image=imgtk, text="")
        self.root.after(30, self._update_camera_frame)

    def _capture_and_checkin(self) -> None:
        assert self.user is not None
        if self.last_frame is None:
            messagebox.showwarning("Chưa có ảnh", "Hãy bật Camera trước khi chụp.")
            return
        ok, buf = cv2.imencode(".jpg", self.last_frame)
        if not ok:
            messagebox.showerror("Lỗi", "Không mã hóa được khung hình.")
            return
        img_b64 = base64.b64encode(buf.tobytes()).decode("ascii")
        try:
            resp = self.net.request({
                "action": "CHECKIN",
                "nhan_vien_id": self.user["id"],
                "ma_nv": self.user["ma_nv"],
                "ho_ten": self.user["ho_ten"],
                "image_b64": img_b64,
            })
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Lỗi Socket", str(exc))
            return

        if resp.get("ok"):
            self.cam_status_var.set("● Điểm danh thành công")
            self.cam_pill.set_tone("green")
            messagebox.showinfo("Thành công", resp.get("message", "Điểm danh thành công!"))
            self._load_my_history()
        else:
            self.cam_status_var.set("● Cần thử lại")
            self.cam_pill.set_tone("orange")
            messagebox.showwarning("Thông báo", resp.get("message", "Điểm danh thất bại."))

    def _load_my_schedule(self) -> None:
        assert self.user is not None
        resp = self._safe_request({"action": "GET_MY_SCHEDULE", "nhan_vien_id": self.user["id"]})
        if resp and resp.get("ok"):
            self._fill_tree(self.my_sched_tree, resp["data"]["rows"], ("Mã NV", "Họ và Tên", *DAYS))

    def _load_my_history(self) -> None:
        assert self.user is not None
        resp = self._safe_request({"action": "GET_MY_HISTORY", "nhan_vien_id": self.user["id"]})
        if resp and resp.get("ok"):
            self._fill_tree(self.my_hist_tree, resp["data"], ("STT", "Thời gian Check-in", "Trạng thái"))

    # ---------------------------------------------------------
    # PHÂN HỆ QUẢN LÝ (NHÂN SỰ + PHÂN CA + BÁO CÁO)
    # ---------------------------------------------------------
    def _build_manager_pages(self) -> None:
        self._add_page("emp", "Quản lý nhân sự", self._build_emp_page)
        self._add_page("sched", "Phân ca tuần", self._build_sched_page)
        self._add_page("rep", "Lịch sử & Bảng công", self._build_rep_page)
        self._select_page("emp")

    def _build_emp_page(self, page: tk.Frame) -> None:
        self._page_header(page, "Quản lý nhân sự", "Thêm mới, tra cứu và quản lý trạng thái khuôn mặt nhân viên")

        form_card = AppleCard(page, padding=14)
        form_card.pack(fill="x", pady=(0, 12))

        self.new_ma = tk.StringVar()
        self.new_ten = tk.StringVar()
        self.new_cv = tk.StringVar(value="Nhân viên")
        self.new_kv = tk.StringVar(value="Khu vui chơi")

        row = tk.Frame(form_card, bg=APPLE["surface"])
        row.pack(fill="x")
        for i, (lbl, var, w) in enumerate(
            [("Mã NV", self.new_ma, 10), ("Họ tên", self.new_ten, 18), ("Chức vụ", self.new_cv, 14), ("Khu vực", self.new_kv, 14)]
        ):
            col = tk.Frame(row, bg=APPLE["surface"])
            col.pack(side="left", padx=(0, 10))
            tk.Label(col, text=lbl, bg=APPLE["surface"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 8, "bold")).pack(
                anchor="w", pady=(0, 2)
            )
            AppleEntry(col, var, width=w).pack()

        btns = tk.Frame(row, bg=APPLE["surface"])
        btns.pack(side="right", anchor="s")
        AppleButton(btns, "Thêm NV", command=self._add_employee, variant="primary", width=98, height=34).pack(
            side="left", padx=(0, 6)
        )
        AppleButton(btns, "Xóa chọn", command=self._delete_employee, variant="danger", width=98, height=34).pack(
            side="left", padx=(0, 6)
        )
        AppleButton(btns, "Làm mới", command=self._load_employees, variant="secondary", width=92, height=34).pack(
            side="left"
        )

        tbl_card = AppleCard(page, padding=14)
        tbl_card.pack(fill="both", expand=True)
        cols_emp = ("id", "Mã NV", "Họ và Tên", "Chức vụ", "Khu vực", "Vai trò", "Khuôn mặt")
        self.emp_tree = self._make_tree(tbl_card, cols_emp)
        self._load_employees()

    def _build_sched_page(self, page: tk.Frame) -> None:
        self._page_header(page, "Phân ca làm việc tuần", "Chỉnh sửa mã ca (A, C, T, AC, AT, OFF) và lưu trực tiếp lên Server")

        bar_card = AppleCard(page, padding=14)
        bar_card.pack(fill="x", pady=(0, 12))
        bar = tk.Frame(bar_card, bg=APPLE["surface"])
        bar.pack(fill="x")

        today = datetime.date.today()
        monday = today - datetime.timedelta(days=today.weekday())
        self.sched_date_var = tk.StringVar(value=str(monday))

        tk.Label(bar, text="Thứ 2:", bg=APPLE["surface"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 9, "bold")).pack(
            side="left", padx=(0, 6)
        )
        AppleEntry(bar, self.sched_date_var, width=11).pack(side="left", padx=(0, 8))
        AppleButton(bar, "Tải lịch", command=self._load_weekly_schedule, variant="secondary", width=88, height=34).pack(
            side="left", padx=(0, 16)
        )

        tk.Label(bar, text="Ngày:", bg=APPLE["surface"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 9, "bold")).pack(
            side="left", padx=(0, 4)
        )
        self.edit_day_var = tk.StringVar(value="T2")
        ttk.Combobox(bar, textvariable=self.edit_day_var, values=DAYS, width=5, state="readonly", style="Apple.TCombobox").pack(
            side="left", padx=(0, 8)
        )
        tk.Label(bar, text="Ca:", bg=APPLE["surface"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 9, "bold")).pack(
            side="left", padx=(0, 4)
        )
        self.edit_code_var = tk.StringVar(value="A")
        ttk.Combobox(bar, textvariable=self.edit_code_var, values=SHIFT_CODES, width=5, state="readonly", style="Apple.TCombobox").pack(
            side="left", padx=(0, 8)
        )
        AppleButton(bar, "Cập nhật ô", command=self._apply_shift_cell, variant="primary", width=108, height=34).pack(
            side="left"
        )
        AppleButton(bar, "Lưu lên Server", command=self._save_weekly_schedule, variant="success", width=132, height=34).pack(
            side="right"
        )
        tk.Label(bar_card, text=SHIFT_LEGEND, bg=APPLE["surface"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 9)).pack(
            anchor="w", pady=(10, 0)
        )

        tbl_card = AppleCard(page, padding=14)
        tbl_card.pack(fill="both", expand=True)
        self.sched_rows: list[dict[str, Any]] = []
        self.mgr_sched_tree = self._make_tree(tbl_card, ("id", "Mã NV", "Họ và Tên", *DAYS))
        self._load_weekly_schedule()

    def _build_rep_page(self, page: tk.Frame) -> None:
        self._page_header(page, "Lịch sử chấm công & Bảng công tháng", "Theo dõi toàn bộ lượt check-in và tổng hợp công theo tháng")

        bar_card = AppleCard(page, padding=14)
        bar_card.pack(fill="x", pady=(0, 12))
        rbar = tk.Frame(bar_card, bg=APPLE["surface"])
        rbar.pack(fill="x")

        today = datetime.date.today()
        self.rep_month_var = tk.StringVar(value=str(today.month))
        self.rep_year_var = tk.StringVar(value=str(today.year))

        AppleButton(rbar, "Lịch sử chấm công", command=self._load_all_history, variant="secondary", width=150, height=34).pack(
            side="left", padx=(0, 16)
        )
        tk.Label(rbar, text="Tháng:", bg=APPLE["surface"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 9, "bold")).pack(
            side="left", padx=(0, 4)
        )
        AppleEntry(rbar, self.rep_month_var, width=4).pack(side="left", padx=(0, 8))
        tk.Label(rbar, text="Năm:", bg=APPLE["surface"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 9, "bold")).pack(
            side="left", padx=(0, 4)
        )
        AppleEntry(rbar, self.rep_year_var, width=6).pack(side="left", padx=(0, 10))
        AppleButton(rbar, "Xem bảng công tháng", command=self._load_monthly_report, variant="primary", width=168, height=34).pack(
            side="left"
        )

        tbl_card = AppleCard(page, padding=14)
        tbl_card.pack(fill="both", expand=True)
        self.rep_cols = ("STT", "Mã NV", "Họ và Tên", "Chức vụ", "Khu vực", "Thời gian Check-in", "Trạng thái")
        self.rep_tree = self._make_tree(tbl_card, self.rep_cols)
        self._load_all_history()

    def _load_employees(self) -> None:
        resp = self._safe_request({"action": "GET_EMPLOYEES"})
        if resp and resp.get("ok"):
            rows = []
            for r in resp["data"]:
                r_copy = dict(r)
                r_copy["Khuôn mặt"] = "Đã ĐK" if r.get("Khuôn mặt") else "Chưa"
                rows.append(r_copy)
            self._fill_tree(self.emp_tree, rows, ("id", "Mã NV", "Họ và Tên", "Chức vụ", "Khu vực", "Vai trò", "Khuôn mặt"))

    def _add_employee(self) -> None:
        if not self.new_ma.get().strip() or not self.new_ten.get().strip():
            messagebox.showwarning("Thiếu thông tin", "Vui lòng nhập Mã NV và Họ tên.")
            return
        resp = self._safe_request({
            "action": "ADD_EMPLOYEE",
            "ma_nv": self.new_ma.get().strip(),
            "ho_ten": self.new_ten.get().strip(),
            "chuc_vu": self.new_cv.get().strip(),
            "khu_vuc": self.new_kv.get().strip(),
        })
        if resp and resp.get("ok"):
            self.new_ma.set("")
            self.new_ten.set("")
            self._load_employees()
        elif resp:
            messagebox.showerror("Lỗi", resp.get("message", "Không thêm được."))

    def _delete_employee(self) -> None:
        sel = self.emp_tree.selection()
        if not sel:
            messagebox.showwarning("Chọn dòng", "Hãy chọn nhân viên cần xóa.")
            return
        emp_id = self.emp_tree.item(sel[0], "values")[0]
        if not messagebox.askyesno("Xác nhận", f"Xóa nhân viên ID={emp_id}?"):
            return
        resp = self._safe_request({"action": "DELETE_EMPLOYEE", "nhan_vien_id": emp_id})
        if resp and resp.get("ok"):
            self._load_employees()
        elif resp:
            messagebox.showwarning("Không thể xóa", resp.get("message", ""))

    def _load_weekly_schedule(self) -> None:
        resp = self._safe_request({"action": "GET_WEEKLY_SCHEDULE", "start_date": self.sched_date_var.get().strip()})
        if resp and resp.get("ok"):
            self.sched_rows = resp["data"]["rows"]
            self._fill_tree(self.mgr_sched_tree, self.sched_rows, ("id", "Mã NV", "Họ và Tên", *DAYS))
        elif resp:
            messagebox.showerror("Lỗi", resp.get("message", ""))

    def _apply_shift_cell(self) -> None:
        sel = self.mgr_sched_tree.selection()
        if not sel:
            messagebox.showwarning("Chọn nhân viên", "Hãy chọn 1 dòng nhân viên trong bảng.")
            return
        emp_id = int(self.mgr_sched_tree.item(sel[0], "values")[0])
        day = self.edit_day_var.get()
        code = self.edit_code_var.get()
        for r in self.sched_rows:
            if int(r["id"]) == emp_id:
                r[day] = code
                break
        self._fill_tree(self.mgr_sched_tree, self.sched_rows, ("id", "Mã NV", "Họ và Tên", *DAYS))

    def _save_weekly_schedule(self) -> None:
        resp = self._safe_request({
            "action": "SAVE_WEEKLY_SCHEDULE",
            "start_date": self.sched_date_var.get().strip(),
            "rows": self.sched_rows,
        })
        if resp and resp.get("ok"):
            messagebox.showinfo("Đã lưu", resp.get("message", "Lưu phân ca thành công!"))
        elif resp:
            messagebox.showerror("Lỗi", resp.get("message", ""))

    def _load_all_history(self) -> None:
        cols = ("STT", "Mã NV", "Họ và Tên", "Chức vụ", "Khu vực", "Thời gian Check-in", "Trạng thái")
        self._reconfigure_tree(self.rep_tree, cols)
        resp = self._safe_request({"action": "GET_HISTORY"})
        if resp and resp.get("ok"):
            self._fill_tree(self.rep_tree, resp["data"], cols)

    def _load_monthly_report(self) -> None:
        try:
            month = int(self.rep_month_var.get().strip())
            year = int(self.rep_year_var.get().strip())
            if not (1 <= month <= 12):
                raise ValueError("Tháng phải từ 1 đến 12.")
        except ValueError as exc:
            messagebox.showwarning("Dữ liệu không hợp lệ", f"Kiểm tra lại Tháng/Năm: {exc}")
            return
        cols = ("Mã NV", "Họ và Tên", "Chức vụ", "Khu vực", "Tổng số lượt Check-in", "Đúng giờ", "Đi trễ")
        self._reconfigure_tree(self.rep_tree, cols)
        resp = self._safe_request({
            "action": "GET_MONTHLY_REPORT",
            "month": month,
            "year": year,
        })
        if resp and resp.get("ok"):
            self._fill_tree(self.rep_tree, resp["data"], cols)

    # ---------------------------------------------------------
    # TREEVIEW HELPERS (APPLE STYLE)
    # ---------------------------------------------------------
    def _make_tree(self, parent: tk.Misc, cols: tuple[str, ...]) -> ttk.Treeview:
        wrap = tk.Frame(parent, bg=APPLE["surface"])
        wrap.pack(fill="both", expand=True)
        tree = ttk.Treeview(wrap, columns=cols, show="headings", style="Apple.Treeview")
        tree.tag_configure("odd", background=APPLE["surface"])
        tree.tag_configure("even", background=APPLE["surface_alt"])
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self._reconfigure_tree(tree, cols)
        return tree

    @staticmethod
    def _reconfigure_tree(tree: ttk.Treeview, cols: tuple[str, ...]) -> None:
        tree.delete(*tree.get_children())
        tree["columns"] = cols
        for c in cols:
            tree.heading(c, text=c)
            tree.column(
                c,
                width=120 if c not in ("id", "STT", *DAYS) else 56,
                anchor="center" if c in ("id", "STT", *DAYS) else "w",
            )

    @staticmethod
    def _fill_tree(tree: ttk.Treeview, rows: list[dict[str, Any]], cols: tuple[str, ...]) -> None:
        tree.delete(*tree.get_children())
        for idx, r in enumerate(rows):
            tag = "even" if idx % 2 else "odd"
            tree.insert("", "end", values=[r.get(c, "") for c in cols], tags=(tag,))

    def on_close(self) -> None:
        self._stop_camera()
        self.net.close()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    app = ClientApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
