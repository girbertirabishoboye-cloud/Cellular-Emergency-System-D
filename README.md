# Cellular Emergency System — Development

This repository contains the existing ESP32 + SIM800A + NEO-6M call-handling firmware, FastAPI backend, and Streamlit emergency operations dashboard.

## Security first

- The previously committed `.env` and firmware API credential must be treated as compromised.
- Create a **new** random API key locally. Do not reuse the old value and do not paste the new value into GitHub, issues, or chat.
- The backend now refuses to start unless `API_KEY` is configured and contains at least 32 characters.
- Keep `.env` and `secrets.h` local only. Both are excluded by `.gitignore`.
- The firmware includes a local `secrets.h`; create it by copying `secrets.example.h` and setting your Wi-Fi name, Wi-Fi password, computer LAN IP, and the same new API key used by the backend.
- Deleting `.env` from the current branch does not erase earlier Git history. The old key must be rotated; history cleanup is a separate coordinated operation.

Generate a local key in PowerShell:
```powershell
py -c "import secrets; print(secrets.token_urlsafe(48))"
```

Create your local backend configuration:
```powershell
Copy-Item .env.example .env
notepad .env
```
Replace the API_KEY placeholder with the newly generated value.

Create local ESP32 configuration:
```powershell
Copy-Item secrets.example.h secrets.h
notepad secrets.h
```
Use the same new key in `CES_API_KEY`. Set `CES_API_BASE_URL` to your computer's LAN IPv4 address, not `127.0.0.1`.

## Windows 11 setup

Open this folder in VS Code. In PowerShell:
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
```

Start the API in Terminal 1:
```powershell
uvicorn backend:app --host 0.0.0.0 --port 8000 --reload
```
Check `http://127.0.0.1:8000/health`.

Start the dashboard in Terminal 2:
```powershell
streamlit run dashboard.py
```

The ESP32 and computer must be on the same reachable LAN during local development. Find the computer's Wi-Fi IPv4 address with `ipconfig`. Allow Python through Windows Firewall on a private network if prompted.

## Existing hardware behavior

The integrated firmware retains the SIM800A UART pins (ESP32 RX 26 / TX 27), GPS UART pins (RX 33 / TX 25), existing call/conference flow, GPS validation, registered-contact list, and telemetry endpoints. The local secret/configuration values have been moved out of the tracked sketch into `secrets.h`.

## API routes

- `GET /` and `GET /health`
- `POST /api/events`
- `POST /api/device/heartbeat`
- `GET /api/events`
- `GET /api/stations`
- `POST /api/stations`
- `GET /api/device/status`
- `POST /api/stations`

Protected POST routes require the `X-API-Key` header.

## Dashboard and map

The dark Streamlit dashboard uses Folium map tiles and does not require a Google Maps API key. External map tiles and Google Fonts need internet access. The dashboard's AI Intelligence area is an integration placeholder, not a live speech-recognition or incident-classification service.

## Operational limitations

- NEO-6M coordinates represent the ESP32/device position, not the caller handset's location.
- Test station records are illustrative and must not be treated as verified operational dispatch destinations.
- Station registration does not confirm availability, jurisdiction, or dispatch acceptance.
- This is a development prototype, not a certified emergency response system. Validate with authorized stakeholders before any operational use.
