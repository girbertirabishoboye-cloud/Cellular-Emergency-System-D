"""Send a clearly labelled sample event to verify the API and dashboard."""
import os
import requests

BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
KEY = os.getenv("API_KEY", "change-this-to-a-long-random-secret")

payload = {
    "event_type": "TEST_EMERGENCY_EVENT",
    "caller_number": "TEST-CALLER",
    "latitude": -1.950000,
    "longitude": 30.060000,
    "gps_valid": True,
    "gps_source": "SIMULATED_TEST",
    "nearest_contact_name": "Test Contact",
    "nearest_contact_phone": "0783003109",
    "distance_km": 1.25,
    "call_status": "test_only",
    "message": "Test record only; not a real emergency.",
    "device_id": "ESP32-TEST"
}
response = requests.post(
    f"{BASE}/api/events",
    headers={"X-API-Key": KEY},
    json=payload,
    timeout=10,
)
print(response.status_code, response.text)
response.raise_for_status()
