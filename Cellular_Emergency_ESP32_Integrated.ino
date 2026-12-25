#include <TinyGPSPlus.h>
#include <HardwareSerial.h>
#include <math.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include "secrets.h"

// =====================================================
// ESP32 + SIM800A + NEO-6M
// OPTION A (conference version):
// Incoming call -> answer (caller stays connected) -> GPS ->
// nearest registered contact -> hold caller -> dial contact ->
// merge into a conference (AT+CHLD=3) -> send location SMS.
// The call is NEVER hung up (no CHUP / ATH).
// =====================================================

// ---------- UART CONFIGURATION ----------

// SIM800A: modem TXD -> ESP32 RX; modem RXD <- ESP32 TX
HardwareSerial SIM800(1);
const int SIM800_RX = 26;
const int SIM800_TX = 27;
const uint32_t SIM800_BAUD = 9600;

// NEO-6M: GPS TX -> ESP32 RX; GPS RX <- ESP32 TX
HardwareSerial GPSserial(2);
const int GPS_RX = 33;
const int GPS_TX = 25;
const uint32_t GPS_BAUD = 9600;

TinyGPSPlus gps;

// ---------- DASHBOARD TELEMETRY (LOCAL DEVELOPMENT) ----------
// Put the ESP32 and Kali laptop on the SAME Wi-Fi/LAN.
// Find Kali's LAN address with: hostname -I
// Do not use 127.0.0.1 here: that would refer to the ESP32 itself.
// Keep secrets.h on your computer only; it is excluded from Git.
const char* WIFI_SSID = CES_WIFI_SSID;
const char* WIFI_PASSWORD = CES_WIFI_PASSWORD;
const char* API_BASE_URL = CES_API_BASE_URL;
const char* API_KEY = CES_API_KEY;
const char* DEVICE_ID = "ESP32-01";

const unsigned long WIFI_RETRY_INTERVAL_MS = 15000;
const unsigned long HEARTBEAT_INTERVAL_MS = 15000;
unsigned long lastWiFiAttemptAt = 0;
unsigned long lastHeartbeatAt = 0;
bool pendingRingTelemetry = false;

bool dashboardWiFiReady() {
  if (WiFi.status() == WL_CONNECTED) return true;

  if (millis() - lastWiFiAttemptAt >= WIFI_RETRY_INTERVAL_MS) {
    lastWiFiAttemptAt = millis();
    Serial.println("[DASHBOARD] Wi-Fi reconnect attempt...");
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  }
  return false;
}

String jsonEscape(const String &value) {
  String out;
  out.reserve(value.length() + 8);
  for (size_t i = 0; i < value.length(); i++) {
    char c = value[i];
    if (c == '\"') out += "\\\"";
    else if (c == '\\') out += "\\\\";
    else if (c == '\n') out += "\\n";
    else if (c == '\r') out += "\\r";
    else if (c == '\t') out += "\\t";
    else if ((uint8_t)c >= 0x20) out += c;
  }
  return out;
}

