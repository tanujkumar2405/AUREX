/*
  AUREX ESP32 provisioning + node firmware
  Board: ESP32 Dev Module / ESP-WROOM-32
  Libraries:
    - ArduinoWebsockets by gilmaimon
  Uses built-in WiFi, WebServer, DNSServer and Preferences libraries.

  First boot (or when Wi-Fi connection fails):
    1. ESP32 creates AUREX-SETUP-XXXX Wi-Fi AP.
    2. Setup password is printed to Serial Monitor (115200).
    3. Connect laptop/phone to that AP and open http://192.168.4.1
    4. Scan/select 2.4 GHz Wi-Fi, enter password, AUREX laptop IP,
       port 8765 and pairing token, then Save.
    5. ESP32 stores credentials in NVS Preferences and reboots.
  BOOT button: short press sends a button event while connected.
  Do not hold BOOT while resetting; GPIO0 is the ESP32 boot strap pin.
*/

#include <WiFi.h>
#include <WebServer.h>
#include <DNSServer.h>
#include <Preferences.h>
#include <ArduinoWebsockets.h>

using namespace websockets;

static const char* DEVICE_ID = "aurex-esp32-01";
static const uint16_t DEFAULT_PORT = 8765;
static const int BOOT_BUTTON = 0;
static const byte DNS_PORT = 53;

WebServer server(80);
DNSServer dnsServer;
Preferences prefs;
WebsocketsClient ws;

String wifiSsid, wifiPassword, coreIp, pairingToken;
uint16_t corePort = DEFAULT_PORT;
String apSsid, apPassword;
bool provisioning = false;
bool wsConnected = false;
unsigned long lastPing = 0, lastReconnect = 0, lastButtonChange = 0;
bool lastButtonState = HIGH;
bool buttonWasPressed = false;

String htmlEscape(const String& in) {
  String out = in;
  out.replace("&", "&amp;"); out.replace("<", "&lt;");
  out.replace(">", "&gt;"); out.replace("\"", "&quot;");
  out.replace("'", "&#39;");
  return out;
}

