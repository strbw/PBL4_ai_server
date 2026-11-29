# Hệ Thống Chẩn Đoán Bệnh Cây Cà Chua (PBL4)

Hệ thống IoT + AI tự động giám sát và phát hiện 14 nhóm trạng thái/bệnh trên lá và quả cà chua sử dụng **ESP32-S3-CAM (OV5640)** và mô hình **YOLOv8**.

---

## 1. Kiến Trúc & Luồng Hoạt Động

```text
[ESP32-S3-CAM OV5640] 
        │  POST /api/v1/devices/image (JPEG 640x480 + JWT Bearer)
        ▼
[Central Server: handshake.huyn.site]
        │  POST /v1/predict/image (Raw JPEG + JWT Bearer)
        ▼
[AI Server: Flask + YOLOv8 (best.pt) qua Ngrok]
        │  Trả về JSON (Tên bệnh, độ tin cậy, tọa độ BBox, ảnh Base64)
        ▼
[Central Server] ──► Lưu Database & Hiển thị lên Web Dashboard
```

---

## 2. Cấu Trúc Thư Mục

```text
PBL4-Tomato-AI/
├── README.md                  # Tài liệu hướng dẫn cài đặt & tích hợp API
├── .gitignore                 # Bỏ qua ảnh test, cache Python và firmware ESP32
└── ai_server/                 # Source code Server AI (Python)
    ├── ai_server.py           # Flask API nhận ảnh, chạy YOLOv8 và vẽ BBox
    ├── best.pt                # Trọng số mô hình YOLOv8 đã huấn luyện
    ├── check_server.py        # Script kiểm tra nhanh AI Server + Ngrok qua Internet
    ├── test_ai_server.py      # Script kiểm tra nhận diện với ảnh từ ESP32
    └── requirements.txt       # Danh sách thư viện Python cần thiết
```

> Mã nguồn và cấu hình ESP32 không nằm trong repository này.

---

## 3. Tài Liệu Tích Hợp API Cho Backend (`handshake.huyn.site`)

### 3.1. Thông tin Endpoint AI Server
- **URL Chẩn đoán ảnh (Inference):**
  ```text
  POST [https://fanning-washbowl-unlivable.ngrok-free.dev/v1/predict/image](https://fanning-washbowl-unlivable.ngrok-free.dev/v1/predict/image)
  ```
- **URL Kiểm tra trạng thái sống (Health Check):**
  ```text
  GET [https://fanning-washbowl-unlivable.ngrok-free.dev/health](https://fanning-washbowl-unlivable.ngrok-free.dev/health)
  ```
  *Phản hồi `200 OK`:* `{"model": "best.pt", "status": "ok"}`

> **Lưu ý về Ngrok:** Đường dẫn `.ngrok-free.dev` trên là tunnel tạm thời từ máy chạy AI. Nếu link thay đổi khi khởi động lại máy, team AI sẽ gửi lại URL mới để Backend cập nhật vào `.env` và restart Central Server.

### 3.2. Cấu hình Request từ Central Server ➔ AI Server
Khi Central Server nhận ảnh từ ESP32 tại `/api/v1/devices/image`, Backend chuyển tiếp (forward) sang AI Server theo định dạng sau:

- **Method:** `POST` *(Không dùng `GET`, AI Server sẽ chặn với mã `405 Method Not Allowed`)*
- **Headers:**
  ```http
  Authorization: Bearer <JWT_TOKEN_TU_ESP32>
  Content-Type: image/jpeg
  ngrok-skip-browser-warning: true
  ```
  *(Central Server truyền nguyên vẹn header `Authorization` từ ESP32 sang, AI Server sẽ tự giải mã `device_id` từ token này).*
- **Body:** Raw binary dữ liệu ảnh JPEG nhận từ ESP32 (không bọc JSON, không dùng `multipart/form-data`).