void sendDashboardEvent(
    const String &eventType,
    const String &status,
    const String &message,
    bool gpsValid,
    double lat,
    double lon,
    const String &contactName = "",
    const String &contactPhone = "",
    double distance = -1.0) {

  if (!dashboardWiFiReady()) {
    Serial.println("[DASHBOARD] Event not sent: Wi-Fi offline.");
    return;
  }

  HTTPClient http;
  String url = String(API_BASE_URL) + "/api/events";
  http.setTimeout(1800);

  if (!http.begin(url)) {
    Serial.println("[DASHBOARD] HTTP begin failed.");
    return;
  }

  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-Key", API_KEY);

  String payload = "{";
  payload += "\"event_type\":\"" + jsonEscape(eventType) + "\",";
  payload += "\"caller_number\":\"" + jsonEscape(callerNumber) + "\",";
  payload += "\"latitude\":" + (gpsValid ? String(lat, 6) : String("null")) + ",";
  payload += "\"longitude\":" + (gpsValid ? String(lon, 6) : String("null")) + ",";
  payload += "\"gps_valid\":" + String(gpsValid ? "true" : "false") + ",";
  payload += "\"gps_source\":\"NEO-6M\",";
  payload += "\"nearest_contact_name\":\"" + jsonEscape(contactName) + "\",";
  payload += "\"nearest_contact_phone\":\"" + jsonEscape(contactPhone) + "\",";
  payload += "\"distance_km\":" + (distance >= 0 ? String(distance, 3) : String("null")) + ",";
  payload += "\"call_status\":\"" + jsonEscape(status) + "\",";
  payload += "\"message\":\"" + jsonEscape(message) + "\",";
  payload += "\"device_id\":\"" + jsonEscape(DEVICE_ID) + "\"";
  payload += "}";

  int code = http.POST(payload);
  if (code > 0) {
    Serial.printf("[DASHBOARD] Event %s accepted, HTTP %d\n",
                  eventType.c_str(), code);
  } else {
    Serial.printf("[DASHBOARD] POST failed: %s\n",
                  http.errorToString(code).c_str());
  }
  http.end();
}

void sendDashboardHeartbeat() {
  if (!dashboardWiFiReady()) return;
  if (millis() - lastHeartbeatAt < HEARTBEAT_INTERVAL_MS) return;
  lastHeartbeatAt = millis();

  HTTPClient http;
  http.setTimeout(1500);
  if (!http.begin(String(API_BASE_URL) + "/api/device/heartbeat")) return;
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-Key", API_KEY);

  bool valid = gpsFixIsValid();
  String payload = "{";
  payload += "\"device_id\":\"" + String(DEVICE_ID) + "\",";
  payload += "\"status\":\"online\",";
  payload += "\"latitude\":" + (valid ? String(gps.location.lat(), 6) : String("null")) + ",";
  payload += "\"longitude\":" + (valid ? String(gps.location.lng(), 6) : String("null"));
  payload += "}";

  int code = http.POST(payload);
  Serial.printf("[DASHBOARD] Heartbeat HTTP result: %d\n", code);
  http.end();
}


// ---------- REGISTERED CONTACTS ----------

struct Contact {
  const char *name;
  const char *phone;
  double latitude;
  double longitude;
};

Contact contacts[] = {
  {"Contact 1", "+250788775347", -1.979423, 30.106890},
  {"Contact 2", "+250786206066", -1.978940, 30.108732},
  {"Contact 3", "+250736190337", -1.979044, 30.106694}
};

const size_t CONTACT_COUNT = sizeof(contacts) / sizeof(contacts[0]);

// Call list entry (AT+CLCC). Defined here, before any function, so the
// Arduino IDE's auto-generated prototypes can see the type.
struct CallInfo {
  int idx;
  int stat;
};

// ---------- GPS VALIDATION ----------

// The caller is connected while we wait, so keep this short.
const unsigned long GPS_FIX_TIMEOUT_MS = 8000;
const unsigned long GPS_MAX_AGE_MS = 5000;
// If no fresh fix, accept the last good fix if it is newer than this.
const unsigned long GPS_LAST_FIX_MAX_AGE_MS = 10UL * 60UL * 1000UL;

const uint32_t MIN_SATELLITES = 4;
const double MAX_HDOP = 5.0;

// Last good position (updated continuously)
bool haveLastFix = false;
double lastFixLat = 0, lastFixLon = 0;
unsigned long lastFixAt = 0;

// ---------- CALL / SMS SETTINGS ----------

const unsigned long MODEM_COMMAND_TIMEOUT_MS = 5000;
const unsigned long SMS_PROMPT_TIMEOUT_MS = 10000;
const unsigned long SMS_RESULT_TIMEOUT_MS = 30000;
const unsigned long CALL_RING_TIMEOUT_MS = 30000;   // wait for 2nd party to answer
const unsigned long TRIGGER_COOLDOWN_MS = 60000;
const unsigned long ANSWER_DELAY_MS = 600;          // lets +CLIP (caller number) arrive

