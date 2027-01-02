# GE-BOT-1 current robot architecture handoff

This guide reflects the current whiteboard diagram shared by the hardware team. It supersedes the earlier Raspberry Pi/APM/ESP32 prototype files in `pi_agent/`, `firmware/esp32_sensor/`, and `systemd/`. **Do not flash or install those prototype files on the pictured robot.** They expect hardware this robot does not show.

There is also a newer, separate scan-agent package in [`pi_scan/`](pi_scan/README.md), built from the later Raspberry Pi scan brief. It expects a Raspberry Pi, USB camera, GPIO stop signal, ESP32 serial, and GPS receiver. The whiteboard diagram still does not show those parts, so `pi_scan/` is not validated for the pictured Jetson/PLC robot either. Use that folder only if the hardware team confirms the Pi-based scan unit is part of the build.

## Architecture shown in the diagram

- **Jetson Nano** is the robot computer/master. It runs Ubuntu 18.04 (as written on the board), ROS 2, SLAM, and Nav2. LiDAR X2 and an IMU feed the ROS stack.
- **Laptop** is also shown as a master/development computer, with Ryzen CPU, Ubuntu labelled “22.2” (please verify whether this means Ubuntu 22.04), and RViz for visualization/programming.
- **PLC AS228T** is shown as a slave connected to the Jetson by Ethernet. It drives the left/right motor driver system and receives a laser sensor labelled LX-R100.
- The note from the team says the PLC uses ladder-diagram programming and no ESP32 code is being written.

So, there is no ESP32 in the current data path. The PLC ladder logic and the Jetson ROS 2 software are separate programs. RViz is a visualization/development tool; it is not the robot's live website connection by itself.

## What the software team can build

1. **Jetson ROS 2 to website gateway:** a ROS 2 node on the Jetson reads approved ROS topics (for example robot mode, battery, and position) and posts them to the existing GE-BOT-1 robot API with the per-robot token.
2. **ROS configuration/launch files:** configure LiDAR and IMU drivers, SLAM/Nav2, transforms, map frame, and the gateway node. Hardware drivers and topic names must match the actual setup.
3. **PLC adapter only after protocol confirmation:** if the Jetson must read status or send a command over Ethernet, implement the confirmed protocol and register map. Do not assume Modbus TCP or invent register addresses from the PLC model name.
4. **Website assignment:** an admin registers the robot and assigns it to a farmer's farm. The Jetson gateway uses that robot's one-time device token; the farmer does not pair by serial number.

The previous `pi_agent/agent.py` is only an example for a different Raspberry Pi + APM + ESP32 layout. It reads MAVLink and ESP32 USB serial, so it is not the Jetson/PLC bridge. The previous ESP32 sketch likewise does not belong on this robot.

## Information still needed before writing a working Jetson/PLC integration

Please have the hardware team provide:

1. Exact Jetson Nano module/carrier board and the actual OS image/version; confirm the ROS 2 distro and Nav2/SLAM versions installed.
2. Exact PLC manufacturer/model, Ethernet protocol (for example, the vendor's protocol or Modbus TCP if the manual confirms it), port/address settings, and the approved register map/data types for robot status and commands.
3. ROS 2 topic names and message types from the running Jetson. Capture these from the robot with `ros2 topic list -t`; for relevant topics also provide a safe sample from `ros2 topic echo <topic>`.
4. Source for **global latitude/longitude** and **battery voltage**. The diagram shows LiDAR/IMU and a PLC laser sensor, but no GNSS receiver or battery monitor. Nav2 SLAM map coordinates are local coordinates and cannot be sent as farm latitude/longitude without a GPS source or a carefully surveyed map-to-earth anchor. The current website telemetry endpoint expects geographic coordinates for mapped observations and a valid battery reading for heartbeat.
5. Whether the website is allowed to issue movement commands. If yes, provide the command list and explain which PLC/ROS component enforces local emergency stop, obstacle stop, loss-of-network behavior, and manual override. The physical safety system must remain effective without the website or internet.
6. Camera model/interface and how a scan should be triggered, if robot camera images are expected to appear in Leaf Scan.

## Compatibility check to do first

The board says Ubuntu 18.04 for the Jetson. ROS 2 Eloquent documentation lists Ubuntu 18.04 as supported, but marks Eloquent as end-of-life. Foxy-era ROS 2 binaries targeted Ubuntu 20.04, and Nav2 availability depends on the exact ROS 2 distribution. Confirm the installed distribution and verify that its Nav2 packages actually build/run on the Jetson before writing a package against that environment. [ROS 2 Eloquent installation docs](https://docs.ros.org/en/eloquent/Installation/Linux-Install-Binary.html) · [Nav2 install docs](https://docs.nav2.org/lyrical/getting_started/build_and_install/local_installation/)

## Expected live data path after those details are confirmed

```text
LiDAR X2 + IMU -> ROS 2 SLAM/Nav2 on Jetson -> ROS-to-website gateway -> GE-BOT-1 API
PLC laser input + motor driver <- PLC ladder logic <- confirmed Ethernet interface (if exposed)
Laptop/RViz -> visualization and development; not the cloud gateway
```

The gateway should use HTTPS and the admin-issued device token, retry temporary network failures locally, and send only fields supported by the API. Do not put the token in the PLC ladder project, RViz config, browser, or Git. The gateway should report telemetry only after a valid location/battery source is identified.

## Safe integration order

1. Hardware team confirms the wiring and manuals; software team confirms Jetson OS/ROS/Nav2 versions.
2. Run ROS drivers and inspect topic names/types with the motors disabled.
3. Confirm which data are local map coordinates and which are real global coordinates; do not label local SLAM coordinates as GPS.
4. Confirm PLC protocol/registers and test read-only status exchange first.
5. Build and test the Jetson gateway against a non-moving robot and a test account/farm.
6. Validate physical E-stop, obstacle stop, manual override, geofence, and link-loss behavior before any website-triggered movement.

Until the numbered inputs above are known, the code can only be a generic scaffold. A real PLC adapter or safe motion-command implementation cannot be correctly filled in from this diagram alone.