#### JWT và quản lý thông tin bí mật
- ESP32 gửi JWT trong header `Authorization: Bearer <JWT_TOKEN>`; Central Server chuyển tiếp header này đến AI Server.
- AI Server xác thực chữ ký JWT bằng thuật toán `HS256` và khóa `JWT_SECRET_KEY`. Khóa này phải khớp với khóa Central Server dùng để ký token; cấu hình bằng biến môi trường, không ghi khóa thật trong mã nguồn hoặc README.
- Token hợp lệ cần có claim `device_id` để AI Server gắn kết quả với thiết bị. Dùng token do Central Server cấp; không chia sẻ token thật trong tài liệu, issue, log hoặc Git.
- Trước khi chạy AI Server, thiết lập khóa trong terminal:
  ```powershell
  $env:JWT_SECRET_KEY = "<shared-secret-from-Central-Server>"
  python ai_server.py
  ```
- Các script kiểm tra cần một JWT còn hiệu lực được Central Server cấp qua biến môi trường `JWT_TOKEN`:
  ```powershell
  $env:JWT_TOKEN = "<valid-device-JWT>"
  python check_server.py
  ```
- Nếu khóa, token hoặc mật khẩu thật từng được đẩy lên Git, xóa chúng khỏi lịch sử không thu hồi chúng: hãy thu hồi/đổi thông tin đó tại nơi phát hành trước khi dùng lại.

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

**Giải thích các trường dữ liệu:**
- `status`:
  - `"DISEASE_DETECTED"`: Phát hiện có bệnh (khung BBox vẽ màu **đỏ**).
  - `"HEALTHY"`: Cây/lá/quả khỏe mạnh (khung BBox vẽ màu **xanh lá**).
  - `"NO_OBJECT"`: Không phát hiện lá hoặc quả cà chua trong ảnh (`detections: []`).
- `diseases`: Danh sách tên bệnh không trùng lặp trong ảnh.
- `bbox_image_base64`: Chuỗi Base64 chuẩn JPEG (Frontend hiển thị bằng cách thêm tiền tố `data:image/jpeg;base64,`).

### 3.4. Các mã lỗi HTTP khác
- `400 Bad Request`: Body rỗng hoặc dữ liệu gửi sang không phải ảnh hợp lệ.
- `401 Unauthorized`: Thiếu header `Authorization` hoặc sai chữ ký `JWT_TOKEN`.
- `405 Method Not Allowed`: Gọi nhầm phương thức `GET` thay vì `POST`.

### 3.5. Checklist xử lý lỗi `HTTP 502 Bad Gateway`
Nếu ESP32 gửi ảnh lên `handshake.huyn.site/api/v1/devices/image` và nhận về `HTTP 502`, Backend kiểm tra 3 mục sau:
1. Đảm bảo tiến trình ứng dụng Central Server đang chạy (không bị dừng/treo).
2. Cập nhật đúng URL `https://fanning-washbowl-unlivable.ngrok-free.dev/v1/predict/image` với phương thức **`POST`** và header **`ngrok-skip-browser-warning: true`**.
3. **Restart lại service Central Server** sau khi lưu cấu hình mới.

---

## 4. Hướng Dẫn Chạy AI Server (Local + Ngrok)

1. **Cài đặt thư viện:**
   ```bash
   cd ai_server
   pip install -r requirements.txt
   ```
2. **Thiết lập khóa JWT và khởi động Server AI (Terminal 1):**
   ```powershell
   $env:JWT_SECRET_KEY = "<shared-secret-from-Central-Server>"
   python ai_server.py
   ```
3. **Mở cổng Internet bằng Ngrok (Terminal 2):**
   ```bash
   ngrok http 5000
   ```
4. **Kiểm tra thông luồng toàn bộ hệ thống AI (Terminal 3):**
   ```bash
   python check_server.py
   ```
   *Nếu báo `HTTP 200`, copy đường dẫn `https://.../v1/predict/image` được in ra để gửi cho Backend.*