const bool SEND_SMS_AFTER_MERGE = true;             // location SMS to the contact

bool ringPending = false;
bool callActive = false;
bool callEndedEvent = false;
bool processingEvent = false;
bool hasTriggered = false;

unsigned long lastTriggeredAt = 0;
String callerNumber = "";

// ---------- MODEM RESPONSE HANDLING ----------

String modemLine;
String modemResponse;
bool gotSmsPrompt = false;

void processModemLine(String line) {
  line.trim();
  if (line.length() == 0) return;

  Serial.print("[MODEM] ");
  Serial.println(line);

  if (line == "RING") {
    ringPending = true;
    pendingRingTelemetry = true;
  }

  // Caller ID: +CLIP: "+250788000000",145,...
  if (line.startsWith("+CLIP:")) {
    int q1 = line.indexOf('"');
    int q2 = line.indexOf('"', q1 + 1);
    if (q1 >= 0 && q2 > q1) {
      callerNumber = line.substring(q1 + 1, q2);
    }
  }

  // A leg of a call ended. Do not assume ALL calls ended;
  // the main loop re-checks with AT+CLCC.
  if (line.indexOf("NO CARRIER") >= 0 ||
      line.indexOf("BUSY") >= 0 ||
      line.indexOf("NO ANSWER") >= 0) {
    callEndedEvent = true;
  }

  modemResponse += line;
  modemResponse += '\n';

  if (modemResponse.length() > 1800) {
    modemResponse.remove(0, 900);
  }
}

void pumpModem() {
  while (SIM800.available()) {
    char c = (char)SIM800.read();

    if (c == '>') {          // SMS prompt (no newline)
      gotSmsPrompt = true;
      continue;
    }

    if (c == '\r') continue;

    if (c == '\n') {
      processModemLine(modemLine);
      modemLine = "";
    } else if (modemLine.length() < 250) {
      modemLine += c;
    }
  }
}

void pumpGPS() {
  while (GPSserial.available()) {
    gps.encode(GPSserial.read());
  }
}

bool responseHasError() {
  return modemResponse.indexOf("\nERROR\n") >= 0 ||
         modemResponse.startsWith("ERROR\n") ||
         modemResponse.indexOf("+CME ERROR") >= 0 ||
         modemResponse.indexOf("+CMS ERROR") >= 0;
}

bool responseHasOK() {
  return modemResponse.indexOf("\nOK\n") >= 0 ||
         modemResponse.startsWith("OK\n") ||
         modemResponse.endsWith("\nOK");
}

// Send an AT command and wait for OK or an error.
bool sendAT(const String &command,
            unsigned long timeoutMs = MODEM_COMMAND_TIMEOUT_MS) {
  modemResponse = "";
  gotSmsPrompt = false;

  Serial.print("[ESP32 -> MODEM] ");
  Serial.println(command);

  SIM800.println(command);

  unsigned long started = millis();

  while (millis() - started < timeoutMs) {
    pumpModem();
    pumpGPS();   // keep the GPS buffer from overflowing

    if (responseHasError()) {
      Serial.println("[ERROR] Modem rejected command.");
      return false;
    }

    if (responseHasOK()) {
      return true;
    }

    delay(2);
  }

  Serial.print("[TIMEOUT] No final response for: ");
  Serial.println(command);
  return false;
}

// ---------- SMS ----------

bool beginSMS(const char *phone) {
  modemResponse = "";
  gotSmsPrompt = false;

  SIM800.print("AT+CMGS=\"");
  SIM800.print(phone);
  SIM800.println("\"");

  unsigned long started = millis();

  while (millis() - started < SMS_PROMPT_TIMEOUT_MS) {
    pumpModem();
    pumpGPS();

    if (gotSmsPrompt) return true;

    if (responseHasError()) {
      Serial.println("[ERROR] SMS prompt rejected.");
      return false;
    }

    delay(2);
  }

  Serial.println("[TIMEOUT] SMS prompt not received.");
  return false;
}

