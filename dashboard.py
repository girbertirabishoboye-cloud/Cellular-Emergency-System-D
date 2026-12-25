import os
from datetime import datetime, timezone

import folium
import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from dotenv import load_dotenv
from streamlit_autorefresh import st_autorefresh
from streamlit_folium import st_folium

load_dotenv()

st.set_page_config(
    page_title="National Emergency Operations Centre",
    page_icon="🚨",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
API_KEY = os.getenv("API_KEY", "change-this-to-a-long-random-secret")
HEADERS = {"X-API-Key": API_KEY}

# ---------- Visual system ----------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
:root { --bg:#08111f; --panel:#101d30; --panel2:#14243a; --line:#223650;
        --muted:#91a4bc; --white:#edf4fc; --blue:#48a6ff; --red:#ff5d6c;
        --green:#35d39a; --amber:#ffbd4a; }
html, body, [class*="css"] { font-family:'DM Sans',sans-serif; }
.stApp { background:linear-gradient(145deg,#07101d 0%,#0b1728 55%,#0a1422 100%); color:var(--white); }
[data-testid="stHeader"] { background:transparent; }
[data-testid="stSidebar"] { background:#0b1728; border-right:1px solid #1c3049; }
[data-testid="stSidebar"] * { color:#dce8f7; }
.block-container { padding-top:1.4rem; padding-bottom:2rem; max-width:1600px; }
h1,h2,h3 { font-family:'Manrope',sans-serif; color:#f4f8ff; letter-spacing:-.025em; }
h1 { font-size:2rem !important; font-weight:800 !important; }
h2 { font-size:1.25rem !important; font-weight:700 !important; }
h3 { font-size:1rem !important; font-weight:700 !important; }
p, label, .stCaption { color:#a8bad0; }
div[data-testid="stMetric"] {
  background:linear-gradient(145deg,#14243a,#101d30);
  border:1px solid #263c58; border-radius:14px; padding:16px 18px;
  box-shadow:0 8px 24px rgba(0,0,0,.16);
}
div[data-testid="stMetric"] label { color:#9db1c9 !important; font-size:.82rem; }
div[data-testid="stMetric"] [data-testid="stMetricValue"] { color:#f4f8ff !important; font-family:'Manrope'; }
div[data-testid="stMetricDelta"] { font-size:.75rem; }
div[data-testid="stVerticalBlockBorderWrapper"] { border-color:#243a55 !important; }
.stButton>button, .stDownloadButton>button, .stLinkButton>a {
  border-radius:9px; border:1px solid #2d5278; background:#17395d;
  color:#f5f9ff; font-weight:600;
}
.stButton>button:hover, .stDownloadButton>button:hover { border-color:#55aaff; color:white; }
[data-testid="stDataFrame"] { border:1px solid #243a55; border-radius:10px; overflow:hidden; }
hr { border-color:#20344c; }
div[data-testid="stAlert"] { border-radius:10px; }
.eyebrow { color:#6db8ff; font-size:.72rem; font-weight:700; letter-spacing:.12em; text-transform:uppercase; }
.subtle { color:#91a4bc; font-size:.86rem; }
.panel {
 background:linear-gradient(145deg,rgba(20,36,58,.96),rgba(14,27,44,.96));
 border:1px solid #243a55; border-radius:14px; padding:16px 18px;
}
.status-dot { display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:7px; }
</style>
""", unsafe_allow_html=True)

# ---------- Data access ----------
@st.cache_data(ttl=3, show_spinner=False)
def get_json(path, api_base, default):
    try:
        response = requests.get(f"{api_base}{path}", timeout=4)
        response.raise_for_status()
        return response.json()
    except Exception:
        return default

def post_json(path, payload):
    response = requests.post(
        f"{API_BASE}{path}", headers=HEADERS, json=payload, timeout=6
    )
    response.raise_for_status()
    return response.json()

def fmt_num(value, digits=1):
    try:
        if pd.isna(value):
            return "—"
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return "—"

def safe_df(rows):
    return pd.DataFrame(rows) if isinstance(rows, list) else pd.DataFrame()

def section_header(kicker, title, description=None):
    st.markdown(f'<div class="eyebrow">{kicker}</div>', unsafe_allow_html=True)
    st.title(title)
    if description:
        st.caption(description)

def normalize_events(frame):
    if frame.empty:
        return frame
    for col in ["latitude", "longitude", "distance_km"]:
        if col in frame.columns:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
    if "created_at" in frame.columns:
        frame["created_at"] = frame["created_at"].astype(str)
    return frame

def status_color(value):
    value = str(value).lower()
    if any(x in value for x in ["active", "ring", "progress", "conference", "critical"]):
        return "red"
    if any(x in value for x in ["resolved", "closed", "complete", "online", "connected"]):
        return "green"
    if any(x in value for x in ["test", "pending", "warning", "unknown"]):
        return "orange"
    return "blue"

# ---------- Sidebar ----------
with st.sidebar:
    st.markdown('<div class="eyebrow">Emergency response platform</div>', unsafe_allow_html=True)
    st.markdown("## 🚨 COMMAND CENTRE")
    st.caption("National Emergency Operations")
    st.markdown("---")
    page = st.radio(
        "WORKSPACE",
        ["Command Center", "Live Incident Map", "Incident Management",
         "Stations & Dispatch", "AI Intelligence", "System Monitoring", "Reports & Analytics"],
        label_visibility="visible",
    )
    st.markdown("---")
    st.markdown("**SYSTEM CONNECTION**")
    health_ok = False
    try:
        health_response = requests.get(f"{API_BASE}/health", timeout=2)
        health_ok = health_response.ok
    except Exception:
        pass
    if health_ok:
        st.success("Backend connected", icon="🟢")
    else:
        st.error("Backend unreachable", icon="🔴")
    st.caption(f"API endpoint: `{API_BASE}`")
    st.caption("Prototype environment · Local refresh")
    st.markdown("---")
    refresh = st.toggle("Live refresh", value=True)
    if refresh:
        st_autorefresh(interval=5000, key="command_centre_refresh")
    st.caption("Refresh interval: 5 seconds" if refresh else "Automatic refresh paused")

# Pull data after sidebar setup
events = get_json("/api/events?limit=1000", API_BASE, [])
stations = get_json("/api/stations", API_BASE, [])
devices = get_json("/api/device/status", API_BASE, [])
df = normalize_events(safe_df(events))
station_df = safe_df(stations)
device_df = safe_df(devices)

# ---------- Command Center ----------
if page == "Command Center":
    section_header("LIVE OPERATIONS / RWANDA", "Emergency Command Center",
                   "A unified operational view of reported incidents, device connectivity and emergency locations.")
    now = datetime.now().strftime("%d %b %Y · %H:%M:%S")
    st.markdown(f'<div class="subtle">LOCAL SYSTEM TIME &nbsp; {now} &nbsp; · &nbsp; DATA SOURCE: CONNECTED API</div>',
                unsafe_allow_html=True)
    st.write("")

    total = len(df)
    active = 0
    if total and "call_status" in df:
        active = int(df["call_status"].astype(str).str.lower().isin(
            ["active", "ringing", "in_progress", "conference", "ongoing"]).sum())
    gps_count = int(df["gps_valid"].fillna(False).astype(str).str.lower().isin(["1","true","yes"]).sum()) if total and "gps_valid" in df else 0
    online_devices = len(device_df)
    station_count = len(station_df)

    a,b,c,d = st.columns(4)
    a.metric("REPORTED EVENTS", f"{total:,}", help="Events currently returned by the API.")
    b.metric("ACTIVE CALL REPORTS", f"{active:,}", help="Based on call_status values reported by devices.")
    c.metric("GPS-VALID EVENTS", f"{gps_count:,}", help="Events marked GPS-valid by the sender.")
    d.metric("REGISTERED STATIONS", f"{station_count:,}")

    st.write("")
    left, right = st.columns([1.55, 1], gap="large")
    with left:
        st.markdown("### Incident activity")
        if not df.empty and "event_type" in df:
            counts = df["event_type"].fillna("Unspecified").value_counts().reset_index()
            counts.columns = ["Event type", "Reports"]
            fig = px.bar(counts.head(8), x="Reports", y="Event type", orientation="h",
                         color="Reports", color_continuous_scale=["#24517c","#4aa8ff"])
            fig.update_layout(template="plotly_dark", height=300, margin=dict(l=10,r=10,t=10,b=10),
                              paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                              coloraxis_showscale=False, yaxis={"categoryorder":"total ascending"})
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Incident activity will appear when the API receives events.")
    with right:
        st.markdown("### Operations snapshot")
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        st.markdown(f"**{len(station_df)}** registered station records")
        st.markdown(f"**{online_devices}** device status records returned")
        st.markdown(f"**{gps_count}** GPS-valid event reports")
        st.markdown(f"**{active}** active-call status reports")
        st.markdown("</div>", unsafe_allow_html=True)
        st.write("")
        st.markdown("### Latest reported location")
        loc = df.dropna(subset=["latitude","longitude"]).head(1) if not df.empty and {"latitude","longitude"}.issubset(df.columns) else pd.DataFrame()
        if not loc.empty:
            row = loc.iloc[0]
            st.code(f"{float(row.latitude):.6f}, {float(row.longitude):.6f}")
            st.link_button("Open in Google Maps ↗",
                           f"https://www.google.com/maps?q={row.latitude},{row.longitude}")
        else:
            st.caption("No coordinates received yet.")

    st.markdown("### Recent operational activity")
    if df.empty:
        st.info("No events received yet. Start the backend and connect the ESP32 or submit a clearly labelled test event.")
    else:
        cols = [c for c in ["created_at","event_type","caller_number","call_status","device_id","latitude","longitude"] if c in df.columns]
        st.dataframe(df[cols].head(12), use_container_width=True, hide_index=True)

# ---------- Live Map ----------
elif page == "Live Incident Map":
    section_header("GEOSPATIAL OPERATIONS", "Live Emergency Map",
                   "Map positions are based on coordinates submitted to the backend. Verify location source before acting.")
    col1, col2 = st.columns([1, 3])
    with col1:
        show_stations = st.checkbox("Show registered stations", True)
        show_events = st.checkbox("Show reported events", True)
        st.markdown("**Map legend**")
        st.markdown("🔴 Reported emergency / incident")
        st.markdown("🟠 Other reported event")
        st.markdown("🔵 Registered station")
        st.caption("Markers do not indicate station availability.")
    m = folium.Map(location=[-1.944, 30.061], zoom_start=11, tiles="CartoDB dark_matter")
    plotted = 0
    if show_stations:
        for s in stations if isinstance(stations, list) else []:
            try:
                folium.Marker(
                    [float(s["latitude"]), float(s["longitude"])],
                    tooltip=str(s.get("name","Registered station")),
                    popup=f'<b>{s.get("name","Station")}</b><br>{s.get("service_type","")}<br>{s.get("phone") or ""}',
                    icon=folium.Icon(color="blue", icon="plus-sign"),
                ).add_to(m)
            except (KeyError, TypeError, ValueError):
                continue
    if show_events and not df.empty and {"latitude","longitude"}.issubset(df.columns):
        for _, e in df.dropna(subset=["latitude","longitude"]).head(250).iterrows():
            event_type = str(e.get("event_type","")).lower()
            color = "red" if any(x in event_type for x in ["emergency","incident","sos"]) else "orange"
            popup = (f'<b>{e.get("event_type","Event")}</b><br>'
                     f'Caller: {e.get("caller_number") or "Unknown"}<br>'
                     f'Status: {e.get("call_status") or "Not reported"}<br>'
                     f'Time: {e.get("created_at","")}')
            folium.CircleMarker(
                [float(e["latitude"]), float(e["longitude"])], radius=7,
                color=color, fill=True, fill_opacity=.85, popup=popup,
                tooltip=str(e.get("event_type","Reported event")),
            ).add_to(m)
            plotted += 1
    with col2:
        st_folium(m, use_container_width=True, height=650, returned_objects=[])
    st.caption(f"Displayed {plotted} event locations and {len(stations) if isinstance(stations,list) else 0} station records.")
    st.warning("Your NEO-6M reports the ESP32/device location. It does not automatically identify the caller handset's location.")

# ---------- Incident Management ----------
elif page == "Incident Management":
    section_header("INCIDENT REGISTER", "Incident Management",
                   "Search, filter and export records received by the backend.")
    if df.empty:
        st.info("No incident or event records are available.")
    else:
        c1,c2,c3 = st.columns([1.3,1,1])
        with c1:
            query = st.text_input("Search records", placeholder="Caller, event, device, status...")
        with c2:
            event_options = ["All"] + sorted(df["event_type"].dropna().astype(str).unique().tolist()) if "event_type" in df else ["All"]
            event_filter = st.selectbox("Event type", event_options)
        with c3:
            status_options = ["All"] + sorted(df["call_status"].dropna().astype(str).unique().tolist()) if "call_status" in df else ["All"]
            status_filter = st.selectbox("Call status", status_options)
        view = df.copy()
        if query:
            view = view[view.astype(str).apply(lambda x: x.str.contains(query, case=False, na=False)).any(axis=1)]
        if event_filter != "All" and "event_type" in view:
            view = view[view["event_type"].astype(str) == event_filter]
        if status_filter != "All" and "call_status" in view:
            view = view[view["call_status"].astype(str) == status_filter]
        st.caption(f"{len(view)} matching records")
        st.dataframe(view, use_container_width=True, hide_index=True)
        st.download_button("⬇ Export filtered incidents (CSV)", view.to_csv(index=False).encode("utf-8"),
                           "emergency_incidents.csv", "text/csv")
        if "id" in view.columns:
            selected = st.selectbox("Inspect event ID", view["id"].astype(str).tolist())
            record = view[view["id"].astype(str) == selected].iloc[0].to_dict()
            with st.expander("Selected event details", expanded=True):
                st.json(record)

# ---------- Stations & Dispatch ----------
elif page == "Stations & Dispatch":
    section_header("RESPONSE NETWORK", "Emergency Stations & Dispatch",
                   "Maintain station reference records and review reported coordinates.")
    if not station_df.empty:
        st.dataframe(station_df, use_container_width=True, hide_index=True)
        st.download_button("⬇ Export stations (CSV)", station_df.to_csv(index=False).encode(),
                           "emergency_stations.csv", "text/csv")
    else:
        st.info("No stations registered.")
    with st.expander("＋ Register a station", expanded=False):
        with st.form("station_form"):
            name = st.text_input("Station name")
            service = st.selectbox("Service type", ["Police","Fire","Medical","Other"])
            lat = st.number_input("Latitude", value=-1.944, format="%.6f")
            lon = st.number_input("Longitude", value=30.061, format="%.6f")
            phone = st.text_input("Contact number (optional)")
            verified = st.checkbox("I have independently verified this station record")
            submit = st.form_submit_button("Save station")
        if submit:
            if not name.strip():
                st.error("Enter a station name.")
            else:
                try:
                    result = post_json("/api/stations", {
                        "name": name.strip(), "service_type": service,
                        "latitude": lat, "longitude": lon, "phone": phone.strip()
                    })
                    st.success(f"Station record saved: {result}")
                    st.info("Verification checkbox is an operator acknowledgement only; this prototype does not store a verification status.")
                    st.cache_data.clear()
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not save station: {exc}")
    st.warning("A nearest-station calculation is not the same as confirmed dispatch. Availability, jurisdiction and acceptance must be integrated before operational use.")

# ---------- AI Intelligence ----------
elif page == "AI Intelligence":
    section_header("DECISION SUPPORT", "AI Intelligence",
                   "This workspace is prepared for speech transcription, incident classification and dispatch-support integrations.")
    st.info("AI capabilities are not inferred from ordinary event records. Connect and validate the corresponding AI services before displaying predictions.")
    x1,x2,x3 = st.columns(3)
    x1.metric("Speech recognition", "Not connected")
    x2.metric("Incident classifier", "Not connected")
    x3.metric("Location extraction", "Not connected")
    st.markdown("### Planned AI workflow")
    st.markdown("""
    1. Receive an authorized emergency call recording or live audio stream.
    2. Transcribe Kinyarwanda or English speech.
    3. Extract incident type, urgency indicators and caller-provided landmarks.
    4. Present model confidence and supporting transcript segments.
    5. Recommend a relevant response service for human review.
    """)
    st.warning("AI recommendations must remain advisory until independently validated. Do not display invented confidence scores or treat an AI result as a confirmed emergency.")

# ---------- System Monitoring ----------
elif page == "System Monitoring":
    section_header("INFRASTRUCTURE HEALTH", "Device & System Monitoring",
                   "Monitor API reachability and device heartbeat records.")
    try:
        health = requests.get(f"{API_BASE}/health", timeout=3)
        health.raise_for_status()
        st.success(f"Backend healthy · {health.json()}")
    except Exception as exc:
        st.error(f"Backend health check failed: {exc}")
    c1,c2 = st.columns(2)
    c1.metric("Device records", len(device_df))
    c2.metric("API endpoint", "Reachable" if health_ok else "Unavailable")
    st.markdown("### ESP32 device heartbeats")
    if device_df.empty:
        st.info("No device heartbeat received. Check ESP32 Wi-Fi, API URL and API key.")
    else:
        st.dataframe(device_df, use_container_width=True, hide_index=True)
    st.markdown("### Recent telemetry events")
    if not df.empty:
        telemetry_cols = [c for c in ["created_at","event_type","device_id","gps_valid","latitude","longitude","message"] if c in df]
        st.dataframe(df[telemetry_cols].head(30), use_container_width=True, hide_index=True)
    st.caption("SIM800A voice/SMS state is only available here if the firmware submits those telemetry fields to the API.")

# ---------- Reports & Analytics ----------
elif page == "Reports & Analytics":
    section_header("PERFORMANCE & TRENDS", "Reports & Analytics",
                   "Descriptive analytics based on records currently stored by the backend.")
    if df.empty:
        st.info("Analytics will appear after events are received.")
    else:
        c1,c2 = st.columns(2)
        if "event_type" in df:
            counts = df["event_type"].fillna("Unspecified").value_counts().reset_index()
            counts.columns = ["Incident / event type","Count"]
            fig = px.pie(counts, names="Incident / event type", values="Count", hole=.58,
                         title="Event composition")
            fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                              plot_bgcolor="rgba(0,0,0,0)", height=360)
            c1.plotly_chart(fig, use_container_width=True)
        if "call_status" in df:
            counts = df["call_status"].fillna("Not reported").value_counts().reset_index()
            counts.columns = ["Call status","Count"]
            fig = px.bar(counts, x="Call status", y="Count", title="Reported call status",
                         color="Count", color_continuous_scale=["#24517c","#4aa8ff"])
            fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                              plot_bgcolor="rgba(0,0,0,0)", height=360, coloraxis_showscale=False)
            c2.plotly_chart(fig, use_container_width=True)
        if "created_at" in df:
            timeline = df.copy()
            timeline["parsed_time"] = pd.to_datetime(timeline["created_at"], errors="coerce", utc=True)
            timeline = timeline.dropna(subset=["parsed_time"])
            if not timeline.empty:
                by_day = timeline.groupby(timeline["parsed_time"].dt.date).size().reset_index(name="Events")
                by_day.columns = ["Date","Events"]
                fig = px.line(by_day, x="Date", y="Events", markers=True, title="Event volume over time")
                fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                                  plot_bgcolor="rgba(0,0,0,0)", height=320)
                st.plotly_chart(fig, use_container_width=True)
        st.download_button("⬇ Download full event dataset (CSV)", df.to_csv(index=False).encode(),
                           "emergency_events_full.csv", "text/csv")

st.markdown("---")
st.markdown(
    '<div class="subtle">EMERGENCY OPERATIONS PLATFORM · DEVELOPMENT PROTOTYPE · '
    'Not certified for real-world emergency dispatch. Confirm all information through authorized channels.</div>',
    unsafe_allow_html=True,
)
