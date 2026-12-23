#include <WiFi.h>
#include <WiFiManager.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <MPU6050.h>
#include <TinyGPSPlus.h>
#include <DHT.h>
#include <MHZ19.h>
#include <PZEM004Tv30.h>
#include <SoftwareSerial.h>

/* -------- MQTT CONFIG -------- */
const char* MQTT_BROKER = "broker.hivemq.com";
const int MQTT_PORT = 1883;
const char* MQTT_TOPIC = "balance/plantA/line1/esp32_demo_1";
const char* DEVICE_ID = "esp32_demo_1";

/* -------- PINS -------- */
#define DHTPIN 4
#define DHTTYPE DHT11
#define SDA_PIN 21
#define SCL_PIN 22
#define GPS_RX 26
#define GPS_TX 27
#define MHZ_RX 16
#define MHZ_TX 17
#define PZEM_RX 32
#define PZEM_TX 33
#define GREEN_LED 18
#define YELLOW_LED 19
#define RED_LED 23

#define CO2_WARNING_THRESHOLD 1000
#define CO2_DANGER_THRESHOLD 1500

MPU6050 mpu;
TinyGPSPlus gps;
DHT dht(DHTPIN, DHTTYPE);

WiFiClient espClient;
PubSubClient mqttClient(espClient);

HardwareSerial PZEMSerial(1);
HardwareSerial MHZSerial(2);
EspSoftwareSerial::UART GPSSerial;

MHZ19 mhz;
PZEM004Tv30 pzem(PZEMSerial, PZEM_RX, PZEM_TX);

unsigned long lastBlinkTime = 0;
bool greenLedState = false;

/* -------- GPS helper -------- */
void smartDelay(unsigned long ms) {
  unsigned long start = millis();
  do {
    while (GPSSerial.available()) gps.encode(GPSSerial.read());
  } while (millis() - start < ms);
}

/* -------- MQTT -------- */
void connectMQTT() {
  mqttClient.setServer(MQTT_BROKER, MQTT_PORT);
  while (!mqttClient.connected()) {
    mqttClient.connect(DEVICE_ID);
    delay(2000);
  }
}

void setup() {

  Serial.begin(115200);
  delay(3000);

  pinMode(GREEN_LED, OUTPUT);
  pinMode(YELLOW_LED, OUTPUT);
  pinMode(RED_LED, OUTPUT);

  /* -------- WiFiManager -------- */
  WiFiManager wm;
  bool res = wm.autoConnect("Balance-ESP32-Setup");

  if (!res) {
    Serial.println("❌ WiFi failed. Restarting...");
    ESP.restart();
  }

  Serial.println("✅ WiFi connected via WiFiManager");
  Serial.print("IP: ");
  Serial.println(WiFi.localIP());

  mqttClient.setBufferSize(512);

  Wire.begin(SDA_PIN, SCL_PIN);
  mpu.initialize();

  dht.begin();

  GPSSerial.begin(9600, SWSERIAL_8N1, GPS_RX, GPS_TX);

  MHZSerial.begin(9600, SERIAL_8N1, MHZ_RX, MHZ_TX);
  mhz.begin(MHZSerial);
  mhz.autoCalibration(false);

  PZEMSerial.begin(9600, SERIAL_8N1, PZEM_RX, PZEM_TX);

  Serial.println("✅ SYSTEM READY");
}

void loop() {

  if (!mqttClient.connected()) connectMQTT();
  mqttClient.loop();

  smartDelay(1000);

  int16_t ax, ay, az, gx, gy, gz;
  mpu.getMotion6(&ax,&ay,&az,&gx,&gy,&gz);

  float temperature = dht.readTemperature();
  float humidity = dht.readHumidity();

  bool gpsValid = gps.location.isValid();
  double lat = gpsValid ? gps.location.lat() : 0;
  double lon = gpsValid ? gps.location.lng() : 0;
  int satellites = gps.satellites.value();

  int co2_ppm = mhz.getCO2();
  if (co2_ppm < 0 || co2_ppm > 5000) co2_ppm = 400;

  float voltage = pzem.voltage();
  float current = pzem.current();
  float power = pzem.power();

  if (isnan(voltage)) voltage = 0;
  if (isnan(current)) current = 0;
  if (isnan(power)) power = 0;

  if (millis() - lastBlinkTime > 3000) {
    lastBlinkTime = millis();
    greenLedState = !greenLedState;
    digitalWrite(GREEN_LED, greenLedState);
  }

  if (co2_ppm >= CO2_DANGER_THRESHOLD) {
    digitalWrite(RED_LED, HIGH);
    digitalWrite(YELLOW_LED, LOW);
  }
  else if (co2_ppm >= CO2_WARNING_THRESHOLD) {
    digitalWrite(YELLOW_LED, HIGH);
    digitalWrite(RED_LED, LOW);
  }
  else {
    digitalWrite(YELLOW_LED, LOW);
    digitalWrite(RED_LED, LOW);
  }

  StaticJsonDocument<512> doc;

  doc["device_id"] = DEVICE_ID;
  doc["voltage"] = voltage;
  doc["current"] = current;
  doc["power"] = power;
  doc["co2_ppm"] = co2_ppm;
  doc["temperature"] = temperature;
  doc["humidity"] = humidity;

  JsonObject mpuObj = doc.createNestedObject("mpu");
  mpuObj["ax"] = ax;
  mpuObj["ay"] = ay;
  mpuObj["az"] = az;
  mpuObj["gx"] = gx;
  mpuObj["gy"] = gy;
  mpuObj["gz"] = gz;

  JsonObject gpsObj = doc.createNestedObject("gps");
  gpsObj["lat"] = lat;
  gpsObj["lon"] = lon;
  gpsObj["satellites"] = satellites;
  gpsObj["valid"] = gpsValid;

  char payload[512];
  serializeJson(doc, payload);

  mqttClient.publish(MQTT_TOPIC, payload);

  Serial.println(payload);
  delay(2000);
}