bool sendSMS(const char *phone, const String &message) {
  Serial.print("[SMS] Sending to ");
  Serial.println(phone);

  if (!beginSMS(phone)) return false;

  modemResponse = "";

  SIM800.print(message);
  SIM800.write(26);  // Ctrl+Z

  bool messageReferenceSeen = false;
  unsigned long started = millis();

  while (millis() - started < SMS_RESULT_TIMEOUT_MS) {
    pumpModem();
    pumpGPS();

    if (modemResponse.indexOf("+CMGS:") >= 0) messageReferenceSeen = true;

    if (responseHasError()) {
      Serial.println("[ERROR] SMS sending failed.");
      return false;
    }

    if (messageReferenceSeen && responseHasOK()) {
      Serial.println("[SMS] Modem accepted the SMS.");
      sendDashboardEvent("LOCATION_SMS_SENT", "sms_sent", "SIM800A accepted location SMS.", haveLastFix, lastFixLat, lastFixLon);
      return true;
    }

    delay(2);
  }

  Serial.println("[TIMEOUT] SMS result not confirmed.");
  sendDashboardEvent("LOCATION_SMS_FAILED", "sms_failed", "SMS result was not confirmed by modem.", haveLastFix, lastFixLat, lastFixLon);
  return false;
}

// ---------- GPS / DISTANCE FUNCTIONS ----------

bool gpsFixIsValid() {
  if (!gps.location.isValid()) return false;
  if (gps.location.age() > GPS_MAX_AGE_MS) return false;

  if (gps.satellites.isValid() &&
      gps.satellites.value() < MIN_SATELLITES) return false;

  if (gps.hdop.isValid() && gps.hdop.hdop() > MAX_HDOP) return false;

  double lat = gps.location.lat();
  double lon = gps.location.lng();

  if (!isfinite(lat) || !isfinite(lon)) return false;
  if (lat < -90.0 || lat > 90.0) return false;
  if (lon < -180.0 || lon > 180.0) return false;
  if (fabs(lat) < 0.000001 && fabs(lon) < 0.000001) return false;

  return true;
}

// Remember the last good position so a call never waits long for GPS.
void updateLastFix() {
  if (gpsFixIsValid()) {
    lastFixLat = gps.location.lat();
    lastFixLon = gps.location.lng();
    lastFixAt = millis();
    haveLastFix = true;
  }
}

// Get a position: fresh fix first, otherwise a recent stored fix.
bool getPosition(double &lat, double &lon) {
  Serial.println("[GPS] Getting position...");

  unsigned long started = millis();
  while (millis() - started < GPS_FIX_TIMEOUT_MS) {
    pumpGPS();
    pumpModem();
    updateLastFix();

    if (gpsFixIsValid()) {
      lat = gps.location.lat();
      lon = gps.location.lng();
      Serial.print("[GPS] Fresh fix: ");
      Serial.print(lat, 6);
      Serial.print(", ");
      Serial.println(lon, 6);
      sendDashboardEvent("GPS_FIX_ACQUIRED", "active", "Fresh GPS fix acquired from NEO-6M.", true, lat, lon);
      return true;
    }
    delay(5);
  }

  if (haveLastFix && millis() - lastFixAt < GPS_LAST_FIX_MAX_AGE_MS) {
    lat = lastFixLat;
    lon = lastFixLon;
    Serial.println("[GPS] No fresh fix. Using last good fix.");
    sendDashboardEvent("GPS_LAST_FIX_USED", "active", "Using previously validated GPS fix.", true, lat, lon);
    return true;
  }

  Serial.println("[GPS ERROR] No usable position.");
  sendDashboardEvent("GPS_FIX_FAILED", "location_unavailable", "No valid GPS position available.", false, 0, 0);
  return false;
}

double distanceKm(double lat1, double lon1, double lat2, double lon2) {
  const double earthRadiusKm = 6371.0;
  const double degToRad = PI / 180.0;

  double dLat = (lat2 - lat1) * degToRad;
  double dLon = (lon2 - lon1) * degToRad;

  double a = sin(dLat / 2.0) * sin(dLat / 2.0) +
             cos(lat1 * degToRad) * cos(lat2 * degToRad) *
             sin(dLon / 2.0) * sin(dLon / 2.0);

  a = constrain(a, 0.0, 1.0);
  return earthRadiusKm * 2.0 * asin(sqrt(a));
}

