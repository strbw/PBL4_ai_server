import os
import cv2
import numpy as np
import requests

TOKEN = os.environ.get("JWT_TOKEN")
if not TOKEN:
    raise RuntimeError("Set the JWT_TOKEN environment variable before running this check.")

# 1. Kiểm tra Server AI nội bộ (port 5000)
try:
    r_local = requests.get("http://127.0.0.1:5000/health", timeout=3)
    print("[1/3] Server AI (Local):", r_local.json())
except Exception as e:
    print("[LOI] ai_server.py chua bat! Hay chay 'python ai_server.py' truoc.", e)
    raise SystemExit(1)

# 2. Tự động lấy link public mới nhất từ Ngrok (cổng quản lý 4040)
try:
    tunnels = requests.get("http://127.0.0.1:4040/api/tunnels", timeout=3).json()["tunnels"]
    public_url = next(t["public_url"] for t in tunnels if t["public_url"].startswith("https://"))
    predict_url = f"{public_url}/v1/predict/image"
    print("[2/3] Ngrok dang mo:", public_url)
except Exception as e:
    print("[LOI] Ngrok chua bat! Hay chay 'ngrok http 5000' o tab khac.", e)
    raise SystemExit(1)

# 3. Gửi thử ảnh + JWT Token qua đường link Internet của Ngrok
dummy_img = np.zeros((480, 640, 3), dtype=np.uint8)
_, jpg_buf = cv2.imencode(".jpg", dummy_img)

headers = {
    "Authorization": f"Bearer {TOKEN}",
    "Content-Type": "image/jpeg",
    "ngrok-skip-browser-warning": "true",
}
r_pub = requests.post(predict_url, headers=headers, data=jpg_buf.tobytes(), timeout=15)

if r_pub.status_code == 200:
    res_json = r_pub.json()
    print(f"[3/3] Test qua Internet THANH CONG (HTTP 200) -> Status: {res_json['status']}")
    print("\n>>> Copy link nay gui cho Central Server:")
    print(predict_url)
else:
    print(f"[LOI] Ngrok phan hoi ma {r_pub.status_code}: {r_pub.text}")