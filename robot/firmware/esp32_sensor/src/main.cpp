// Prototype only for an ESP32 + DHT11/analog-soil setup. The current robot
// diagram uses a Jetson Nano and PLC and does not show an ESP32. Do not flash
// this sketch on the current robot; see robot/HARDWARE_HANDOFF.md.
#include <Arduino.h>
#include <DHT.h>
#include <esp_system.h>

// Starter pins only. Confirm them against the team's ESP32-S3 board and wiring
// before connecting sensors. Configure in platformio.ini build_flags.
#ifndef GEBOT_SOIL_ADC_PIN
#error "Set GEBOT_SOIL_ADC_PIN to the wired soil sensor analog GPIO"
#endif
#ifndef GEBOT_DHT_PIN
#error "Set GEBOT_DHT_PIN to the wired DHT11 data GPIO"
#endif

constexpr uint32_t SERIAL_BAUD = 115200;
constexpr uint32_t SAMPLE_INTERVAL_MS = 5000;
constexpr uint8_t DHT_MODEL = DHT11;

DHT dht(GEBOT_DHT_PIN, DHT_MODEL);
uint32_t lastSampleAt = 0;
uint32_t sequenceNumber = 0;
uint32_t bootNonce = 0;

void printNullableFloat(float value, uint8_t decimals) {
  if (isnan(value) || isinf(value)) {
    Serial.print("null");
  } else {
    Serial.print(value, decimals);
  }
}

void emitReading() {
  const int soilRaw = analogRead(GEBOT_SOIL_ADC_PIN);
  const float humidity = dht.readHumidity();
  const float airTempC = dht.readTemperature();

  // One JSON object per line is the Pi agent's serial protocol. Keep all
  // diagnostics off this port so log text cannot be mistaken for sensor data.
  Serial.print("{\"idempotency_key\":\"esp32-");
  Serial.print(static_cast<uint32_t>(ESP.getEfuseMac()), HEX);
  Serial.print('-');
  Serial.print(bootNonce, HEX);
  Serial.print('-');
  Serial.print(sequenceNumber++);
  Serial.print("\",\"soil_moisture_raw\":");
  Serial.print(soilRaw);
  Serial.print(",\"air_temp_c\":");
  printNullableFloat(airTempC, 1);
  Serial.print(",\"humidity_pct\":");
  printNullableFloat(humidity, 1);
  Serial.println('}');
}

void setup() {
  Serial.begin(SERIAL_BAUD);
  analogReadResolution(12);
  analogSetPinAttenuation(GEBOT_SOIL_ADC_PIN, ADC_11db);
  dht.begin();
  bootNonce = esp_random();
  lastSampleAt = millis() - SAMPLE_INTERVAL_MS;
}

void loop() {
  const uint32_t now = millis();
  if (now - lastSampleAt >= SAMPLE_INTERVAL_MS) {
    lastSampleAt = now;
    emitReading();
  }
  delay(10);
}
