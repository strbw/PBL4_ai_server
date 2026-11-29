# Hệ Thống Chẩn Đoán Bệnh Cây Cà Chua — AI Server (PBL4)

Service AI nhận diện 14 nhóm trạng thái/bệnh trên lá và quả cà chua bằng **Flask + YOLOv8 (`best.pt`)**, nhận ảnh JPEG từ **ESP32-S3-CAM (OV5640)** thông qua **Central Server (`handshake.huyn.site`)**.

---

## 1. Kiến Trúc & Luồng Hoạt Động

```text
[ESP32-S3-CAM OV5640]
        │  POST /api/v1/devices/image (JPEG 640x480 + JWT Bearer)
        ▼
[Central Server: handshake.huyn.site]
        │  POST /v1/predict/image (Raw JPEG + JWT Bearer)
        ▼
[AI Server: Flask + YOLOv8 (best.pt)]
        │  Trả về JSON (status, diseases, detections, bbox_image_base64)
        ▼
[Central Server] ──► Lưu Database & Hiển thị lên Web Dashboard
```

---

## 2. Cấu Trúc Thư Mục

```text
PBL4_ai_server/
├── README.md                  # Tài liệu cài đặt, chạy trên Windows & tích hợp API
├── .gitignore                 # Bỏ qua ảnh test, cache Python và biến môi trường
└── ai_server/                 # Source code Server AI (Python)
    ├── ai_server.py           # Flask API nhận ảnh, chạy YOLOv8 và vẽ BBox
    ├── best.pt                # Trọng số mô hình YOLOv8 đã huấn luyện
    ├── check_server.py        # Script kiểm tra nhanh AI Server + Ngrok qua Internet
    ├── test_ai_server.py      # Script kiểm tra nhận diện với ảnh từ ESP32
    └── requirements.txt       # Danh sách thư viện Python cần thiết
```

> Mã nguồn và cấu hình phần cứng ESP32-S3-CAM không nằm trong repository này.

---

## 3. Tài Liệu Tích Hợp API Cho Backend (`handshake.huyn.site`)

### 3.1. Thông tin Endpoint AI Server

Tùy theo việc AI Server chạy chung máy hay khác máy với Central Server, `<AI_BASE_URL>` là:
- **Chạy chung máy Windows với Central Server (Khuyên dùng):** `http://127.0.0.1:5000`
- **Chạy khác máy qua Ngrok (Test/Demo):** `https://fanning-washbowl-unlivable.ngrok-free.dev` *(URL thay đổi mỗi khi khởi động lại Ngrok)*

Các endpoint của AI Server:
- **Chẩn đoán ảnh (Inference):**
  ```text
  POST <AI_BASE_URL>/v1/predict/image
  ```
- **Kiểm tra trạng thái sống (Health Check):**
  ```text
  GET <AI_BASE_URL>/health
  ```
  *Phản hồi `HTTP 200 OK`:* `{"model": "best.pt", "status": "ok"}`

### 3.2. Cấu hình Request từ Central Server ➔ AI Server

Khi Central Server nhận ảnh từ ESP32 tại `/api/v1/devices/image`, Backend chuyển tiếp (forward) sang AI Server theo định dạng sau:

- **Method:** `POST` *(Không dùng `GET`, AI Server sẽ chặn với mã `405 Method Not Allowed`)*
- **Headers:**
  ```http
  Authorization: Bearer <JWT_TOKEN_TU_ESP32>
  Content-Type: image/jpeg
  ngrok-skip-browser-warning: true
  ```
  - Central Server truyền nguyên vẹn header `Authorization` từ ESP32 sang để AI Server xác thực và đọc `device_id`.
  - Header `ngrok-skip-browser-warning: true` bắt buộc khi gọi qua Ngrok Free (gọi nội bộ `127.0.0.1` vẫn giữ nguyên được, không ảnh hưởng).
- **Body:** Raw binary dữ liệu ảnh JPEG nhận từ ESP32 (không bọc JSON, không dùng `multipart/form-data`).

#### Xác thực JWT & quản lý thông tin bí mật
- AI Server xác thực chữ ký JWT bằng thuật toán `HS256` và biến môi trường **`JWT_SECRET_KEY`**. Khóa này **phải trùng khớp** với khóa Central Server dùng để ký token.
- Payload trong JWT cần có trường `device_id` (ví dụ `{"device_id": "esp32"}`) để AI Server gắn kết quả vào đúng thiết bị.
- Không lưu `JWT_SECRET_KEY` hoặc `JWT_TOKEN` thật trong mã nguồn, README hoặc log trên Git; trao đổi riêng giữa team AI và Backend.

### 3.3. Dữ liệu JSON AI Server trả về (`HTTP 200 OK`)

