# Tomato Disease Detection — AI Server (PBL4)

Service AI nhận diện 14 nhóm trạng thái/bệnh trên lá và quả cà chua bằng **Flask + YOLOv8 (`best.pt`)**, nhận ảnh JPEG từ **ESP32-S3-CAM** thông qua **Central Server (`handshake.huyn.site`)** và **Ngrok**.

## 1. Cấu trúc thư mục

```text
PBL4_ai_server/
├── README.md                  # Hướng dẫn chạy & tích hợp API
├── .gitignore
└── ai_server/
    ├── ai_server.py           # Flask API nhận ảnh, chạy YOLOv8 và vẽ BBox
    ├── best.pt                # Trọng số mô hình YOLOv8
    └── requirements.txt       # Danh sách thư viện Python
```

## 2. Hướng dẫn chạy AI Server (Windows PowerShell + Ngrok)

1. **Cài đặt thư viện:**
   ```powershell
   cd ai_server
   pip install -r requirements.txt
   ```
2. **Đặt khóa bí mật và khởi động AI Server (Terminal 1):**
   ```powershell
   $env:JWT_SECRET_KEY = "<nhập_JWT_SECRET_KEY_của_nhóm>"
   python ai_server.py
   ```
   *(Server chạy tại `http://127.0.0.1:5000`, kiểm tra nhanh tại `GET /health`).*

3. **Mở cổng Internet bằng Ngrok (Terminal 2):**
   ```powershell
   ngrok http 5000
   ```
   Copy đường link `https://....ngrok-free.dev` ở dòng **Forwarding** gửi cho Backend.

## 3. Tài liệu tích hợp API cho Backend (`handshake.huyn.site`)

* **Inference Endpoint:** `POST <NGROK_URL>/v1/predict/image`
* **Health Check:** `GET <NGROK_URL>/health` ➔ `{"model": "best.pt", "status": "ok"}`
* **Headers bắt buộc:**
  ```http
  Authorization: Bearer <JWT_TOKEN_TU_ESP32>
  Content-Type: image/jpeg
  ngrok-skip-browser-warning: true
  ```
* **Body:** Raw binary dữ liệu ảnh JPEG từ ESP32 (hoặc `multipart/form-data` với key `image`/`file`).
* **Xác thực JWT:** Thuật toán `HS256`, dùng chung `JWT_SECRET_KEY` giữa Central Server và AI Server; payload chứa `device_id`.

### Dữ liệu trả về (`HTTP 200 OK`)
```json
{
  "image_id": "esp32_cam_01_20261130_013000",
  "device_id": "esp32_cam_01",
  "timestamp": "2026-11-30 01:30:00",
  "status": "DISEASE_DETECTED",
  "message": "Phát hiện bệnh: Leaf_Septoria",
  "diseases": ["Leaf_Septoria"],
  "detections": [
    {
      "class_id": 4,
      "disease_name": "Leaf_Septoria",
      "confidence": 0.7215,
      "is_healthy": false,
      "bbox": [110, 95, 290, 260]
    }
  ],
  "bbox_image_base64": "<chuỗi Base64 của ảnh JPEG đã vẽ khung BBox>"
}
```
* **`status`:** `"DISEASE_DETECTED"` (khung đỏ) | `"HEALTHY"` (khung xanh lá) | `"NO_OBJECT"` (không thấy lá/quả).
* **Mã lỗi:** `400` (ảnh rỗng/lỗi), `401` (thiếu/sai JWT), `405` (gọi nhầm `GET` thay vì `POST`).

Thông tin cấu hình JWT:
- Đặt `JWT_SECRET_KEY` qua biến môi trường của AI Server; không lưu khóa trong README hoặc Git.
- Chỉ dùng JWT do Central Server cấp; không commit token.
- Link AI Server: POST <dán_link_ngrok_của_bạn>/v1/predict/image

https://fanning-washbowl-unlivable.ngrok-free.dev/health
https://fanning-washbowl-unlivable.ngrok-free.dev/v1/predict/image

## Luồng gọi và trả kết quả giữa ESP32, Central Server và AI Server

* **AI Server trả về đâu?** AI Server không chủ động mở kết nối ngược sang Central Server; khi nhận request `POST /v1/predict/image`, nó xử lý ảnh và trả **JSON (`HTTP 200`)** thẳng về cho **Central Server** đã gọi tới nó.
* **Link ESP32 gửi ảnh vào Central Server:** `POST https://handshake.huyn.site/api/v1/devices/image` (ESP32 gửi ảnh kèm `Authorization: Bearer <JWT_TOKEN>`; Central Server nhận ảnh, gọi AI Server qua Ngrok, sau đó trả kết quả/lưu dữ liệu).
* **Link Central Server gọi sang AI Server (qua Ngrok):** `POST <NGROK_URL>/v1/predict/image` (Central Server gửi raw binary `image/jpeg` kèm `Authorization: Bearer <JWT_TOKEN>` và `ngrok-skip-browser-warning: true`; nhận lại JSON gồm `status`, `message`, `diseases`, `detections`, `bbox_image_base64`).
* **Link kiểm tra nhanh AI Server đang chạy:** `GET <NGROK_URL>/health` (trả về `{"model": "best.pt", "status": "ok"}`).