String setupPage() {
  int count = WiFi.scanNetworks(false, true);
  String options = "<option value=\"\">Select Wi-Fi network</option>";
  for (int i = 0; i < count; i++) {
    String ssid = WiFi.SSID(i);
    if (ssid.length()) {
      options += "<option value=\"" + htmlEscape(ssid) + "\">";
      options += htmlEscape(ssid) + " (" + String(WiFi.RSSI(i)) + " dBm)</option>";
    }
  }
  WiFi.scanDelete();

  String page = R"HTML(
<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AUREX Wi-Fi Setup</title><style>
body{font:16px Arial;background:#081321;color:#eef6ff;margin:0;padding:22px}
main{max-width:520px;margin:auto;background:#122238;padding:22px;border-radius:16px}
h1{color:#68d7ff}label{display:block;margin-top:14px;color:#b9cce0}
input,select{width:100%;padding:12px;margin-top:6px;box-sizing:border-box;border-radius:8px;border:1px solid #45617d;background:#081321;color:white}
button{margin-top:20px;width:100%;padding:13px;background:#0787b7;color:white;border:0;border-radius:9px;font-weight:bold}
small{color:#9ab1c9;line-height:1.5}.note{background:#1a3049;padding:12px;border-radius:9px}
</style></head><body><main><h1>AUREX setup</h1>
<p>Connect this ESP32 node to your 2.4 GHz Wi-Fi network.</p>
<form method="POST" action="/save">
<label>Available Wi-Fi networks</label><select id="ssidSelect" onchange="document.getElementById('ssid').value=this.value">)HTML";
  page += options;
  page += R"HTML(</select>
<label>Wi-Fi name (SSID)</label><input id="ssid" name="ssid" maxlength="32" required>
<label>Wi-Fi password</label><input name="password" type="password" maxlength="64" autocomplete="new-password">
<label>Laptop AUREX Core IP address</label><input name="core" value="192.168.1.24" required>
<label>AUREX Core port</label><input name="port" type="number" value="8765" min="1" max="65535" required>
<label>AUREX pairing token</label><input name="token" type="password" minlength="24" required>
<button type="submit">Save and connect</button></form>
<p class="note"><small>Use a 2.4 GHz Wi-Fi network. Your laptop and ESP32 must be on the same local network. Credentials are stored in ESP32 NVS flash. This setup page is available only on the temporary AUREX setup Wi-Fi.</small></p>
</main></body></html>)HTML";
  return page;
}

void startProvisioning() {
  provisioning = true;
  ws.close();
  WiFi.disconnect(true, true);
  WiFi.mode(WIFI_AP_STA);
  uint64_t mac = ESP.getEfuseMac();
  char suffix[5];
  snprintf(suffix, sizeof(suffix), "%04X", (uint16_t)(mac & 0xFFFF));
  apSsid = String("AUREX-SETUP-") + suffix;
  apPassword = String("Aurex-") + suffix;
  WiFi.softAP(apSsid.c_str(), apPassword.c_str());
  dnsServer.start(DNS_PORT, "*", WiFi.softAPIP());
  server.on("/", HTTP_GET, []() { server.send(200, "text/html", setupPage()); });
  server.on("/save", HTTP_POST, []() {
    String ssid = server.arg("ssid"); ssid.trim();
    String pass = server.arg("password");
    String core = server.arg("core"); core.trim();
    String token = server.arg("token"); token.trim();
    long port = server.arg("port").toInt();
    if (!ssid.length() || !core.length() || token.length() < 24 || port < 1 || port > 65535) {
      server.send(400, "text/plain", "Invalid setup details. Go back and check the fields.");
      return;
    }
    prefs.begin("aurex", false);
    prefs.putString("ssid", ssid);
    prefs.putString("pass", pass);
    prefs.putString("core", core);
    prefs.putUShort("port", (uint16_t)port);
    prefs.putString("token", token);
    prefs.end();
    server.send(200, "text/html", "<h2>AUREX settings saved.</h2><p>Device is restarting and will connect to your Wi-Fi.</p>");
    delay(1200);
    ESP.restart();
  });
  server.onNotFound([]() { server.sendHeader("Location", "/", true); server.send(302, "text/plain", ""); });
  server.begin();
  Serial.println("\n=== AUREX WI-FI SETUP ===");
  Serial.println("Wi-Fi name: " + apSsid);
  Serial.println("Wi-Fi password: " + apPassword);
  Serial.println("Open: http://192.168.4.1");
}

String makeWsUrl() {
  return "ws://" + coreIp + ":" + String(corePort) +
         "/ws/device?token=" + pairingToken + "&id=" + DEVICE_ID;
}

void onWsMessage(WebsocketsMessage message) {
  Serial.println("AUREX Core: " + message.data());
  if (message.data().indexOf("\"type\":\"hello\"") >= 0) wsConnected = true;
}

bool connectWiFi(uint32_t timeoutMs) {
  WiFi.mode(WIFI_STA);
  WiFi.begin(wifiSsid.c_str(), wifiPassword.c_str());
  Serial.print("Connecting to Wi-Fi");
  uint32_t started = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - started < timeoutMs) {
    delay(350); Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("Wi-Fi connected. ESP32 IP: ");
    Serial.println(WiFi.localIP());
    return true;
  }
  return false;
}

void connectCore() {
  if (WiFi.status() != WL_CONNECTED || ws.available()) return;
  ws.onMessage(onWsMessage);
  Serial.println("Connecting to AUREX Core at " + coreIp);
  wsConnected = ws.connect(makeWsUrl());
}

void loadSettings() {
  prefs.begin("aurex", true);
  wifiSsid = prefs.getString("ssid", "");
  wifiPassword = prefs.getString("pass", "");
  coreIp = prefs.getString("core", "192.168.1.24");
  corePort = prefs.getUShort("port", DEFAULT_PORT);
  pairingToken = prefs.getString("token", "");
  prefs.end();
}

void setup() {
  Serial.begin(115200);
  pinMode(BOOT_BUTTON, INPUT_PULLUP);
  loadSettings();

  if (!wifiSsid.length() || !pairingToken.length() || !connectWiFi(18000)) {
    startProvisioning();
    return;
  }
  connectCore();
}

void loop() {
  if (provisioning) {
    dnsServer.processNextRequest();
    server.handleClient();
    delay(2);
    return;
  }

  ws.poll();
  if (WiFi.status() != WL_CONNECTED) {
    wsConnected = false;
    if (millis() - lastReconnect > 6000) {
      lastReconnect = millis();
      WiFi.reconnect();
    }
  } else if (!ws.available() && millis() - lastReconnect > 5000) {
    lastReconnect = millis();
    connectCore();
  }

  if (ws.available() && millis() - lastPing > 10000) {
    lastPing = millis();
    String payload = String("{\"type\":\"ping\",\"uptime_ms\":") +
      String(millis()) + ",\"rssi\":" + String(WiFi.RSSI()) + "}";
    ws.send(payload);
  }

  bool buttonState = digitalRead(BOOT_BUTTON);
  if (lastButtonState == HIGH && buttonState == LOW && millis() - lastButtonChange > 250) {
    lastButtonChange = millis();
    buttonWasPressed = true;
  }
  if (lastButtonState == LOW && buttonState == HIGH && buttonWasPressed) {
    buttonWasPressed = false;
    if (ws.available()) ws.send("{\"type\":\"button\",\"button\":\"BOOT\",\"action\":\"press\"}");
    Serial.println("BOOT button event sent.");
  }
  lastButtonState = buttonState;
  delay(5);
}
