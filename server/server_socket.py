"""KIDS PARK Attendance — TCP Socket Server (Standalone, non-HTTP).

Hiển thị đầy đủ:
- IP LAN / Localhost / Port & Socket trạng thái LISTENING
- Heartbeat theo dõi từng Client kết nối
- Nhật ký hoạt động (RX / TX / SQL / Heartbeat / Error)
- Trình xem dữ liệu SQL (kids_park_db: nhan_vien, ca_lam_viec, lich_phan_ca, diem_danh)

Khởi chạy GUI theo dõi Socket:
    python server/server_socket.py
Khởi chạy chế độ Console (headless):
    python server/server_socket.py --cli
"""
from __future__ import annotations

import base64
import datetime
import os
import queue
import socket
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk
from typing import Any, Callable

import cv2
import numpy as np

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
from common.net_protocol import get_local_ip, recv_packet, send_packet
from server import database

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 5000
HEARTBEAT_TIMEOUT_SEC = 20.0
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASCADE_PATH = os.path.join(
    ROOT_DIR,
    "models",
    "haarcascade_frontalface_default.xml",
)


def _load_cascade() -> cv2.CascadeClassifier:
    cascade = cv2.CascadeClassifier(CASCADE_PATH)
    if cascade.empty():
        raise RuntimeError(f"Không nạp được Haar Cascade tại: {CASCADE_PATH}")
    return cascade


