# GE-BOT-1 robot software and hardware handoff

This folder is the handoff between the website/software team and the robot hardware team. The app is the source of farmer/farm assignment. A device token identifies the robot to the API; farmers must not enter a robot serial or share this token.

## What is included

- `pi_agent/agent.py`: Raspberry Pi uplink. Reads APM MAVLink GPS, mode, and voltage, reads ESP32 JSON records over USB serial, then posts heartbeat, GPS telemetry, and sensor readings to GE-BOT-1. Failed HTTP uploads are queued in SQLite and retried.
- `firmware/esp32_sensor/`: starter ESP32-S3 Arduino/PlatformIO firmware for soil analog input and DHT11 temperature/humidity. It prints one JSON line every five seconds at 115200 baud.
- `systemd/gebot-pi-agent.service`: optional Linux service template for starting the Pi agent on boot and restarting it after a failure.
- `pi_agent/README.md`: Pi install steps, API contract, and limitations.

## Data path

```text
Soil sensor + DHT11 -> ESP32-S3 --USB serial JSON--> Raspberry Pi
APM 2.8 --MAVLink GPS/status/voltage---------------> Raspberry Pi
Raspberry Pi --HTTPS + per-robot bearer token------> GE-BOT-1 API
```

The admin registers the physical robot serial and assigns it to a farmer's farm in **Admin → Robots**. The admin copies the one-time token to the Pi's private environment file. The database then attributes that robot's incoming telemetry to its assigned farm/account.

## Hardware team: confirm before flashing or powering sensors

1. Record the exact ESP32-S3 board revision and check whether GPIO 4 and GPIO 5 are available on that board. These are starter values in `firmware/esp32_sensor/platformio.ini`; change them to the actual wired GPIOs.
2. Confirm the soil sensor model and whether its output is analog. The firmware currently reports a raw 12-bit ADC value; it does not claim moisture percent. Make sure the sensor output never exceeds the ESP32 input voltage. Add an appropriate divider/conditioning circuit where required.
3. Confirm the DHT11 is wired to the configured data pin and has the required pull-up (many modules include one). If the actual sensor is not DHT11, change the driver and dependency rather than reusing this code unchanged.
4. Confirm common ground and power domains. Do not power motors from the ESP32 or Pi 5 V rail. Keep motor power noise away from sensor/logic power.
5. Confirm the APM MAVLink port, baud rate, and Pi serial-device mapping. Ensure the port is configured for telemetry and is not being used by another process.
6. Confirm the APM voltage value corresponds to the battery pack and is within the app's accepted range (5–30 V).
7. Identify a hardware emergency stop that physically disables motor drive. It must work without the website, Pi, Wi-Fi, or ESP32.

## Flash ESP32 starter firmware

Install PlatformIO, open `robot/firmware/esp32_sensor`, edit the two GPIO build flags after wiring review, then build and upload:

```sh
pio run
pio run --target upload
pio device monitor --baud 115200
```

Expected serial output is one JSON object per line, for example:

```json
{"idempotency_key":"esp32-123456-abc123-0","soil_moisture_raw":2310,"air_temp_c":26.4,"humidity_pct":48.0}
```

This ESP32 firmware does not read GPS, control motors, or accept commands. The Pi reads GPS from the APM, joins it to each sensor sample, and sends both to the API. Missing DHT readings are emitted as JSON `null`.

## Install Pi uplink

Use `pi_agent/README.md` to create a Python virtual environment and install its dependencies. Create `/etc/gebot/robot.env` on the Pi with the one-time values from the admin UI and verified serial ports:

```ini
GEBOT_API_URL=https://ge-bot-1-techfiesta.vercel.app
GEBOT_ROBOT_TOKEN=PASTE_ONE_TIME_ADMIN_TOKEN_HERE
GEBOT_MAVLINK_PORT=/dev/serial0
GEBOT_MAVLINK_BAUD=57600
GEBOT_SENSOR_SERIAL=/dev/ttyUSB0
GEBOT_SENSOR_BAUD=115200
GEBOT_OUTBOX_PATH=/var/lib/gebot/outbox.sqlite3
```

Keep the token only on the Pi; restrict the file to root/service access (`chmod 600`). If the token is rotated in Admin, update this file because the old token is revoked immediately.

To install the optional service, create a `gebot` Linux user, place the agent and virtual environment at the paths in the unit, create `/var/lib/gebot` writable by that user, then:

```sh
sudo install -m 644 robot/systemd/gebot-pi-agent.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now gebot-pi-agent
sudo systemctl status gebot-pi-agent
sudo journalctl -u gebot-pi-agent -f
```

The user must belong to the `dialout` group (the service has it as a supplementary group). Adjust the service paths if the team installs files elsewhere.

## Commissioning order

1. Keep the robot physically restrained or wheels lifted. Verify the emergency stop first.
2. Test ESP32 sensor records in the serial monitor; verify soil raw values move when the sensor changes and DHT values are plausible.
3. Test APM MAVLink reception on the Pi and verify GPS fixes, mode, and battery voltage.
4. Register/assign the robot in the admin panel, start the Pi agent, and confirm the admin robot card receives a recent contact/battery/status.
5. Put GPS points inside the assigned farm boundary and confirm telemetry/readings are accepted. Outside-boundary points should be rejected by the API.
6. Check offline recovery by briefly disconnecting network, confirming an outbox is populated, and restoring network.
7. Only after all sensor and safety checks, plan a separate controlled motion test.

## Still required before a complete autonomous robot

- Exact wiring diagram, sensor part numbers, GPIO/ADC assignments, power requirements, and calibration procedure.
- Tested APM ArduRover parameters, motor output mapping, steering/throttle direction, RC override, geofence, GPS configuration, and failsafe behavior.
- YDLIDAR X2 serial/USB mapping and a tested obstacle-stop path that stops the motor controller locally. The current app/Pi uplink does not read LiDAR or provide an independent obstacle stop.
- Camera model/mount, capture trigger, image framing, storage/network policy, and a tested path to the leaf-scan API. Current Pi agent does not upload camera images.
- A reviewed command protocol and safety interlocks before implementing website start/pause/return commands. Current Pi agent does not fetch or execute website commands.
- Bench tests, emergency-stop tests, and clear-area field tests. Do not use the live website as the only safety control.

The presentation lists components but does not provide enough pin/wiring and motor-controller details to safely complete those hardware-specific modules. Hardware team should return the missing items above before the software team adds sensor calibration, LiDAR handling, camera upload, or motion-command code.
