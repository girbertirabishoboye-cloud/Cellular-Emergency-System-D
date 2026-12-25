# ESP32 → FastAPI → Streamlit integration

## Architecture selected for local development

- SIM800A + MTN Rwanda SIM: telephone calls, caller ID, conference call, SMS.
- ESP32 built-in Wi-Fi: telemetry transport to the Kali laptop.
- NEO-6M: GPS coordinates.
- FastAPI on Kali: receives events and device heartbeats.
- Streamlit: reads the API and refreshes the dashboard every 5 seconds.

This avoids needing the MTN GPRS APN for the first local development integration. It does require the ESP32 and Kali laptop to be on the same reachable Wi-Fi/LAN.

## A. Configure the Arduino sketch

Open `Cellular_Emergency_ESP32_Integrated.ino` and edit these values near the top:

```cpp
const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* API_BASE_URL = "http://192.168.1.100:8000";
const char* API_KEY = "CHANGE_THIS_TO_THE_SAME_SECRET_IN_DOT_ENV";
```

- Replace Wi-Fi name and password with the network credentials.
- Replace `192.168.1.100` with the Kali laptop's LAN IPv4 address.
- Set API_KEY to exactly the same value in the backend `.env`.
- Never publish Wi-Fi credentials or API keys to GitHub.

## B. Find Kali's LAN address

On Kali:

```bash
hostname -I
```

Choose the LAN address on the same network as the ESP32 (often `192.168.x.x` or `10.x.x.x`). Do not use `127.0.0.1`.

## C. Set the backend API key

In the dashboard project folder:

```bash
cp .env.example .env
nano .env
```

Set a strong secret, for example generate one with:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

Copy that exact secret into the Arduino sketch's `API_KEY` constant. Keep `.env` private.

## D. Start backend and dashboard

Terminal 1:

```bash
source .venv/bin/activate
uvicorn backend:app --host 0.0.0.0 --port 8000
```

Terminal 2:

```bash
source .venv/bin/activate
streamlit run dashboard.py
```

Allow port 8000 from the trusted local network only if Kali's firewall blocks it. Do not expose this unauthenticated development setup to the public internet.

## E. Arduino IDE libraries and board

- Select the correct ESP32 board (for example, ESP32 Dev Module).
- Install TinyGPSPlus by Mikal Hart.
- `WiFi.h` and `HTTPClient.h` are included with the ESP32 Arduino core.
- Keep the existing UART pins and modem/GPS wiring unchanged.

Upload and open Serial Monitor at 115200 baud. Expected diagnostics include Wi-Fi connection/IP and dashboard HTTP event results.

## F. Events transmitted

The integrated sketch sends events for incoming ring, answered call, GPS fix/fallback/failure, nearest contact selection, conference result, SMS result, call end, device ready, and periodic heartbeat.

HTTP requests are synchronous with short timeouts. They may introduce a brief delay in call processing. Validate call stability with controlled tests before considering operational use.

## G. Important limitations

1. The code reports the GPS position of the ESP32/NEO-6M device. It does not independently locate the caller's handset. Caller location is only represented by device GPS unless a lawful carrier-assisted location method is separately integrated.
2. The existing firmware's nearest-contact coordinates are hard-coded personal/registered contacts. They are not automatically verified police, fire, ambulance or dispatch stations. Keep these separate in operational data.
3. The dashboard map shows reported coordinates and station records; it does not prove availability, route ETA or dispatch acceptance.
4. This is a development prototype. Use consenting test calls and test phone numbers. Do not use for real emergency dispatch without security, privacy, reliability, authorization and field validation.
5. This Wi-Fi implementation is for same-network development. For remote field operation, plan a secure public endpoint (HTTPS/VPN) or add a separately tested cellular data transport. SIM800A TLS support and carrier APN settings must be verified before relying on GPRS.
