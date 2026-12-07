"""Giao thức đóng gói / giải gói tin TCP Socket thuần (4-byte length prefix + JSON)."""
from __future__ import annotations

import json
import socket
import struct
from typing import Any


def get_local_ip() -> str:
    """Lấy địa chỉ IP LAN hiện tại của máy (fallback 127.0.0.1)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def _recv_exact(sock: socket.socket, n: int) -> bytes | None:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf.extend(chunk)
    return bytes(buf)


def send_packet(sock: socket.socket, payload: dict[str, Any]) -> int:
    """Đóng gói dict thành JSON UTF-8 kèm header 4-byte độ dài và gửi qua TCP socket."""
    body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
    header = struct.pack(">I", len(body))
    sock.sendall(header + body)
    return len(header) + len(body)


def recv_packet(sock: socket.socket) -> tuple[dict[str, Any] | None, int]:
    """Đọc 1 gói tin hoàn chỉnh từ TCP socket. Trả về (payload, total_bytes)."""
    header = _recv_exact(sock, 4)
    if header is None:
        return None, 0
    (length,) = struct.unpack(">I", header)
    if length > 20 * 1024 * 1024:
        raise ValueError(f"Gói tin quá lớn: {length} bytes")
    body = _recv_exact(sock, length)
    if body is None:
        return None, 0
    return json.loads(body.decode("utf-8")), 4 + length
