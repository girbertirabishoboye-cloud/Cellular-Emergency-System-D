import os
from datetime import datetime, timezone

import pandas as pd
import requests
import streamlit as st
import folium
from streamlit_folium import st_folium
from streamlit_autorefresh import st_autorefresh
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(page_title="Cellular Emergency System", page_icon="🚨",
                   layout="wide", initial_sidebar_state="expanded")

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
API_KEY = os.getenv("API_KEY", "change-this-to-a-long-random-secret")
HEADERS = {"X-API-Key": API_KEY}

st.markdown("""
<style>
.stApp {background:#0b1220;color:#e5e7eb;}
[data-testid="stSidebar"] {background:#111c2e;}
.metric-card {background:#142238;border:1px solid #26364d;padding:16px;border-radius:12px;}
.small-muted {color:#94a3b8;font-size:0.85rem;}
h1,h2,h3 {color:#f8fafc;}
</style>
""", unsafe_allow_html=True)

def get_json(path, default):
    try:
        r = requests.get(f"{API_BASE}{path}", timeout=4)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        st.sidebar.error(f"Backend unavailable: {exc}")
        return default

def fmt(value, digits=5):
    if value is None:
        return "—"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)

st_autorefresh(interval=5000, key="refresh")

st.sidebar.title("🚨 Emergency Operations")
st.sidebar.caption("Cellular Emergency System")
page = st.sidebar.radio("Navigation", [
    "Live Overview", "Emergency Incidents", "Live Map",
    "Emergency Stations", "Device & API"
])
st.sidebar.markdown("---")
st.sidebar.caption(f"API: {API_BASE}")
st.sidebar.caption("Refresh interval: 5 seconds")

events = get_json("/api/events?limit=500", [])
stations = get_json("/api/stations", [])
devices = get_json("/api/device/status", [])

df = pd.DataFrame(events)
if not df.empty:
    for col in ["latitude", "longitude", "distance_km"]:
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")

if page == "Live Overview":
    st.title("🚨 Emergency Operations Dashboard")
    st.caption("Live view of events received by the backend. Data appears here only after a device or authorized test client submits it.")
    total = len(df)
    active_calls = int(df["call_status"].astype(str).str.lower().isin(
        ["active", "ringing", "in_progress", "conference"]).sum()) if total and "call_status" in df else 0
    gps_events = int(df["gps_valid"].fillna(0).astype(int).sum()) if total and "gps_valid" in df else 0
    last_event = df.iloc[0]["created_at"] if total and "created_at" in df else "No events yet"

    c1,c2,c3,c4 = st.columns(4)
    c1.metric("Recorded events", total)
    c2.metric("Active-call reports", active_calls)
    c3.metric("GPS-valid reports", gps_events)
    c4.metric("Registered stations", len(stations))

    st.subheader("Latest activity")
    if df.empty:
        st.info("No emergency events have reached the API yet. Start the backend, then send a test event or connect the ESP32 telemetry.")
    else:
        show_cols = [c for c in ["id","event_type","caller_number","call_status","latitude","longitude","created_at"] if c in df]
        st.dataframe(df[show_cols].head(15), use_container_width=True, hide_index=True)

    st.subheader("Latest reported location")
    loc = df.dropna(subset=["latitude","longitude"]).head(1) if not df.empty else pd.DataFrame()
    if not loc.empty:
        row = loc.iloc[0]
        st.write(f"Coordinates: {fmt(row.latitude,6)}, {fmt(row.longitude,6)}")
        st.link_button("Open latest location in Google Maps",
                       f"https://www.google.com/maps?q={row.latitude},{row.longitude}")
    else:
        st.caption("No GPS coordinates have been received yet.")

elif page == "Emergency Incidents":
    st.title("Emergency Incident Register")
    if df.empty:
        st.info("No incidents recorded.")
    else:
        search = st.text_input("Search caller, event type, status or device")
        view = df.copy()
        if search:
            mask = view.astype(str).apply(lambda col: col.str.contains(search, case=False, na=False)).any(axis=1)
            view = view[mask]
        st.dataframe(view, use_container_width=True, hide_index=True)
        csv = view.to_csv(index=False).encode("utf-8")
        st.download_button("Download incident CSV", csv, "emergency_incidents.csv", "text/csv")

