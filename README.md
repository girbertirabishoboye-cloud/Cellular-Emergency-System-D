# Emergency Operations Command Centre — Windows development package

## Included
- `dashboard.py`: redesigned dark emergency command-centre interface.
- `backend.py`: FastAPI backend compatible with the existing API routes.
- `Cellular_Emergency_ESP32_Integrated.ino`: ESP32 + SIM800A + GPS firmware with Wi-Fi telemetry integration.
- `.env`: local development configuration with one generated shared API secret.
- `requirements.txt`: Python dependencies.

## Windows 11 setup

Open this folder in VS Code. In the PowerShell terminal:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
```

## Start the backend

Terminal 1:

```powershell
uvicorn backend:app --host 0.0.0.0 --port 8000 --reload
```

Check: http://127.0.0.1:8000/health

## Start the dashboard

Terminal 2:

```powershell
streamlit run dashboard.py
```

## ESP32 connection setup

The firmware contains the same generated local-development API key as this folder's `.env`.

Before uploading the sketch, edit these three values near the top of the `.ino` file:

```cpp
const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* API_BASE_URL = "http://YOUR_WINDOWS_LAN_IP:8000";
```

Find your Windows LAN IPv4 address using:

```powershell
ipconfig
```

Use the IPv4 address of the Wi-Fi adapter, not `127.0.0.1`. The ESP32 and Windows computer must be on the same reachable Wi-Fi/LAN. Allow Python/port 8000 through Windows Firewall on a private network if prompted.

The API secret is stored in `.env` for the backend and dashboard, and copied into the firmware for local testing. Do not publish this package or commit `.env`/the firmware containing the secret to a public repository. Generate a new secret before any shared or deployed use.

## About map keys and images

- This dashboard's Folium map uses CartoDB/OpenStreetMap map tiles; it does not require a Google Maps API key.
- Google Maps links simply open a coordinate in Google Maps and do not require an API key.
- The sample inspiration pictures shown in the chat were visual references, not image files embedded into the running dashboard. The actual dashboard is drawn by Streamlit components, charts and the live map.
- Internet access is needed for external map tiles and Google Fonts. If tiles are blocked or offline, the map background may not load.

## Important limitations

- AI Intelligence is a clearly labelled integration placeholder, not a working speech-recognition service.
- NEO-6M coordinates represent the ESP32/device location, not automatically the caller's handset location.
- Test station records must be replaced with verified authorized operational information.
- This is a development prototype, not a certified emergency dispatch system.
