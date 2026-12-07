"""Minimal client showing the calls the app will actually make.

    python examples/client.py http://127.0.0.1:8000 path/to/meal.jpg
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path


def post_json(base: str, path: str, payload: dict) -> dict:
    request = urllib.request.Request(
        base + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())


def post_image(base: str, path: str, image_path: str, fields: dict | None = None) -> dict:
    boundary = "----healthylife"
    body = b""
    for key, value in (fields or {}).items():
        body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode()
    data = Path(image_path).read_bytes()
    body += (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{Path(image_path).name}\"\r\n"
        "Content-Type: image/jpeg\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        base + path, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read())


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    print("health:", json.dumps(post_json(base, "/v1/plan/targets", {
        "weight_kg": 82, "height_cm": 178, "age_years": 22, "goal": "lose"}), ensure_ascii=False)[:200])
    print("water:", json.dumps(post_json(base, "/v1/water/target", {
        "weight_kg": 82, "age_years": 22, "sex": "male", "temperature_c": 32}), ensure_ascii=False)[:200])
    print("chat:", post_json(base, "/v1/chat", {"message": "الكشري كام سعرة؟"})["reply"][:120])
    if len(sys.argv) > 2:
        result = post_image(base, "/v1/food/analyze", sys.argv[2], {"grams": "450"})
        print("food:", result["dish"]["name_en"], result["nutrition"])
