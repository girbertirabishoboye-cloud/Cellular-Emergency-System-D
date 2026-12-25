# Emergency Operations Command Centre Dashboard

A redesigned Streamlit front end for the existing Cellular Emergency System API.

## Included pages
- Command Center
- Live Incident Map
- Incident Management
- Stations & Dispatch
- AI Intelligence (integration placeholder; no fabricated AI output)
- System Monitoring
- Reports & Analytics

## Windows setup

1. Install Python 3.11+ and VS Code.
2. Open this folder in VS Code.
3. In the VS Code PowerShell terminal:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, run this for the current terminal only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
```

4. Copy `.env.example` to `.env`, then set the API URL and the same API key configured in the FastAPI backend.
5. Start the existing backend in another terminal.
6. Run the dashboard:

```powershell
streamlit run dashboard.py
```

## Important compatibility notes
- This dashboard expects the existing API endpoints:
  GET /health
  GET /api/events?limit=1000
  GET /api/stations
  GET /api/device/status
  POST /api/stations
- If the backend uses a different endpoint or schema, adjust the relevant request or field names.
- The app assumes GET endpoints do not require authentication, matching the original dashboard code. POST requests send `X-API-Key`.
- The AI Intelligence page is a clearly marked placeholder until real speech recognition/classification services are integrated.
- GPS markers show the coordinates sent by the device. NEO-6M location is the ESP32/device location, not automatically the caller handset location.
- This is a development prototype, not a certified emergency dispatch system.
