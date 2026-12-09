"""Kiểm thử nhanh luồng Client-Server TCP Socket + MySQL (không ghi bẩn dữ liệu điểm danh)."""
from __future__ import annotations

import base64
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from client.client_app import SocketClient
from server.server_socket import AttendanceSocketServer


def main() -> None:
    logs: list[str] = []
    srv = AttendanceSocketServer(host="127.0.0.1", port=15000, on_log=logs.append)
    srv.start()
    time.sleep(0.2)

    cli = SocketClient()
    try:
        cli.connect("127.0.0.1", 15000)

        # 1. PING & HEARTBEAT
        r_ping = cli.request({"action": "PING"})
        assert r_ping["ok"] is True and r_ping["message"] == "PONG", r_ping

        r_hb = cli.request({"action": "HEARTBEAT", "ma_nv": "NV01", "ho_ten": "Test", "vai_tro": "Nhan_vien"})
        assert r_hb["ok"] is True and r_hb["message"] == "HEARTBEAT_ACK", r_hb

        # 2. LOGIN sai mật khẩu
        r_bad = cli.request({"action": "LOGIN", "ma_nv": "NV01", "mat_khau": "wrong"})
        assert r_bad["ok"] is False, r_bad

        # 3. LOGIN nhân viên NV01
        r_nv = cli.request({"action": "LOGIN", "ma_nv": "NV01", "mat_khau": "123456"})
        assert r_nv["ok"] is True and r_nv["data"]["ma_nv"] == "NV01", r_nv
        nv_id = r_nv["data"]["id"]

        # 4. Lịch & lịch sử cá nhân
        r_sched = cli.request({"action": "GET_MY_SCHEDULE", "nhan_vien_id": nv_id})
        assert r_sched["ok"] is True and len(r_sched["data"]["rows"]) == 1, r_sched

        r_hist = cli.request({"action": "GET_MY_HISTORY", "nhan_vien_id": nv_id})
        assert r_hist["ok"] is True, r_hist

        # 5. CHECKIN với ảnh trống -> kiểm tra gói tin ảnh + Haar Cascade trả về thông báo hợp lệ
        blank = np.zeros((120, 120, 3), dtype=np.uint8)
        _, buf = cv2.imencode(".jpg", blank)
        r_chk = cli.request({
            "action": "CHECKIN",
            "nhan_vien_id": nv_id,
            "ma_nv": "NV01",
            "ho_ten": r_nv["data"]["ho_ten"],
            "image_b64": base64.b64encode(buf.tobytes()).decode("ascii"),
        })
        assert r_chk["ok"] is False, r_chk

        # 6. LOGIN quản lý QL01 & lấy danh sách nhân viên
        r_ql = cli.request({"action": "LOGIN", "ma_nv": "QL01", "mat_khau": "123456"})
        assert r_ql["ok"] is True and r_ql["data"]["vai_tro"] == "Quan_ly", r_ql

        r_emp = cli.request({"action": "GET_EMPLOYEES"})
        assert r_emp["ok"] is True and len(r_emp["data"]) >= 1, r_emp

        print("ALL SOCKET FLOW CHECKS PASSED")
        for line in logs:
            print(" ", line)
    finally:
        cli.close()
        srv.stop()


if __name__ == "__main__":
    main()
