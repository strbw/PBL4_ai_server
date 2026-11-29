import base64
import os
import requests

# Điền đúng IP của ESP32-S3 in ở dòng [WEB] Open: http://... trong Serial Monitor
ESP32_IP = "http://192.168.100.125"

SAVE_RAW_PATH = "anh_test.jpg"
OUTPUT_PATH = "result_bbox.jpg"
TOKEN = os.environ.get("JWT_TOKEN")
if not TOKEN:
    raise RuntimeError("Set the JWT_TOKEN environment variable before running this test.")


def get_predict_url():
    tunnels = requests.get("http://127.0.0.1:4040/api/tunnels", timeout=2).json()["tunnels"]
    public_url = next(t["public_url"] for t in tunnels if t["public_url"].startswith("https://"))
    return f"{public_url}/v1/predict/image"


# 1. Tự động gọi ESP32 chụp 1 tấm ảnh mới nhất
print(f"[1/2] Dang lay anh truc tiep tu ESP32 ({ESP32_IP}/preview)...")
cam_resp = requests.get(f"{ESP32_IP}/preview", timeout=10)
cam_resp.raise_for_status()
img_bytes = cam_resp.content

with open(SAVE_RAW_PATH, "wb") as f:
    f.write(img_bytes)

# 2. Gửi thẳng sang Server AI qua Ngrok để chẩn đoán bệnh
url = get_predict_url()
headers = {
    "Authorization": f"Bearer {TOKEN}",
    "Content-Type": "image/jpeg",
    "ngrok-skip-browser-warning": "true",
}

print("[2/2] Dang gui anh qua AI Server chan doan...")
resp = requests.post(url, headers=headers, data=img_bytes, timeout=30)

if resp.status_code == 200:
    data = resp.json()
    with open(OUTPUT_PATH, "wb") as out:
        out.write(base64.b64decode(data["bbox_image_base64"]))

    print("\n================ KET QUA CHAN DOAN ================")
    print(f"Thoi gian  : {data['timestamp']}")
    print(f"Trang thai : {data['status']}")
    print(f"Ket luan   : {data['message']}")
    if data["detections"]:
        for d in data["detections"]:
            print(f"  - {d['disease_name']} (Do tin cay: {d['confidence'] * 100:.1f}%)")
    else:
        print("  - Khong phat hien la hoac qua ca chua nao trong anh.")
    print("===================================================\n")

    import os
    os.startfile(OUTPUT_PATH)
else:
    print(f"[LOI HTTP {resp.status_code}]: {resp.text}")