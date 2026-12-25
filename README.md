# Cellular Emergency System — API + Streamlit Dashboard

This is a dashboard/backend starter built around the supplied ESP32 + SIM800A + NEO-6M firmware.

## What is included

- FastAPI backend with SQLite persistence.
- Event ingestion endpoint for emergency-call/GPS telemetry.
- Device heartbeat endpoint.
- Emergency station register.
- Streamlit dashboard with auto-refresh, incident table, CSV export, and Folium map.
- Clearly labelled manual test-event facility.

## Important: current Arduino sketch does not yet transmit telemetry to this API

The supplied sketch currently handles calls, GPS, contact selection, conference calling, and SMS locally on the ESP32. It does not issue an HTTP request to a server. Therefore, the dashboard will show live data only after a telemetry sender is added to the firmware and the device can reach a publicly accessible backend.

The SIM800A can provide cellular data where GPRS service and the carrier APN are available, but the exact APN and reliable HTTP/TLS configuration depend on the SIM/network and deployment. Do not assume localhost is reachable from the ESP32.

## 1. Install

Use Python 3.10+.

```bash
python -m venv .venv
# Linux / Kali:
source .venv/bin/activate
# Windows:
# .venv\\Scripts\\activate

pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`. Set a long random API_KEY and keep it secret.

## 2. Start backend

```bash
uvicorn backend:app --host 0.0.0.0 --port 8000 --reload
```

Open `http://127.0.0.1:8000/docs` to inspect the API.

## 3. Start dashboard (new terminal)

```bash
streamlit run dashboard.py
```

## 4. Test data flow

With the backend running, in another terminal:

```bash
python test_sender.py
```

The event should appear in the dashboard within approximately five seconds.

## API contract for ESP32 telemetry

Send JSON to `POST /api/events` with header `X-API-Key: YOUR_SECRET`.

Example payload:

```json
{
  "event_type": "INCOMING_CALL_ANSWERED",
  "caller_number": "+2507XXXXXXXX",
  "latitude": -1.950000,
  "longitude": 30.060000,
  "gps_valid": true,
  "gps_source": "NEO-6M",
  "nearest_contact_name": "Contact 1",
  "nearest_contact_phone": "+2507XXXXXXXX",
  "distance_km": 1.25,
  "call_status": "active",
  "message": "Caller answered; GPS acquired.",
  "device_id": "ESP32-01"
}
```

For device status, send `POST /api/device/heartbeat`:

```json
{
  "device_id": "ESP32-01",
  "status": "online",
  "latitude": -1.950000,
  "longitude": 30.060000
}
```

## Data and safety notes

- The station records seeded in the database are TEST examples. Replace them with verified, authorized station information before use.
- The supplied Arduino contacts are personal/registered contacts, not automatically verified emergency-service dispatch units. Keep those concepts separate in the database and dashboard.
- Never expose the API publicly over plain HTTP with real caller information. Use HTTPS, authentication, rate limiting, firewall rules, and access controls before handling real calls.
- This is a development prototype, not a certified emergency dispatch service. Test only with consenting numbers and controlled test calls.
- Do not store or display real caller data unless you have legal authority and appropriate privacy/security safeguards.
