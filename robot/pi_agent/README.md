# Raspberry Pi live data agent

> **Prototype for a different hardware layout. Do not install this for the current Jetson Nano + PLC robot.** See [`../HARDWARE_HANDOFF.md`](../HARDWARE_HANDOFF.md) for the current diagram-based architecture and required next steps.

This agent sends live APM GPS/battery/mode and ESP32 sensor readings to the GE-BOT-1 API. It uses the robot bearer token issued by an administrator and keeps failed uploads in a local SQLite outbox until the live API is reachable again.

For the complete hardware/software handoff, ESP32 starter firmware, commissioning checklist, and outstanding hardware inputs, see [`../HARDWARE_HANDOFF.md`](../HARDWARE_HANDOFF.md).

## Account and device setup

1. An administrator opens **Admin → Robots**, registers the physical serial number, and selects the farmer's farm. This links the robot to that farmer account; the farmer does not claim it by serial number or pairing code.
2. The admin copies the one-time `GEBOT_API_URL` and `GEBOT_ROBOT_TOKEN` values shown after registration. If rotating the token, replace the Pi's old token because it is revoked immediately.
3. Install the values in the Pi user's private environment file or service manager. Do not put the bearer token in Git, the browser, or the ESP32 firmware.
4. Connect the Pi to the APM's MAVLink serial stream and the ESP32's USB serial stream, then install this agent.

## Install on Raspberry Pi

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export GEBOT_API_URL="https://ge-bot-1-techfiesta.vercel.app"
export GEBOT_ROBOT_TOKEN="<one-time-token-from-admin>"
export GEBOT_MAVLINK_PORT="/dev/serial0"
export GEBOT_MAVLINK_BAUD="57600"
export GEBOT_SENSOR_SERIAL="/dev/ttyUSB0"
export GEBOT_SENSOR_BAUD="115200"
python agent.py
```

Use the actual serial device names and baud rates configured on the robot. Store environment variables in a private service file on the Pi for unattended startup.

## ESP32 serial record

The ESP32 must emit one UTF-8 JSON object followed by a newline for each sensor sample. GPS is read from APM MAVLink by the Pi. The starter ESP32 firmware is in `../firmware/esp32_sensor/`; its GPIO values must be checked against the real board wiring before flashing. A timestamp is optional; when omitted, the API records receipt time.

```json
{"idempotency_key":"gebot-unit-01-000001","ts":"2027-01-14T10:30:00Z","soil_moisture_raw":2310,"air_temp_c":26.4,"humidity_pct":48.0,"battery_v":12.2}
```

The agent forwards heartbeats, GPS telemetry, and sensor readings to `/api/robot/heartbeat`, `/api/robot/telemetry/batch`, and `/api/robot/readings/batch`. The backend checks the device token and farm geofence. The Pi's SQLite outbox retains queued sensor/API requests through internet drops and retries them when the connection returns.

## Current hardware boundary

This is the live telemetry uplink. It does not yet capture or upload USB webcam photos, load/execute APM patrol missions, or execute website commands. Those need the actual camera trigger/waypoint behavior and verified APM safety configuration. Never test motion commands on a live robot until HOLD, RC override, geofence, obstacle stop, and emergency stop have been checked on the bench and in a clear test area.