def _cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    a = vec_a.astype(np.float32)
    b = vec_b.astype(np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom > 0 else 0.0


def _current_monday() -> datetime.date:
    today = datetime.date.today()
    return today - datetime.timedelta(days=today.weekday())


def _parse_start_date(value: str | None) -> datetime.date:
    if value:
        return datetime.date.fromisoformat(value)
    return _current_monday()


class AttendanceSocketServer:
    """TCP Socket Server tiếp nhận kết nối từ Client, theo dõi Heartbeat & xử lý MySQL."""

    def __init__(
        self,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        on_log: Callable[[str], None] | None = None,
        on_clients_change: Callable[[list[dict[str, Any]]], None] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.on_log = on_log or print
        self.on_clients_change = on_clients_change
        self.cascade = _load_cascade()
        self._sock: socket.socket | None = None
        self._running = False
        self._clients_lock = threading.Lock()
        self._active_clients: dict[str, dict[str, Any]] = {}

    def log(self, msg: str) -> None:
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self.on_log(f"[{ts}] {msg}")

    def _notify_clients(self) -> None:
        if self.on_clients_change:
            now = time.time()
            with self._clients_lock:
                snapshot = []
                for peer, info in self._active_clients.items():
                    age = max(0, int(now - info["last_hb"]))
                    snapshot.append({
                        "peer": peer,
                        "ma_nv": info.get("ma_nv") or "Chưa ĐN",
                        "ho_ten": info.get("ho_ten") or "—",
                        "vai_tro": info.get("vai_tro") or "—",
                        "last_hb_str": info["last_hb_str"],
                        "hb_count": info["hb_count"],
                        "status": "Online" if age <= HEARTBEAT_TIMEOUT_SEC else f"Mất HB ({age}s)",
                    })
            self.on_clients_change(snapshot)

    def start(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
        self._sock.listen(16)
        self._sock.settimeout(1.0)
        self._running = True

        lan_ip = get_local_ip()
        self.log(f"SERVER LISTENING | Bind={self.host}:{self.port} | LAN_IP={lan_ip} | Localhost=127.0.0.1")

        threading.Thread(target=self._accept_loop, daemon=True).start()
        threading.Thread(target=self._heartbeat_watchdog, daemon=True).start()

    def stop(self) -> None:
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        with self._clients_lock:
            for info in self._active_clients.values():
                try:
                    info["sock"].close()
                except OSError:
                    pass
            self._active_clients.clear()
        self._notify_clients()
        self.log("SERVER STOPPED")

    def _heartbeat_watchdog(self) -> None:
        while self._running:
            time.sleep(5)
            now = time.time()
            stale: list[str] = []
            with self._clients_lock:
                for peer, info in self._active_clients.items():
                    if now - info["last_hb"] > HEARTBEAT_TIMEOUT_SEC and not info["warned"]:
                        info["warned"] = True
                        stale.append(peer)
            for peer in stale:
                self.log(f"[HEARTBEAT TIMEOUT] {peer} không gửi nhịp quá {int(HEARTBEAT_TIMEOUT_SEC)}s")
            if self._active_clients:
                self._notify_clients()

    def _accept_loop(self) -> None:
        while self._running and self._sock:
            try:
                client_sock, addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            peer = f"{addr[0]}:{addr[1]}"
            now_str = datetime.datetime.now().strftime("%H:%M:%S")
            with self._clients_lock:
                self._active_clients[peer] = {
                    "sock": client_sock,
                    "ma_nv": None,
                    "ho_ten": None,
                    "vai_tro": None,
                    "last_hb": time.time(),
                    "last_hb_str": now_str,
                    "hb_count": 0,
                    "warned": False,
                }
            self._notify_clients()
            self.log(f"[CONNECT] Client kết nối từ {peer}")
            threading.Thread(
                target=self._handle_client,
                args=(client_sock, peer),
                daemon=True,
            ).start()

    def _handle_client(self, client_sock: socket.socket, peer: str) -> None:
        try:
            while self._running:
                req, rx_bytes = recv_packet(client_sock)
                if req is None:
                    break
                action = req.get("action", "UNKNOWN")
                if action == "HEARTBEAT":
                    resp = self._handle_heartbeat(req, peer)
                    send_packet(client_sock, resp)
                    self.log(
                        f"[HEARTBEAT <- {peer}] user={req.get('ma_nv', '?')} | "
                        f"size={rx_bytes} bytes -> ACK"
                    )
                    continue

                self.log(f"[RX <- {peer}] action={action} | size={rx_bytes} bytes")
                resp = self._dispatch(action, req, peer)
                tx_bytes = send_packet(client_sock, resp)
                self.log(
                    f"[TX -> {peer}] action={action} | ok={resp.get('ok')} | "
                    f"size={tx_bytes} bytes | msg={resp.get('message', '')}"
                )
        except Exception as exc:  # noqa: BLE001
            self.log(f"[ERROR {peer}] {exc}")
        finally:
            with self._clients_lock:
                self._active_clients.pop(peer, None)
            self._notify_clients()
            try:
                client_sock.close()
            except OSError:
                pass
            self.log(f"[DISCONNECT] {peer} đã ngắt kết nối")

    def _handle_heartbeat(self, req: dict[str, Any], peer: str) -> dict[str, Any]:
        now_str = datetime.datetime.now().strftime("%H:%M:%S")
        with self._clients_lock:
            info = self._active_clients.get(peer)
            if info:
                info["last_hb"] = time.time()
                info["last_hb_str"] = now_str
                info["hb_count"] += 1
                info["warned"] = False
                if req.get("ma_nv"):
                    info["ma_nv"] = req.get("ma_nv")
                    info["ho_ten"] = req.get("ho_ten")
                    info["vai_tro"] = req.get("vai_tro")
        self._notify_clients()
        return {"ok": True, "message": "HEARTBEAT_ACK", "data": {"server_time": now_str}}

    def _dispatch(self, action: str, req: dict[str, Any], peer: str) -> dict[str, Any]:
        try:
            if action == "PING":
                return {"ok": True, "message": "PONG", "data": {"server_time": datetime.datetime.now().isoformat()}}

            if action == "LOGIN":
                ma_nv = (req.get("ma_nv") or "").strip()
                mat_khau = req.get("mat_khau") or ""
                self.log(f"[SQL] SELECT nhan_vien WHERE ma_nv='{ma_nv}'")
                user = database.check_login(ma_nv, mat_khau)
                if not user:
                    return {"ok": False, "message": "Sai mã nhân viên hoặc mật khẩu."}
                with self._clients_lock:
                    if peer in self._active_clients:
                        self._active_clients[peer].update({
                            "ma_nv": user["ma_nv"],
                            "ho_ten": user["ho_ten"],
                            "vai_tro": user["vai_tro"],
                            "last_hb": time.time(),
                            "last_hb_str": datetime.datetime.now().strftime("%H:%M:%S"),
                        })
                self._notify_clients()
                return {"ok": True, "message": f"Đăng nhập thành công ({user['ho_ten']})", "data": user}

            if action == "CHECKIN":
                return self._process_checkin(req)

            if action == "GET_MY_SCHEDULE":
                nv_id = int(req["nhan_vien_id"])
                start_date = _parse_start_date(req.get("start_date"))
                self.log(f"[SQL] SELECT lich_phan_ca WHERE nhan_vien_id={nv_id} (tuần {start_date})")
                matrix = database.get_weekly_schedule_matrix(start_date, nhan_vien_id=nv_id)
                return {"ok": True, "message": "Đã tải lịch cá nhân", "data": {"start_date": str(start_date), "rows": matrix}}

            if action == "GET_MY_HISTORY":
                nv_id = int(req["nhan_vien_id"])
                self.log(f"[SQL] SELECT diem_danh WHERE nhan_vien_id={nv_id}")
                rows = database.get_employee_attendance(nv_id)
                return {"ok": True, "message": f"Có {len(rows)} lượt điểm danh", "data": rows}

            if action == "GET_EMPLOYEES":
                self.log("[SQL] SELECT * FROM nhan_vien")
                rows = database.get_employees()
                return {"ok": True, "message": f"Có {len(rows)} nhân viên", "data": rows}

            if action == "ADD_EMPLOYEE":
                self.log(f"[SQL] INSERT INTO nhan_vien (ma_nv='{req['ma_nv'].strip()}')")
                database.add_employee(
                    ma_nv=req["ma_nv"].strip(),
                    ho_ten=req["ho_ten"].strip(),
                    chuc_vu=req["chuc_vu"].strip(),
                    khu_vuc=req["khu_vuc"].strip(),
                    mat_khau=req.get("mat_khau") or "123456",
                    vai_tro=req.get("vai_tro") or "Nhan_vien",
                )
                return {"ok": True, "message": f"Đã thêm nhân viên {req['ma_nv']}"}

            if action == "DELETE_EMPLOYEE":
                nv_id = int(req["nhan_vien_id"])
                self.log(f"[SQL] DELETE FROM lich_phan_ca/diem_danh/nhan_vien WHERE id={nv_id}")
                ok, msg = database.delete_employee(nv_id)
                return {"ok": ok, "message": msg}

            if action == "GET_WEEKLY_SCHEDULE":
                start_date = _parse_start_date(req.get("start_date"))
                self.log(f"[SQL] SELECT lich_phan_ca tuần {start_date}")
                rows = database.get_weekly_schedule_matrix(start_date)
                return {"ok": True, "message": "Đã tải ma trận phân ca", "data": {"start_date": str(start_date), "rows": rows}}

            if action == "SAVE_WEEKLY_SCHEDULE":
                start_date = _parse_start_date(req.get("start_date"))
                self.log(f"[SQL] UPDATE/INSERT lich_phan_ca tuần {start_date} ({len(req['rows'])} NV)")
                database.save_weekly_schedule_matrix(req["rows"], start_date)
                return {"ok": True, "message": f"Đã lưu lịch tuần bắt đầu {start_date}"}

            if action == "GET_HISTORY":
                self.log("[SQL] SELECT diem_danh JOIN nhan_vien")
                rows = database.get_attendance_history()
                return {"ok": True, "message": f"Có {len(rows)} bản ghi chấm công", "data": rows}

            if action == "GET_MONTHLY_REPORT":
                month = int(req["month"])
                year = int(req["year"])
                self.log(f"[SQL] SELECT báo cáo công {month:02d}/{year}")
                rows = database.get_monthly_attendance_report(month, year)
                return {"ok": True, "message": f"Bảng công {month:02d}/{year}", "data": rows}

            return {"ok": False, "message": f"Lệnh không hỗ trợ: {action}"}
        except Exception as exc:  # noqa: BLE001
            self.log(f"[DISPATCH ERR {peer}] {action}: {exc}")
            return {"ok": False, "message": f"Lỗi xử lý server: {exc}"}

    def _process_checkin(self, req: dict[str, Any]) -> dict[str, Any]:
        nv_id = int(req["nhan_vien_id"])
        ho_ten = req.get("ho_ten", "")
        ma_nv = req.get("ma_nv", "")
        img_b64 = req.get("image_b64")
        if not img_b64:
            return {"ok": False, "message": "Thiếu dữ liệu ảnh khuôn mặt."}

        shift = database.get_current_shift(nv_id)
        if shift:
            already = database.check_shift_attendance(nv_id, shift["id"])
            if already:
                t_str = already["thoi_gian_checkin"].strftime("%H:%M:%S")
                ca_name = already.get("ten_ca", "ca làm")
                return {
                    "ok": False,
                    "message": f"Bạn đã điểm danh {ca_name} hôm nay lúc {t_str}. Mỗi ca chỉ được 1 lần.",
                }

        img_bytes = base64.b64decode(img_b64)
        np_arr = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if frame is None:
            return {"ok": False, "message": "Gói tin ảnh không hợp lệ."}

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self.cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40))
        if len(faces) == 0:
            return {"ok": False, "message": "Không tìm thấy khuôn mặt! Hãy nhìn thẳng vào camera laptop."}

        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        face_vec = cv2.resize(gray[y : y + h, x : x + w], (100, 100)).flatten()

        has_face = database.get_employee_face_status(nv_id)
        if not has_face:
            self.log(f"[SQL] UPDATE nhan_vien SET face_encoding WHERE id={nv_id} + INSERT diem_danh")
            database.update_employee_face(nv_id, face_vec)
            ok, msg = database.record_attendance(nv_id, trang_thai="Dung_gio")
            return {
                "ok": ok,
                "message": f"Đăng ký khuôn mặt mẫu lần đầu & {msg}" if ok else msg,
                "data": {"first_register": True, "employee": f"{ho_ten} ({ma_nv})"},
            }

        known_vecs, known_meta = database.get_all_faces()
        stored_vec = next(
            (vec for vec, info in zip(known_vecs, known_meta) if info["id"] == nv_id),
            None,
        )
        similarity = _cosine_similarity(face_vec, stored_vec) if stored_vec is not None else 1.0
        if similarity < 0.65:
            return {
                "ok": False,
                "message": f"Khuôn mặt không khớp với tài khoản {ma_nv} (độ khớp {similarity:.2%}).",
            }

        self.log(f"[SQL] INSERT INTO diem_danh (nhan_vien_id={nv_id}, similarity={similarity:.2%})")
        ok, msg = database.record_attendance(nv_id, trang_thai="Dung_gio")
        return {
            "ok": ok,
            "message": f"{msg} (Độ khớp khuôn mặt: {similarity:.2%})" if ok else msg,
            "data": {"similarity": round(similarity, 4), "shift": shift.get("ten_ca") if shift else None},
        }


class ServerMonitorApp:
    """Giao diện Apple macOS hiển thị Socket Server, Heartbeat, Nhật ký hoạt động & SQL."""

    SQL_TABLES = ("nhan_vien", "ca_lam_viec", "lich_phan_ca", "diem_danh")

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("KIDS PARK · TCP Socket Server")
        self.root.geometry("1160x720")
        self.root.minsize(960, 600)
        apply_apple_theme(self.root)

        self.log_queue: queue.Queue[str] = queue.Queue()
        self.clients_queue: queue.Queue[list[dict[str, Any]]] = queue.Queue()
        self.server: AttendanceSocketServer | None = None
        self._tab_buttons: dict[str, AppleButton] = {}
        self._tab_frames: dict[str, tk.Frame] = {}

        self._build_ui()
        self._start_server()
        self._refresh_sql()
        self._poll_queues()

    def _build_ui(self) -> None:
        wrap = tk.Frame(self.root, bg=APPLE["bg"], padx=20, pady=18)
        wrap.pack(fill="both", expand=True)

        # Header bar
        header = tk.Frame(wrap, bg=APPLE["bg"])
        header.pack(fill="x", pady=(0, 12))

        title_col = tk.Frame(header, bg=APPLE["bg"])
        title_col.pack(side="left")
        tk.Label(
            title_col,
            text="KIDS PARK · Socket Server",
            bg=APPLE["bg"],
            fg=APPLE["text"],
            font=(FONT_FAMILY, 18, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="TCP Socket Standalone · Heartbeat Monitor · Nhật ký hoạt động · MySQL (kids_park_db)",
            bg=APPLE["bg"],
            fg=APPLE["text_secondary"],
            font=(FONT_FAMILY, 10),
        ).pack(anchor="w", pady=(2, 0))

        ctrl_col = tk.Frame(header, bg=APPLE["bg"])
        ctrl_col.pack(side="right")

        self.status_var = tk.StringVar(value="● Đang khởi động...")
        StatusPill(ctrl_col, textvariable=self.status_var, tone="green").pack(side="left", padx=(0, 12))

        tk.Label(ctrl_col, text="Port", bg=APPLE["bg"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 10)).pack(
            side="left", padx=(0, 6)
        )
        self.port_var = tk.StringVar(value=str(DEFAULT_PORT))
        AppleEntry(ctrl_col, self.port_var, width=7).pack(side="left", padx=(0, 10))
        AppleButton(ctrl_col, "Khởi động lại", command=self._restart_server, variant="primary", width=132, height=34).pack(
            side="left"
        )

        # Metric strip (4 Apple Cards)
        metrics = tk.Frame(wrap, bg=APPLE["bg"])
        metrics.pack(fill="x", pady=(0, 12))
        for col in range(4):
            metrics.columnconfigure(col, weight=1)

        lan_ip = get_local_ip()
        self.client_count_var = tk.StringVar(value="0")
        self.sql_summary_var = tk.StringVar(value="Đang đọc...")

        self._metric_card(metrics, 0, "ĐỊA CHỈ IP LAN", lan_ip, "Dùng cho Client trên máy khác", (0, 6))
        self._metric_card(metrics, 1, "LOCALHOST", "127.0.0.1", "Chạy cùng máy với Server", (4, 6))
        self._metric_card(metrics, 2, "CLIENT ONLINE", self.client_count_var, "Theo dõi qua Heartbeat 5s", (4, 6), is_var=True)
        self._metric_card(metrics, 3, "CSDL MYSQL", self.sql_summary_var, "kids_park_db (4 bảng)", (4, 0), is_var=True)

        # Segmented Tab Bar
        tab_bar = tk.Frame(wrap, bg=APPLE["bg"])
        tab_bar.pack(fill="x", pady=(0, 10))
        for key, title, width in (
            ("log", "Nhật ký hoạt động", 160),
            ("hb", "Heartbeat & Kết nối", 170),
            ("sql", "Dữ liệu SQL (kids_park_db)", 210),
        ):
            btn = AppleButton(
                tab_bar,
                title,
                command=lambda k=key: self._select_tab(k),
                variant="secondary",
                width=width,
                height=34,
            )
            btn.pack(side="left", padx=(0, 8))
            self._tab_buttons[key] = btn

        # Tab Container
        self.tab_container = tk.Frame(wrap, bg=APPLE["bg"])
        self.tab_container.pack(fill="both", expand=True)

        self._build_log_tab()
        self._build_hb_tab()
        self._build_sql_tab()
        self._select_tab("log")

    def _build_log_tab(self) -> None:
        card = AppleCard(self.tab_container, padding=14)
        self._tab_frames["log"] = card

        head = tk.Frame(card, bg=APPLE["surface"])
        head.pack(fill="x", pady=(0, 8))
        tk.Label(
            head,
            text="Nhật ký hoạt động Server (Connect / RX / TX / SQL / Heartbeat)",
            bg=APPLE["surface"],
            fg=APPLE["text"],
            font=(FONT_FAMILY, 12, "bold"),
        ).pack(side="left")
        AppleButton(head, "Xóa log", command=self._clear_log, variant="secondary", width=86, height=28, font_size=9).pack(
            side="right"
        )

        self.log_box = scrolledtext.ScrolledText(
            card,
            font=("Consolas", 9),
            bg=APPLE["console_bg"],
            fg=APPLE["console_fg"],
            insertbackground="#FFFFFF",
            relief="flat",
            bd=0,
            padx=10,
            pady=10,
            state="disabled",
        )
        self.log_box.tag_config("connect", foreground="#30D158")
        self.log_box.tag_config("rx", foreground="#64D2FF")
        self.log_box.tag_config("tx", foreground="#BF5AF2")
        self.log_box.tag_config("hb", foreground="#32D74B")
        self.log_box.tag_config("sql", foreground="#FFD60A")
        self.log_box.tag_config("err", foreground="#FF453A")
        self.log_box.tag_config("disconnect", foreground="#FF9F0A")
        self.log_box.pack(fill="both", expand=True)

    def _build_hb_tab(self) -> None:
        card = AppleCard(self.tab_container, padding=14)
        self._tab_frames["hb"] = card

        head = tk.Frame(card, bg=APPLE["surface"])
        head.pack(fill="x", pady=(0, 8))
        tk.Label(
            head,
            text="Giám sát kết nối & Heartbeat từ các Client",
            bg=APPLE["surface"],
            fg=APPLE["text"],
            font=(FONT_FAMILY, 12, "bold"),
        ).pack(side="left")
        tk.Label(
            head,
            text=f"Timeout cảnh báo: {int(HEARTBEAT_TIMEOUT_SEC)}s",
            bg=APPLE["surface"],
            fg=APPLE["text_secondary"],
            font=(FONT_FAMILY, 9),
        ).pack(side="right")

        cols = ("IP:Port", "Mã NV", "Họ và Tên", "Vai trò", "Heartbeat cuối", "Số nhịp", "Trạng thái")
        self.hb_tree = self._make_tree(card, cols)

    def _build_sql_tab(self) -> None:
        card = AppleCard(self.tab_container, padding=14)
        self._tab_frames["sql"] = card

        bar = tk.Frame(card, bg=APPLE["surface"])
        bar.pack(fill="x", pady=(0, 10))
        tk.Label(
            bar,
            text="Chọn bảng MySQL:",
            bg=APPLE["surface"],
            fg=APPLE["text_secondary"],
            font=(FONT_FAMILY, 9, "bold"),
        ).pack(side="left", padx=(0, 8))

        self.sql_table_var = tk.StringVar(value="nhan_vien")
        cb = ttk.Combobox(
            bar,
            textvariable=self.sql_table_var,
            values=self.SQL_TABLES,
            width=16,
            state="readonly",
            style="Apple.TCombobox",
        )
        cb.pack(side="left", padx=(0, 10))
        cb.bind("<<ComboboxSelected>>", lambda _e: self._refresh_sql())

        AppleButton(bar, "Làm mới SQL", command=self._refresh_sql, variant="primary", width=118, height=32, font_size=9).pack(
            side="left"
        )
        self.sql_counts_lbl = tk.Label(
            bar,
            text="",
            bg=APPLE["surface"],
            fg=APPLE["text_secondary"],
            font=(FONT_FAMILY, 9),
        )
        self.sql_counts_lbl.pack(side="right")

        self.sql_tree = self._make_tree(card, ("id",))

    def _select_tab(self, key: str) -> None:
        for k, frame in self._tab_frames.items():
            if k == key:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        for k, btn in self._tab_buttons.items():
            bg, fg = (APPLE["blue"], "#FFFFFF") if k == key else ("#E5E5EA", APPLE["text"])
            btn._bg_norm = bg
            btn._bg_hover = APPLE["blue_hover"] if k == key else "#D8D8DF"
            btn.itemconfigure(btn._rect_id, fill=bg, outline=bg if k == key else "#D1D1D6")
            btn.itemconfigure(btn._text_id, fill=fg)
        if key == "sql":
            self._refresh_sql()

    def _refresh_sql(self) -> None:
        try:
            tbl = self.sql_table_var.get()
            counts, rows = database.get_sql_overview(tbl, limit=120)
            total = sum(counts.values())
            self.sql_summary_var.set(f"{total:,} dòng")
            self.sql_counts_lbl.configure(
                text=(
                    f"nhan_vien: {counts['nhan_vien']}  ·  "
                    f"ca_lam_viec: {counts['ca_lam_viec']}  ·  "
                    f"lich_phan_ca: {counts['lich_phan_ca']}  ·  "
                    f"diem_danh: {counts['diem_danh']}"
                )
            )
            if rows:
                cols = tuple(rows[0].keys())
                self._fill_tree(self.sql_tree, rows, cols)
            else:
                self._fill_tree(self.sql_tree, [], ("Trống",))
        except Exception as exc:  # noqa: BLE001
            self.sql_summary_var.set("Lỗi SQL")
            self.log_queue.put(f"[ERROR SQL] {exc}")

    @staticmethod
    def _make_tree(parent: tk.Misc, cols: tuple[str, ...]) -> ttk.Treeview:
        wrap = tk.Frame(parent, bg=APPLE["surface"])
        wrap.pack(fill="both", expand=True)
        tree = ttk.Treeview(wrap, columns=cols, show="headings", style="Apple.Treeview")
        tree.tag_configure("odd", background=APPLE["surface"])
        tree.tag_configure("even", background=APPLE["surface_alt"])
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        for c in cols:
            tree.heading(c, text=c)
            tree.column(c, width=120, anchor="w")
        return tree

    @staticmethod
    def _fill_tree(tree: ttk.Treeview, rows: list[dict[str, Any]], cols: tuple[str, ...]) -> None:
        tree.delete(*tree.get_children())
        tree["columns"] = cols
        for c in cols:
            tree.heading(c, text=c)
            tree.column(c, width=65 if c == "id" else 130, anchor="center" if c == "id" else "w")
        for idx, r in enumerate(rows):
            tag = "even" if idx % 2 else "odd"
            tree.insert("", "end", values=[r.get(c, "") for c in cols], tags=(tag,))

    @staticmethod
    def _metric_card(
        parent: tk.Frame,
        col: int,
        label: str,
        value: str | tk.StringVar,
        caption: str,
        padx: tuple[int, int],
        is_var: bool = False,
    ) -> None:
        card = AppleCard(parent, padding=14)
        card.grid(row=0, column=col, sticky="nsew", padx=padx)
        tk.Label(card, text=label, bg=APPLE["surface"], fg=APPLE["text_muted"], font=(FONT_FAMILY, 8, "bold")).pack(anchor="w")
        val_lbl = tk.Label(
            card,
            textvariable=value if is_var else None,
            text=None if is_var else value,
            bg=APPLE["surface"],
            fg=APPLE["text"],
            font=(FONT_FAMILY, 16, "bold"),
        )
        val_lbl.pack(anchor="w", pady=(4, 2))
        tk.Label(card, text=caption, bg=APPLE["surface"], fg=APPLE["text_secondary"], font=(FONT_FAMILY, 9)).pack(anchor="w")

    def _clear_log(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def _start_server(self) -> None:
        try:
            port = int(self.port_var.get().strip() or DEFAULT_PORT)
            if not (1 <= port <= 65535):
                raise ValueError("Port phải nằm trong khoảng 1–65535.")
            srv = AttendanceSocketServer(
                host=DEFAULT_HOST,
                port=port,
                on_log=self.log_queue.put,
                on_clients_change=self.clients_queue.put,
            )
            srv.start()
            self.server = srv
            self.status_var.set(f"● LISTENING :{port}")
        except (ValueError, OSError) as exc:
            self.status_var.set("● LỖI PORT")
            messagebox.showerror("Không thể khởi động Server", str(exc))

    def _restart_server(self) -> None:
        if self.server:
            self.server.stop()
        self._start_server()

    def _poll_queues(self) -> None:
        sql_mutated = False
        while not self.log_queue.empty():
            line = self.log_queue.get_nowait()
            tag = None
            if "[CONNECT]" in line or "SERVER LISTENING" in line:
                tag = "connect"
            elif "[HEARTBEAT <-" in line:
                tag = "hb"
            elif "[SQL]" in line:
                tag = "sql"
                if "INSERT" in line or "UPDATE" in line or "DELETE" in line:
                    sql_mutated = True
            elif "[RX " in line:
                tag = "rx"
            elif "[TX " in line:
                tag = "tx"
            elif "[ERROR" in line or "[DISPATCH ERR" in line or "[HEARTBEAT TIMEOUT]" in line:
                tag = "err"
            elif "[DISCONNECT]" in line:
                tag = "disconnect"
            self.log_box.configure(state="normal")
            self.log_box.insert("end", line + "\n", tag)
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        if sql_mutated:
            self._refresh_sql()

        while not self.clients_queue.empty():
            clients = self.clients_queue.get_nowait()
            self.client_count_var.set(str(len(clients)))
            cols = ("IP:Port", "Mã NV", "Họ và Tên", "Vai trò", "Heartbeat cuối", "Số nhịp", "Trạng thái")
            rows = [
                {
                    "IP:Port": c["peer"],
                    "Mã NV": c["ma_nv"],
                    "Họ và Tên": c["ho_ten"],
                    "Vai trò": c["vai_tro"],
                    "Heartbeat cuối": c["last_hb_str"],
                    "Số nhịp": c["hb_count"],
                    "Trạng thái": c["status"],
                }
                for c in clients
            ]
            self._fill_tree(self.hb_tree, rows, cols)

        self.root.after(200, self._poll_queues)

    def on_close(self) -> None:
        if self.server:
            self.server.stop()
        self.root.destroy()


def main() -> None:
    if "--cli" in sys.argv:
        srv = AttendanceSocketServer()
        srv.start()
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            srv.stop()
        return

    root = tk.Tk()
    app = ServerMonitorApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
