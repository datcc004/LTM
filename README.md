# 🎡 Hệ Thống Điểm Danh Nhân Sự KIDS PARK (Client-Server TCP Socket)

Ứng dụng **Client-Server standalone** giao tiếp trực tiếp qua **TCP Socket thuần** (không sử dụng HTTP/HTTPS, API hay giao thức web), hỗ trợ điểm danh khuôn mặt bằng camera laptop và quản lý lịch phân ca tuần với MySQL.

## 🏗️ Kiến trúc & Cấu trúc thư mục
```text
KIDS_PARK_Attendance/
├── server/                     # Phân hệ Server
│   ├── server_socket.py        # TCP Socket Server (hiển thị IP/Port, tiếp nhận kết nối, xử lý gói tin)
│   └── database.py             # Mô-đun truy xuất & xử lý CSDL MySQL (kids_park_db)
├── client/                     # Phân hệ Client (Desktop Standalone)
│   └── client_app.py           # Giao diện Tkinter + Camera Laptop + TCP Socket Client
├── common/                     # Mô-đun dùng chung
│   ├── config.py               # Cấu hình kết nối MySQL
│   └── net_protocol.py         # Giao thức đóng/mở gói tin TCP (4-byte length prefix + JSON)
├── models/
│   └── haarcascade_frontalface_default.xml  # Mô hình nhận diện khuôn mặt OpenCV
├── sql/
│   └── kids_park_db.sql        # Kịch bản khởi tạo CSDL MySQL
├── scripts/
│   ├── seed_attendance_2026.py # Sinh dữ liệu điểm danh mẫu năm 2026
│   └── seed_current_week.py    # Sinh lịch phân ca & điểm danh tuần hiện tại
├── tests/
│   └── test_socket_flow.py     # Kiểm thử tự động luồng Client-Server TCP Socket + MySQL
├── docs/                       # Tài liệu báo cáo
└── requirements.txt            # Thư viện Python phụ thuộc
```

## ✨ Chức năng theo phân hệ
- **TCP Socket Server (`server/server_socket.py`):**
  - Bind địa chỉ IP & Port (`0.0.0.0:5000`), hiển thị IP LAN / Localhost.
  - Tiếp nhận đa kết nối Client (`threading`), ghi nhận log từng gói tin RX/TX và kích thước bytes.
  - Xác thực tài khoản, phát hiện & đối chiếu khuôn mặt bằng OpenCV Haar Cascade, truy xuất MySQL.
- **Desktop Client Nhân viên (`client/client_app.py`):**
  - Kết nối tới `IP:Port` của Server qua TCP Socket.
  - Mở camera laptop, chụp ảnh gửi gói tin qua socket để đăng ký khuôn mặt lần đầu hoặc điểm danh ca làm.
  - Xem lịch phân ca tuần và lịch sử điểm danh cá nhân.
- **Desktop Client Quản lý (`client/client_app.py`):**
  - Quản lý nhân sự (xem, thêm, xóa nhân viên).
  - Phân ca tuần theo ma trận (`A`, `C`, `T`, `AC`, `AT`, `OFF`).
  - Tra cứu lịch sử chấm công toàn hệ thống & bảng công theo tháng.

## 🕒 Quy ước mã ca làm việc
| Mã ca | Ý nghĩa | Khung giờ |
| :--- | :--- | :--- |
| **A** | Ca Sáng | 08:00 – 17:00 |
| **C** | Ca Chiều | 13:00 – 22:00 |
| **T** | Ca Tối | 22:00 – 06:00 |
| **AC** | Ca gộp Sáng + Chiều | 08:00 – 22:00 |
| **AT** | Ca gộp Sáng + Tối | 08:00 – 17:00 & 22:00 – 06:00 |
| **OFF** | Ngày nghỉ | — |

## ⚙️ Hướng dẫn cài đặt & Chạy ứng dụng
1. Cài đặt thư viện:
   ```powershell
   pip install -r requirements.txt
   ```
2. Khởi tạo CSDL MySQL từ `sql/kids_park_db.sql` và kiểm tra cấu hình trong `common/config.py`.
3. Khởi chạy **Server** (Terminal 1):
   ```powershell
   python server/server_socket.py
   ```
4. Khởi chạy **Client** (Terminal 2):
   ```powershell
   python client/client_app.py
   ```

## 🔐 Tài khoản mẫu
- **Quản lý:** `QL01` | Mật khẩu: `123456`
- **Nhân viên:** `NV01` ~ `NV15` | Mật khẩu: `123456`
