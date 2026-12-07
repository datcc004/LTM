"""Sinh dữ liệu phân ca tuần (lich_phan_ca) và điểm danh (diem_danh) cho tuần hiện tại.

- Bổ sung lịch phân ca từ 2026-11-30 đến 2026-12-13 (bao gồm tuần hiện tại 2026-12-07 -> 2026-12-13).
- Bổ sung dữ liệu đi làm (diem_danh) từ 2026-11-28 đến hôm nay (2026-12-07) theo lịch phân ca.
- Không xóa/ghi đè dữ liệu đã có (idempotent).

Chạy:
    python scripts/seed_current_week.py
"""
from __future__ import annotations

import datetime
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server import database

SEED = 20261207
# Mẫu phân ca đa dạng (A, C, T, AC, AT, OFF) cho từng ngày trong tuần
WEEK_PATTERNS = [
    ["A", "A", "AC", "C", "A", "OFF", "A"],
    ["C", "C", "C", "AT", "OFF", "C", "AC"],
    ["T", "T", "OFF", "T", "T", "AT", "T"],
    ["AC", "A", "A", "OFF", "C", "A", "C"],
    ["A", "C", "T", "A", "AC", "OFF", "C"],
]


def _to_time(value) -> datetime.time:
    if isinstance(value, datetime.timedelta):
        total = int(value.total_seconds())
        return datetime.time((total // 3600) % 24, (total // 60) % 60, total % 60)
    return value


def main() -> None:
    rng = random.Random(SEED)
    conn = database.get_connection()
    cur = conn.cursor()

    cur.execute("SELECT id, ten_ca, gio_bat_dau FROM ca_lam_viec ORDER BY id")
    shifts = [(sid, name, _to_time(start)) for sid, name, start in cur.fetchall()]
    shift_map: dict[str, tuple[int, datetime.time]] = {}
    for sid, name, start in shifts:
        if "Sang" in name or "Sáng" in name:
            shift_map["A"] = (sid, start)
        elif "Chieu" in name or "Chiều" in name:
            shift_map["C"] = (sid, start)
        elif "Toi" in name or "Tối" in name:
            shift_map["T"] = (sid, start)

    cur.execute("SELECT id, ma_nv FROM nhan_vien WHERE vai_tro = 'Nhan_vien' ORDER BY id")
    employees = cur.fetchall()

    # 1. Sinh lịch phân ca từ 2026-11-30 đến 2026-12-13 (2 tuần)
    cur.execute("SELECT nhan_vien_id, ca_lam_id, ngay_lam FROM lich_phan_ca WHERE ngay_lam >= '2026-11-30'")
    existing_sched = {(r[0], r[1], r[2]) for r in cur.fetchall()}

    sched_start = datetime.date(2026, 11, 30)
    sched_end = datetime.date(2026, 12, 13)
    sched_rows: list[tuple[int, int, datetime.date]] = []

    for emp_idx, (emp_id, _) in enumerate(employees):
        pattern = WEEK_PATTERNS[emp_idx % len(WEEK_PATTERNS)]
        day = sched_start
        while day <= sched_end:
            week_offset = (day - sched_start).days // 7
            code = pattern[(day.weekday() + week_offset) % 7]
            for ch in code:
                if ch in shift_map:
                    ca_id = shift_map[ch][0]
                    if (emp_id, ca_id, day) not in existing_sched:
                        sched_rows.append((emp_id, ca_id, day))
                        existing_sched.add((emp_id, ca_id, day))
            day += datetime.timedelta(days=1)

    if sched_rows:
        cur.executemany(
            "INSERT INTO lich_phan_ca (nhan_vien_id, ca_lam_id, ngay_lam) VALUES (%s, %s, %s)",
            sched_rows,
        )
        conn.commit()

    # 2. Sinh dữ liệu điểm danh từ 2026-11-28 đến hôm nay (theo lịch phân ca)
    today = datetime.date.today()
    now = datetime.datetime.now()
    att_start = datetime.date(2026, 11, 28)

    cur.execute(
        "SELECT nhan_vien_id, ca_lam_id, DATE(thoi_gian_checkin) FROM diem_danh WHERE DATE(thoi_gian_checkin) >= %s",
        (att_start,),
    )
    existing_att = {(r[0], r[1], r[2]) for r in cur.fetchall()}

    cur.execute(
        """
        SELECT p.nhan_vien_id, p.ca_lam_id, p.ngay_lam, c.gio_bat_dau
        FROM lich_phan_ca p
        JOIN ca_lam_viec c ON p.ca_lam_id = c.id
        WHERE p.ngay_lam BETWEEN %s AND %s
        ORDER BY p.ngay_lam, p.nhan_vien_id
        """,
        (att_start, today),
    )
    att_rows: list[tuple[int, int, datetime.datetime, str]] = []
    for emp_id, ca_id, ngay_lam, gio_bat_dau in cur.fetchall():
        if (emp_id, ca_id, ngay_lam) in existing_att:
            continue
        start_dt = datetime.datetime.combine(ngay_lam, _to_time(gio_bat_dau))
        if ngay_lam == today and start_dt > now:
            continue  # Chưa tới giờ ca làm hôm nay
        if rng.random() < 0.15:
            checkin_dt = start_dt + datetime.timedelta(minutes=rng.randint(3, 25))
            status = "Di_tre"
        else:
            checkin_dt = start_dt + datetime.timedelta(minutes=rng.randint(-12, 0))
            status = "Dung_gio"
        att_rows.append((emp_id, ca_id, checkin_dt, status))
        existing_att.add((emp_id, ca_id, ngay_lam))

    if att_rows:
        cur.executemany(
            "INSERT INTO diem_danh (nhan_vien_id, ca_lam_id, thoi_gian_checkin, trang_thai) VALUES (%s, %s, %s, %s)",
            att_rows,
        )
        conn.commit()

    cur.close()
    conn.close()
    print(f"Da them {len(sched_rows)} dong phan ca (2026-11-30 -> 2026-12-13) va {len(att_rows)} luot diem danh (2026-11-28 -> {today}).")


if __name__ == "__main__":
    main()
