# GE-BOT-1 Raspberry Pi scan agent

This is a separate, offline-first Pi program for the workflow in the team's
`GE-BOT1 Pi scan software brief.pdf`. It waits for a configured GPIO stop
signal, captures a USB camera frame, runs the bundled ONNX crop/disease models,
reads one ESP32 JSON-lines sample and a GPS NMEA fix, saves a durable package to
SQLite, then uploads the photo scan to GE-BOT-1 when HTTPS is available.

## Important hardware fit

This folder follows the new Pi brief. It is not the current robot architecture
shown in the earlier whiteboard: that diagram has a Jetson Nano, ROS 2, and a
PLC, and does not show a Raspberry Pi, USB camera, GPS receiver, or ESP32. The
Pi agent must not be installed on that Jetson/PLC robot until the team confirms
that the Pi and listed peripherals are actually part of the built machine.

The following connections are configurable, but their real values must be
confirmed on the bench:

* A stop signal connected through a **3.3 V-safe isolated interface** to a Pi
  GPIO. Never connect a PLC 24 V output directly to a Pi pin.
* A USB UVC camera visible as `/dev/video0` (or another configured index).
* ESP32 USB serial emitting one JSON object per line at the configured baud.
* A GPS receiver emitting NMEA sentences on its own serial device.

The GPIO number, signal polarity, camera index, serial device names, baud
rates, camera framing, ESP32 sensor calibration, and battery source are not
specified by the brief. Defaults below are examples, not verified wiring.
This software does not control motors, PLC outputs, or robot motion.

## What a scan does

1. Detect a rising active stop signal. `--once` skips GPIO for a bench capture.
2. Save a JPEG in the configured photo folder.
3. Run the local crop gate and crop-restricted disease classifier.
4. Read the latest ESP32 JSON record and a fresh GPS fix, if available.
5. Store the image path, model result, sensor values, GPS (or explicit no-fix),
   and UTC capture time in a local SQLite outbox before trying the network.
6. Upload the image to the robot scan endpoint. The website runs its own trusted
   inference on that image. If GPS exists, the agent also uploads the sensor
   readings to the mapped farm. A photo without GPS can still be saved on the
   website, but the sensor reading stays only in the local SQLite package
   because the current farm-reading API requires a location.

For each locally likely disease match, the report also includes verified
project guidance: cultural/biological practices and any verified chemical
options with their source, dose, safety note, and harvest waiting period. It
does not show disease-specific remedies for an uncertain result. The local
JSON report is saved beside each JPEG as `<scan-id>.report.json`, and the same
result is printed to the Pi service log. The phone dashboard gets the photo
and its own website-generated diagnosis and recommendations.

The Pi's result is retained locally as evidence. The website does not trust a
client-supplied diagnosis as authoritative; it reruns the server model when
the image arrives. For an offline visit, the local result remains available in
the SQLite package and the JPEG remains on the Pi.

## Model coverage and honest limits

The copied model files are the current GE-BOT-1 ONNX artifacts. The disease
classifier has 30 output classes across these eight crops:

* chilli
* cotton
* grape
* groundnut
* maize
* potato
* sugarcane
* tomato

The website's crop catalog is larger, but these are the crops with disease
labels in this classifier. Other catalog crops return
`unsupported_crop_configuration`; this bundle does not invent disease labels
for them.

The current saved validation report says 95.97% accuracy among accepted
predictions at 70.92% coverage on its validation split. That is not a field
accuracy guarantee and is not an independent test on Raspberry Pi camera
photos. Low-confidence or close predictions are returned as `uncertain`, not
upgraded to a disease diagnosis. The crop gate itself can reject supported
field photos; offline Pi software has no cloud crop-scope fallback, so such a
case is saved as `crop_unverified` and should be reviewed/retaken. Do not
describe the model as 85-90% accurate on live farm data until a held-out field
evaluation supports that claim.

## Install (Raspberry Pi OS 64-bit)