// Compare numbers by their last 9 digits (+250788... == 0788...)
String numberTail(const String &s) {
  String d;
  for (size_t i = 0; i < s.length(); i++) {
    if (isDigit(s[i])) d += s[i];
  }
  if (d.length() > 9) d = d.substring(d.length() - 9);
  return d;
}

// Nearest contact, skipping the caller (no point conferencing them twice).
int findNearestContact(double currentLat, double currentLon,
                       const String &excludeNumber) {
  int nearestIndex = -1;
  double shortestDistance = 1.0e12;
  String excludeTail = numberTail(excludeNumber);

  for (size_t i = 0; i < CONTACT_COUNT; i++) {
    if (excludeTail.length() > 0 &&
        numberTail(contacts[i].phone) == excludeTail) {
      Serial.print("[DISTANCE] Skipping caller: ");
      Serial.println(contacts[i].name);
      continue;
    }

    double d = distanceKm(currentLat, currentLon,
                          contacts[i].latitude, contacts[i].longitude);

    Serial.print("[DISTANCE] ");
    Serial.print(contacts[i].name);
    Serial.print(": ");
    Serial.print(d, 3);
    Serial.println(" km");

    if (d < shortestDistance) {
      shortestDistance = d;
      nearestIndex = (int)i;
    }
  }

  if (nearestIndex >= 0) {
    Serial.print("[NEAREST] ");
    Serial.print(contacts[nearestIndex].name);
    Serial.print(" (");
    Serial.print(shortestDistance, 3);
    Serial.println(" km)");
  }

  return nearestIndex;
}

String makeLocationSMS(double lat, double lon) {
  String message = "Location alert from ESP32 system.\n";
  message += "Latitude: " + String(lat, 6) + "\n";
  message += "Longitude: " + String(lon, 6) + "\n";
  message += "Map: https://maps.google.com/?q=";
  message += String(lat, 6);
  message += ",";
  message += String(lon, 6);
  return message;
}

// ---------- CALL LIST (AT+CLCC) ----------
// +CLCC: <idx>,<dir>,<stat>,<mode>,<mpty>,"<number>",...
// stat: 0 active, 1 held, 2 dialing, 3 alerting, 4 incoming, 5 waiting

// Returns number of calls, or -1 if the command failed.
int readCalls(CallInfo *out, int maxCalls) {
  if (!sendAT("AT+CLCC", 3000)) return -1;

  int n = 0;
  int pos = 0;
  int len = (int)modemResponse.length();

  while (pos < len && n < maxCalls) {
    int eol = modemResponse.indexOf('\n', pos);
    if (eol < 0) eol = len;
    String line = modemResponse.substring(pos, eol);
    pos = eol + 1;

    int idx, dir, stat;
    if (sscanf(line.c_str(), "+CLCC: %d,%d,%d", &idx, &dir, &stat) == 3) {
      out[n].idx = idx;
      out[n].stat = stat;
      n++;
    }
  }
  return n;
}

// Drop only the second leg (anything not on hold), then take the
// held first call back. The first call is never hung up.
void abortSecondLegAndResume() {
  CallInfo calls[7];
  int n = readCalls(calls, 7);

  for (int i = 0; i < n; i++) {
    if (calls[i].stat != 1) {
      sendAT("AT+CHLD=1" + String(calls[i].idx), 8000);
    }
  }

  delay(500);
  sendAT("AT+CHLD=2", 8000);   // retrieve the held call
}

// ---------- CONFERENCE ----------