```json
{
  "image_id": "esp32_20261129_235500",
  "device_id": "esp32",
  "timestamp": "2026-11-29 23:55:00",
  "status": "DISEASE_DETECTED",
  "message": "Phát hiện bệnh: Leaf_Septoria",
  "diseases": [
    "Leaf_Septoria"
  ],
  "detections": [
    {
      "class_id": 4,
      "disease_name": "Leaf_Septoria",
      "confidence": 0.7215,
      "is_healthy": false,
      "bbox": [110, 95, 290, 260]
    }
  ],
  "bbox_image_base64": "<chuỗi Base64 của ảnh JPEG đã vẽ khung khoanh vùng BBox>"
}
```

**Ý nghĩa các trường chính:**
- `status`:
  - `"DISEASE_DETECTED"`: Phát hiện có bệnh (khung BBox vẽ màu **đỏ**).
  - `"HEALTHY"`: Cây/lá/quả khỏe mạnh (khung BBox vẽ màu **xanh lá**).
  - `"NO_OBJECT"`: Không phát hiện lá hoặc quả cà chua trong ảnh (`detections: []`).
- `diseases`: Danh sách tên bệnh không trùng lặp trong ảnh.
- `bbox_image_base64`: Chuỗi Base64 chuẩn JPEG (Frontend hiển thị bằng cách thêm tiền tố `data:image/jpeg;base64,`).

### 3.4. Các mã lỗi HTTP từ AI Server
- `400 Bad Request`: Body rỗng hoặc dữ liệu gửi sang không phải ảnh JPEG hợp lệ.
- `401 Unauthorized`: Thiếu header `Authorization`, token hết hạn hoặc lệch `JWT_SECRET_KEY`.
- `405 Method Not Allowed`: Gọi nhầm phương thức `GET` thay vì `POST`.

### 3.5. Checklist xử lý lỗi `HTTP 502 Bad Gateway`
Nếu ESP32 gửi ảnh lên `handshake.huyn.site/api/v1/devices/image` và nhận về `HTTP 502`, Backend kiểm tra 3 mục sau:
1. Kiểm tra Central Server và AI Server đều đang chạy (test `GET /health`).
2. Xác nhận URL đích (`http://127.0.0.1:5000/v1/predict/image` nếu chạy chung máy, hoặc link Ngrok mới nhất kèm header `ngrok-skip-browser-warning: true` nếu gọi qua Ngrok) và phương thức phải là **`POST`**.
3. **Restart lại Central Server** sau khi cập nhật `.env` hoặc cấu hình mới.

---

## 4. Hướng Dẫn Build & Chạy AI Server Trên Windows (PowerShell)

**Yêu cầu:** Python 3.10 trở lên (đã tích *Add Python to PATH*).

### Bước 1: Kéo code & cài đặt thư viện
Mở **PowerShell** (hoặc Terminal trong VS Code) và chạy:

```powershell
git clone [https://github.com/strbw/PBL4_ai_server.git](https://github.com/strbw/PBL4_ai_server.git)
cd PBL4_ai_server\ai_server

# (Khuyên dùng) Tạo môi trường ảo để tránh xung đột thư viện
python -m venv venv
.\venv\Scripts\Activate.ps1

# Nếu máy không có GPU NVIDIA, cài PyTorch bản CPU trước cho nhẹ:
pip install torch torchvision --index-url [https://download.pytorch.org/whl/cpu](https://download.pytorch.org/whl/cpu)

# Cài các thư viện cần thiết:
pip install -r requirements.txt
```

### Bước 2: Khởi động AI Server (Terminal 1)
Thiết lập `JWT_SECRET_KEY` (khớp với Central Server) và chạy cổng `5000`:

```powershell
$env:JWT_SECRET_KEY = "<shared-secret-from-Central-Server>"
python ai_server.py
```

*(Kiểm tra nhanh server đã lên bằng cách mở trình duyệt vào `http://127.0.0.1:5000/health` — trả về `{"model": "best.pt", "status": "ok"}` là thành công).*

- **Nếu Central Server chạy chung máy Windows này:** Backend gọi thẳng `POST http://127.0.0.1:5000/v1/predict/image`, xong ở đây (không cần chạy Bước 3).

### Bước 3: Mở cổng Internet bằng Ngrok (Chỉ cần nếu chạy khác máy)
1. **Terminal 2:** Bật Ngrok trỏ vào cổng `5000`:
   ```powershell
   ngrok http 5000
   ```
2. **Terminal 3:** Kiểm tra thông luồng qua Internet và lấy đường link gửi cho Backend:
   ```powershell
   $env:JWT_TOKEN = "<valid-device-JWT>"
   python check_server.py
   ```
   *Nếu báo `HTTP 200`, copy đường dẫn `https://.../v1/predict/image` in ra ở Terminal để cấu hình vào Central Server.*
