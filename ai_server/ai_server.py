import base64
import datetime
import os
from functools import wraps
import cv2
import jwt
import numpy as np
from flask import Flask, request, jsonify, g
from ultralytics import YOLO

app = Flask(__name__)

# ================= CẤU HÌNH KHỚP CENTRAL SERVER =================
JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY")
if not JWT_SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY environment variable must be set.")
JWT_ALGORITHM = "HS256"

MODEL_PATH = "best.pt"
model = YOLO(MODEL_PATH)

# Ngưỡng tối ưu từ biểu đồ ảnh mờ ESP32-CAM (bản V4)
CLASS_THRESHOLDS = {
    "Fruit_Bacterial_Spot": 0.20,
    "Fruit_Anthracnose": 0.30,
    "Leaf_Yellow Leaf Curl Virus": 0.32,
    "Leaf_Healthy": 0.35,
    "Leaf_Septoria": 0.45,
    "Fruit_Spotted wilt Virus": 0.50,
    "Fruit_Blossom end rot": 0.55,
    "Fruit_Healthy Tomato": 0.65,
}
DEFAULT_CONF = 0.40
MIN_PREDICT_CONF = min(DEFAULT_CONF, *CLASS_THRESHOLDS.values())
# ================================================================


def require_jwt(f):
    """Xác thực JWT Token từ Central Server và lấy device_id."""
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"error": "Thiếu header Authorization: Bearer <token>"}), 401

        token = auth_header.split(" ", 1)[1].strip()
        try:
            payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
            g.device_id = payload.get("device_id", "unknown_device")
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token đã hết hạn"}), 401
        except jwt.InvalidTokenError as e:
            return jsonify({"error": f"Token không hợp lệ: {str(e)}"}), 401

        return f(*args, **kwargs)
    return decorated


@app.route("/health", methods=["GET"])
def health_check():
    """Endpoint kiểm tra nhanh xem Server AI đang sống hay không."""
    return jsonify({"status": "ok", "model": MODEL_PATH}), 200


@app.route("/v1/predict/image", methods=["POST"])
@require_jwt
def predict_image():
    # 1. Nhận ảnh Raw Binary (Content-Type: image/jpeg) từ Central Server
    raw_bytes = request.data
    if not raw_bytes:
        file = request.files.get("image") or request.files.get("file")
        if file is not None:
            raw_bytes = file.read()

    if not raw_bytes:
        return jsonify({"error": "Không tìm thấy dữ liệu ảnh trong body"}), 400

    img_arr = np.frombuffer(raw_bytes, np.uint8)
    frame = cv2.imdecode(img_arr, cv2.IMREAD_COLOR)
    if frame is None:
        return jsonify({"error": "Dữ liệu không phải ảnh JPEG hợp lệ"}), 400

    # 2. Chạy suy luận YOLOv8n V4
    results = model.predict(frame, imgsz=640, conf=MIN_PREDICT_CONF, verbose=False)[0]
    detections = []

    for box in results.boxes:
        cls_id = int(box.cls[0])
        conf = float(box.conf[0])
        cls_name = model.names[cls_id]

        if conf < CLASS_THRESHOLDS.get(cls_name, DEFAULT_CONF):
            continue

        x1, y1, x2, y2 = map(int, box.xyxy[0])
        if (x2 - x1) < 35 or (y2 - y1) < 35:
            continue

        is_healthy = "Healthy" in cls_name
        detections.append({
            "class_id": cls_id,
            "disease_name": cls_name,
            "confidence": round(conf, 4),
            "is_healthy": is_healthy,
            "bbox": [x1, y1, x2, y2],
        })

        # Vẽ khung BBox lên ảnh
        color = (0, 255, 0) if is_healthy else (0, 0, 255)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        label = f"{cls_name}: {conf:.2f}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
        cv2.rectangle(frame, (x1, max(0, y1 - th - 8)), (x1 + tw + 4, y1), color, -1)
        cv2.putText(frame, label, (x1 + 2, max(14, y1 - 4)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)

    # 3. Đóng gói kết quả kèm thời gian thực & mã ảnh duy nhất
    now = datetime.datetime.now()
    device_id = getattr(g, "device_id", "unknown_device")
    image_id = f"{device_id}_{now.strftime('%Y%m%d_%H%M%S')}"
    timestamp_str = now.strftime("%Y-%m-%d %H:%M:%S")

    diseases_found = sorted({d["disease_name"] for d in detections if not d["is_healthy"]})

    if diseases_found:
        status = "DISEASE_DETECTED"
        message = f"Phát hiện bệnh: {', '.join(diseases_found)}"
    elif detections:
        status = "HEALTHY"
        message = "Cây/quả cà chua khỏe mạnh"
    else:
        status = "NO_OBJECT"
        message = "Không phát hiện lá hoặc quả cà chua trong ảnh"

    # 4. Mã hóa ảnh đã vẽ khung BBox thành Base64
    _, buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    bbox_image_b64 = base64.b64encode(buffer).decode("utf-8")

    return jsonify({
        "image_id": image_id,
        "device_id": device_id,
        "timestamp": timestamp_str,
        "status": status,
        "message": message,
        "diseases": diseases_found,
        "detections": detections,
        "bbox_image_base64": bbox_image_b64,
    }), 200


if __name__ == "__main__":
    print("AI Server dang chay tai: http://0.0.0.0:5000/v1/predict/image")
    app.run(host="0.0.0.0", port=5000, debug=False)