bool answerIncomingCall() {
  Serial.println("[CALL] Incoming call. Answering (not rejecting)...");

  // Let +CLIP arrive so we know who is calling.
  unsigned long t = millis();
  while (millis() - t < ANSWER_DELAY_MS) {
    pumpModem();
    pumpGPS();
    delay(5);
  }

  if (!sendAT("ATA", 15000)) {
    Serial.println("[CALL] Could not answer.");
    return false;
  }

  callActive = true;
  Serial.print("[CALL] Answered. Caller: ");
  Serial.println(callerNumber.length() ? callerNumber : "unknown");
  sendDashboardEvent("INCOMING_CALL_ANSWERED", "active", "Incoming call answered by ESP32.", false, 0, 0);
  return true;
}

// Active call -> hold -> dial contact -> wait for answer -> merge.
bool conferenceWithContact(const Contact &contact) {
  Serial.print("[CONF] Adding ");
  Serial.print(contact.name);
  Serial.print(" (");
  Serial.print(contact.phone);
  Serial.println(")");

  // 1. Put the caller on hold (stays connected).
  if (!sendAT("AT+CHLD=2", 8000)) {
    Serial.println("[CONF] Hold failed (network may not support it). Call kept.");
    return false;
  }
  delay(500);

  // 2. Dial the contact (semicolon = voice call).
  if (!sendAT(String("ATD") + contact.phone + ";", 10000)) {
    Serial.println("[CONF] Dial failed. Resuming caller.");
    sendAT("AT+CHLD=2", 8000);
    return false;
  }

  // 3. Wait until the contact answers (stat 0 = active).
  CallInfo calls[7];
  bool answered = false;
  unsigned long started = millis();

  while (millis() - started < CALL_RING_TIMEOUT_MS) {
    pumpGPS();
    int n = readCalls(calls, 7);

    bool secondLegPresent = false;
    for (int i = 0; i < n; i++) {
      if (calls[i].stat == 0) answered = true;
      if (calls[i].stat != 1) secondLegPresent = true;
    }

    if (answered) break;

    // Second leg disappeared (busy / rejected), after a short grace time.
    if (n >= 0 && !secondLegPresent && millis() - started > 3000) {
      Serial.println("[CONF] Contact did not answer (busy/rejected).");
      break;
    }

    delay(1000);
  }

  if (!answered) {
    Serial.println("[CONF] No answer. Dropping 2nd leg, resuming caller.");
    sendDashboardEvent("CONFERENCE_FAILED", "active", "Selected contact did not answer; original caller is resumed.", haveLastFix, lastFixLat, lastFixLon, contact.name, contact.phone);
    abortSecondLegAndResume();
    return false;
  }

  // 4. Merge held + active into a conference.
  if (!sendAT("AT+CHLD=3", 8000)) {
    Serial.println("[CONF] Merge failed (no multiparty support?). Resuming caller.");
    sendDashboardEvent("CONFERENCE_FAILED", "active", "Network merge failed; original caller is resumed.", haveLastFix, lastFixLat, lastFixLon, contact.name, contact.phone);
    abortSecondLegAndResume();
    return false;
  }

  Serial.println("[CONF] Conference active.");
  sendDashboardEvent("CONFERENCE_STARTED", "conference", "Caller and selected contact merged into conference.", haveLastFix, lastFixLat, lastFixLon, contact.name, contact.phone);
  sendAT("AT+CLCC", 3000);   // log the call list (mpty flag should be 1)
  return true;
}

// ---------- INCOMING CALL HANDLER ----------

