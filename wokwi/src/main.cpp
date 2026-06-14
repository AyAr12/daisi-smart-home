/*
 * Maison intelligente — ESP32
 *
 * - Lit la température toutes les 5 secondes (DHT22 sur D15) et la POSTe à /telemetry
 * - Interroge /status toutes les 1.5 s pour récupérer "LAMP,FAN_PERCENT"
 *   ex: "ON,75"  -> LED allumée, servo à 75% (≈ 135°)
 * - Pilote la LED (D13) et le servo (D14)
 *
 * Wokwi-GUEST WiFi est utilisé : pas de mot de passe.
 * Remplace SERVER_URL par l'URL ngrok donnée au lancement.
 *
 * Bibliothèques nécessaires (déjà incluses dans Wokwi) :
 *   - WiFi
 *   - HTTPClient
 *   - DHT sensor library (Adafruit)
 *   - ESP32Servo
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <DHT.h>
#include <ESP32Servo.h>

// ---------- À modifier ----------
const char* SSID     = "Wokwi-GUEST";
const char* PASSWORD = "";
// L'URL ngrok, par exemple "http://xxxx.ngrok-free.app"
const char* SERVER_URL = "http://xxxx.ngrok-free.app";
// --------------------------------

const int PIN_LED   = 13;
const int PIN_SERVO = 14;
const int PIN_DHT   = 15;

DHT dht(PIN_DHT, DHT22);
Servo fan;

unsigned long lastTelemetry = 0;
unsigned long lastStatus    = 0;
const unsigned long TELEMETRY_MS = 5000;   // toutes les 5 s
const unsigned long STATUS_MS    = 1500;   // toutes les 1.5 s

void connectWiFi() {
  Serial.print("WiFi");
  WiFi.begin(SSID, PASSWORD, 6);
  int tries = 0;
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
    if (tries++ > 40) { Serial.println(" ECHEC"); return; }
  }
  Serial.print(" OK, IP=");
  Serial.println(WiFi.localIP());
}

void setup() {
  Serial.begin(115200);
  delay(200);

  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, LOW);

  fan.attach(PIN_SERVO, 500, 2500);
  fan.write(0);

  dht.begin();

  connectWiFi();
}

// Envoie la température au serveur Flask via ngrok.
void sendTemperature() {
  float t = dht.readTemperature();
  if (isnan(t)) {
    Serial.println("DHT22: lecture invalide");
    return;
  }

  HTTPClient http;
  http.begin(String(SERVER_URL) + "/telemetry");
  http.addHeader("Content-Type", "application/json");
  String body = "{\"temp\":" + String(t, 1) + "}";

  int code = http.POST(body);
  Serial.printf("POST /telemetry %.1f °C -> %d\n", t, code);
  http.end();
}

// Lit l'état attendu (lampe + ventilateur) et applique aux actionneurs.
void pollStatus() {
  HTTPClient http;
  http.begin(String(SERVER_URL) + "/status");
  int code = http.GET();
  if (code == 200) {
    String resp = http.getString();
    resp.trim();
    // Format attendu : "ON,75"
    int comma = resp.indexOf(',');
    if (comma > 0) {
      String lampStr = resp.substring(0, comma);
      int fanPct = resp.substring(comma + 1).toInt();
      fanPct = constrain(fanPct, 0, 100);

      digitalWrite(PIN_LED, lampStr == "ON" ? HIGH : LOW);

      int angle = map(fanPct, 0, 100, 0, 180);
      fan.write(angle);

      Serial.printf("Etat: lampe=%s ventilo=%d%% (servo=%d°)\n",
                    lampStr.c_str(), fanPct, angle);
    }
  } else {
    Serial.printf("GET /status -> %d\n", code);
  }
  http.end();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
    return;
  }

  unsigned long now = millis();
  if (now - lastStatus >= STATUS_MS) {
    lastStatus = now;
    pollStatus();
  }
  if (now - lastTelemetry >= TELEMETRY_MS) {
    lastTelemetry = now;
    sendTemperature();
  }
  delay(50);
}