elif page == "Live Map":
    st.title("🗺️ Emergency Location Map")
    m = folium.Map(location=[-1.944, 30.061], zoom_start=12, tiles="OpenStreetMap")
    for s in stations:
        folium.Marker(
            [s["latitude"], s["longitude"]],
            tooltip=s["name"],
            popup=f'{s["name"]}<br>{s["service_type"]}<br>{s.get("phone") or ""}',
            icon=folium.Icon(color="blue", icon="plus-sign")
        ).add_to(m)
    plotted = 0
    if not df.empty and "latitude" in df and "longitude" in df:
        for _, e in df.dropna(subset=["latitude","longitude"]).head(100).iterrows():
            color = "red" if str(e.get("event_type","")).lower() in ["emergency_call","incident","sos"] else "orange"
            popup = (
                f'Event: {e.get("event_type","")}<br>'
                f'Caller: {e.get("caller_number") or "Unknown"}<br>'
                f'Status: {e.get("call_status") or "Not reported"}<br>'
                f'Time: {e.get("created_at","")}'
            )
            folium.Marker([e["latitude"], e["longitude"]], popup=popup,
                          tooltip="Reported caller/event location",
                          icon=folium.Icon(color=color, icon="exclamation-sign")).add_to(m)
            plotted += 1
    st_folium(m, use_container_width=True, height=620)
    st.caption(f"Map contains {plotted} event locations and {len(stations)} registered stations.")
    st.warning("Station coordinates must be verified before operational dispatch. Map markers do not prove that a station is available.")

elif page == "Emergency Stations":
    st.title("Emergency Stations & Contacts")
    if stations:
        sdf = pd.DataFrame(stations)
        st.dataframe(sdf, use_container_width=True, hide_index=True)
        st.download_button("Download stations CSV", sdf.to_csv(index=False).encode(), "stations.csv", "text/csv")
    else:
        st.info("No stations registered.")

    with st.expander("Register a station"):
        with st.form("station_form"):
            name = st.text_input("Station name")
            service = st.selectbox("Service type", ["Police","Fire","Medical","Other"])
            lat = st.number_input("Latitude", value=-1.944, format="%.6f")
            lon = st.number_input("Longitude", value=30.061, format="%.6f")
            phone = st.text_input("Phone (optional)")
            submitted = st.form_submit_button("Save station")
        if submitted:
            try:
                r = requests.post(f"{API_BASE}/api/stations",
                                  headers=HEADERS,
                                  json={"name":name,"service_type":service,
                                        "latitude":lat,"longitude":lon,"phone":phone},
                                  timeout=5)
                r.raise_for_status()
                st.success("Station registered. Refreshing...")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not save station: {exc}")

elif page == "Device & API":
    st.title("Device Connectivity & API")
    st.subheader("ESP32 device heartbeat")
    if devices:
        st.dataframe(pd.DataFrame(devices), use_container_width=True, hide_index=True)
    else:
        st.info("No device heartbeat received yet.")

    st.subheader("Backend health")
    try:
        health = requests.get(f"{API_BASE}/health", timeout=3).json()
        st.success(f"Backend online · {health}")
    except Exception as exc:
        st.error(f"Backend not reachable: {exc}")

    st.subheader("Send a manual test event")
    st.warning("This creates a clearly identified TEST event. It does not represent a real emergency call.")
    with st.form("test_event"):
        test_lat = st.number_input("Test latitude", value=-1.950000, format="%.6f")
        test_lon = st.number_input("Test longitude", value=30.060000, format="%.6f")
        caller = st.text_input("Test caller number", value="TEST-CALLER")
        submit_test = st.form_submit_button("Submit test event")
    if submit_test:
        payload = {
            "event_type":"TEST_EMERGENCY_EVENT",
            "caller_number":caller,
            "latitude":test_lat,
            "longitude":test_lon,
            "gps_valid":True,
            "gps_source":"MANUAL_TEST",
            "call_status":"test_only",
            "message":"Dashboard-generated test record; not a real emergency.",
            "device_id":"DASHBOARD-TEST"
        }
        try:
            r = requests.post(f"{API_BASE}/api/events", headers=HEADERS, json=payload, timeout=5)
            r.raise_for_status()
            st.success(f"Test event stored: {r.json()}")
        except Exception as exc:
            st.error(f"Could not submit test: {exc}")

st.sidebar.markdown("---")
st.sidebar.caption("Prototype / development dashboard. Not certified for emergency dispatch.")