void handleIncomingCall() {
  if (processingEvent || callActive) return;

  processingEvent = true;
  ringPending = false;
  hasTriggered = true;
  lastTriggeredAt = millis();

  // 1. Answer: the caller stays connected for the whole sequence.
  if (!answerIncomingCall()) {
    processingEvent = false;
    return;
  }

  // 2. Position (short wait, falls back to last good fix).
  double lat, lon;
  if (!getPosition(lat, lon)) {
    Serial.println("[STOP] No GPS position. Call stays connected, no conference.");
    processingEvent = false;
    return;
  }

  // 3. Nearest contact, excluding the caller.
  int nearestIndex = findNearestContact(lat, lon, callerNumber);
  if (nearestIndex < 0) {
    Serial.println("[STOP] No contact available. Call stays connected.");
    processingEvent = false;
    return;
  }

  Contact &nearest = contacts[nearestIndex];
  double nearestDistance = distanceKm(lat, lon, nearest.latitude, nearest.longitude);
  sendDashboardEvent("NEAREST_CONTACT_SELECTED", "active",
                     "Nearest registered contact selected by GPS distance.",
                     true, lat, lon, nearest.name, nearest.phone, nearestDistance);

  // 4. Conference the nearest contact into the call.
  bool merged = conferenceWithContact(nearest);

  // 5. Location SMS (works during a call; failure does not affect the call).
  if (merged && SEND_SMS_AFTER_MERGE) {
    sendSMS(nearest.phone, makeLocationSMS(lat, lon));
  }

  callerNumber = "";
  lastTriggeredAt = millis();
  processingEvent = false;
}

// ---------- SETUP ----------

void setup() {
  Serial.begin(115200);
  delay(500);

  modemLine.reserve(256);
  modemResponse.reserve(1800);

  SIM800.begin(SIM800_BAUD, SERIAL_8N1, SIM800_RX, SIM800_TX);
  GPSserial.begin(GPS_BAUD, SERIAL_8N1, GPS_RX, GPS_TX);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  lastWiFiAttemptAt = millis();
  Serial.println("[DASHBOARD] Connecting to development Wi-Fi...");

  Serial.println();
  Serial.println("==================================");
  Serial.println("ESP32 GPS CALL ALERT - CONFERENCE");
  Serial.println("Answer -> GPS -> nearest contact");
  Serial.println("Hold -> dial -> merge (AT+CHLD=3)");
  Serial.println("==================================");

  delay(1500);

  if (!sendAT("AT", 5000)) {
    Serial.println("[FATAL] SIM800A not responding. Check power and UART wiring.");
    return;
  }

  sendAT("ATE0");             // Disable echo
  sendAT("AT+CMEE=2");        // Detailed errors
  sendAT("AT+CLIP=1");        // Caller ID
  sendAT("AT+CMGF=1");        // SMS text mode
  sendAT("AT+CSCS=\"GSM\"");  // SMS charset

  // Should list 3 among the supported values if conferencing is available.
  sendAT("AT+CHLD=?");

  Serial.println("[READY] Waiting for incoming calls...");
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("[DASHBOARD] Wi-Fi connected. ESP32 IP: ");
    Serial.println(WiFi.localIP());
    sendDashboardEvent("DEVICE_READY", "online", "ESP32 modem and GPS firmware ready.", false, 0, 0);
  } else {
    Serial.println("[DASHBOARD] Wi-Fi is not connected yet; reconnect will continue in loop.");
  }
}

// ---------- MAIN LOOP ----------

void loop() {
  pumpGPS();
  pumpModem();
  updateLastFix();

  // Send the ring event outside the UART parser so modem bytes keep being serviced.
  if (pendingRingTelemetry) {
    pendingRingTelemetry = false;
    sendDashboardEvent("INCOMING_CALL_RINGING", "ringing",
                       "SIM800A detected incoming call.", false, 0, 0);
  }

  sendDashboardHeartbeat();

  // A leg ended: check whether any call is still up.
  if (callEndedEvent && !processingEvent) {
    callEndedEvent = false;
    CallInfo calls[7];
    int n = readCalls(calls, 7);
    if (n == 0) {
      callActive = false;
      Serial.println("[CALL] All calls ended.");
      sendDashboardEvent("CALL_ENDED", "ended", "Modem reports that all calls have ended.", haveLastFix, lastFixLat, lastFixLon);
    }
  }

  if (ringPending && !processingEvent && !callActive) {
    if (!hasTriggered ||
        millis() - lastTriggeredAt >= TRIGGER_COOLDOWN_MS) {
      handleIncomingCall();
    } else {
      ringPending = false;
      Serial.println("[INFO] Incoming call ignored during cooldown.");
    }
  }

  delay(2);
}