Use the official [Raspberry Pi OS downloads](https://www.raspberrypi.com/software/operating-systems/) to choose a 64-bit image supported by your exact Pi. ONNX Runtime documents its CPU package for Arm systems (`pip install onnxruntime`); verify the wheel installs on your board/OS before wiring the scan loop. This repo was built and checked on a desktop, not on the team's Pi hardware. See [ONNX Runtime's Python installation guide](https://onnxruntime.ai/docs/get-started/with-python).

```sh
sudo apt update
sudo apt install -y python3-venv python3-pip python3-opencv v4l-utils
sudo install -d -m 755 /opt/gebot/pi_scan
sudo cp -a robot/pi_scan/. /opt/gebot/pi_scan/
sudo chown -R root:root /opt/gebot/pi_scan
cd /opt/gebot/pi_scan
python3 -m venv .venv --system-site-packages
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
sudo install -d -m 750 /etc/gebot
sudo cp config.example.env /etc/gebot/pi-scan.env
```

Edit `/etc/gebot/pi-scan.env` with the device paths, verified GPIO signal,
camera index, and robot token issued by an admin. Restrict that file:

```sh
sudo chown root:root /etc/gebot/pi-scan.env
sudo chmod 600 /etc/gebot/pi-scan.env
```

Create the service account and writable directories before enabling systemd.
Check which `gpio`, `video`, and `dialout` groups exist on the installed Pi OS;
adjust the service's `SupplementaryGroups` line if names differ.

```sh
sudo useradd --system --create-home --home-dir /var/lib/gebot gebot
sudo install -d -o gebot -g gebot -m 750 /var/lib/gebot/pi-scan/photos
sudo chown -R gebot:gebot /var/lib/gebot/pi-scan
```

The `.env` file is documentation for a systemd environment file; Python does
not auto-load it. For a one-off bench run, export its values in the shell. For
the service, set `EnvironmentFile=/etc/gebot/pi-scan.env` in the service unit.

## Bench checks

1. Check the camera without the robot moving: `v4l2-ctl --list-devices`.
2. Check serial paths with `ls -l /dev/serial/by-id/` and confirm baud rates.
3. Verify the stop signal with a multimeter/isolated interface and the motors
   disabled. Do not test unknown PLC wiring on a Pi GPIO.
4. Run one local capture and inference: `/opt/gebot/pi_scan/.venv/bin/python /opt/gebot/pi_scan/agent.py --once --no-upload`.
5. Inspect the saved JPEG and SQLite row, including whether GPS says no fix.
6. With the correct admin-issued token and a non-moving test robot, run
   `/opt/gebot/pi_scan/.venv/bin/python /opt/gebot/pi_scan/agent.py --once` and confirm the scan appears in that
   assigned farmer's dashboard.
7. Only then install the systemd service and test the stop-trigger loop.

Run continuously after setting the systemd environment file:

```sh
sudo install -m 644 gebot-pi-scan.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now gebot-pi-scan
sudo journalctl -u gebot-pi-scan -f
```

## ESP32 line format

The agent accepts the existing starter sketch's JSON-per-line style. Fields
are optional except that at least one reading must be present. Timestamp and
battery are optional; absent values are stored as absent, never guessed.

```json
{"idempotency_key":"esp32-boot-00042","soil_moisture_raw":2310,"air_temp_c":26.4,"humidity_pct":48.0,"battery_v":12.2}
```

`soil_moisture_raw` needs a dry/wet calibration in the admin robot record for
the website to show a percentage. The current example ESP32 sketch does not
measure battery voltage; a real battery reader must be provided by hardware.

## Account and API setup

An administrator registers the physical robot under **Admin → Robots**, assigns
it to a farmer/farm, and securely installs that robot's bearer token on the Pi.
The token is not stored in this folder or in the ESP32. `GEBOT_API_URL` should
be the live GE-BOT-1 origin. The scan endpoint is `/api/robot/scans`; sensor
records use `/api/robot/readings/batch`. Failed HTTP requests stay queued in
SQLite and are retried. HTTP 4xx errors also remain queued and are logged; fix
the cause (token, assignment, geofence, payload) before restarting/retrying.
If a photo uploads without GPS while sensor values were present, the SQLite
row is marked `partial_no_gps`: the website has the photo scan, while the raw
sensor values and explicit no-fix record remain on the Pi.

## Teammate checklist

Before calling this robot-ready, fill in the actual camera, stop signal,
ESP32/GPS serial ports and protocol, Raspberry Pi model/OS, crop-per-stop
source, and tested power/battery source. Run the camera/model and no-network
outbox checks before mounting the Pi. Keep the motor E-stop and PLC safety
logic independent of this program and independent of internet access.
