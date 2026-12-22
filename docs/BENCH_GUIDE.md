# STM32F411 Bench Guide

Read this before connecting power. Stage 1 uses only the STM32 board and ST-Link. Keep motors, servo, RFID, sensors and battery hardware disconnected.

## 1. Inspect and prepare

1. Remove the board from its ESD bag and confirm the main chip reads `STM32F411CEU6`.
2. Compare the physical board with its V3.0 pinout. Do not rely solely on a generic Black Pill image.
3. Solder the required headers and inspect for bridges, reversed connectors and poor joints.
4. Use a multimeter to check that the relevant 3V3/GND connections are not shorted.
5. Remember that the onboard PC13 LED is commonly active-low on this board style.

## 2. Connect ST-Link

The STM32's four-pin SWD header is labeled GND, SCK, DIO and 3V3.

| ST-Link signal | STM32 signal |
|---|---|
| GND | GND |
| SWCLK | SCK |
| SWDIO | DIO |
| 3.3 V / target reference | 3V3, only as required by the exact dongle documentation |
| RST, optional | NRST, if used |

Low-cost ST-Link clones vary in whether their 3.3 V pin powers the target or is used as a reference. Confirm the seller's pinout. A common arrangement powers only the STM32 board from the dongle's 3.3 V during flashing, with the STM32 USB cable disconnected. Do not connect both ST-Link 3.3 V power and board USB power unless the exact hardware arrangement supports it.

Never use the ST-Link 5 V output on the STM32 3V3 pin. Never power motors from the ST-Link.

## 3. Install tools

On Windows PowerShell, using Python from python.org:

```powershell
py -m pip install platformio pyserial
```

On Raspberry Pi/Linux, use the project-local setup instead of installing packages system-wide:

```bash
bash scripts/pi_bootstrap.sh --with-platformio
```

This creates `.venv`, installs pyserial and PlatformIO, runs host checks and compiles the firmware without uploading. On subsequent Pi commands, replace `python` with `.venv/bin/python`. Use `bash scripts/pi_bootstrap.sh` without `--with-platformio` if you only need the Python tools. No script installs the Pi OS or erases a microSD card.

On other Linux systems, a manual alternative is:

```bash
python3 -m pip install platformio pyserial
```

You may instead use the PlatformIO extension in VS Code. The commands below assume the package has been extracted and your terminal is at its root directory.

## 4. Build and upload

```bash
python -m platformio run -e blackpill_f411ce
python -m platformio run -e blackpill_f411ce -t upload
```

On Windows, `py -m platformio` can be used in place of `python -m platformio`.

If upload fails, record the complete error. Check USB cable, ST-Link drivers, GND/SWCLK/SWDIO continuity, target power and the selected port. Do not repeatedly connect/disconnect random pins.

## 5. Identify the USB serial port

After flashing, use one safe power arrangement and connect the STM32 USB connector to the PC/Pi. The supplied build enables USB CDC.

- Windows: check Device Manager for the new COM port.
- Raspberry Pi/Linux: check `ls /dev/ttyACM* /dev/ttyUSB*` before and after connection.

Save a non-destructive inventory before opening the port:

```bash
python tools/check_environment.py
```

The command writes `artifacts/environment.json`, including pyserial's port list and `dfu-util -l` output if `dfu-util` is installed. A candidate serial port or STM32 DFU line is not proof of firmware upload, USB CDC operation or control behavior. If `dfu-util` is absent, detection is reported as skipped rather than as a failed board test.

The serial baud setting is conventional for USB CDC; the physical USB rate is not the same as a 115200-baud UART wire.

## 6. Run the automated nine-check regression

Preview the exact sequence without opening hardware:

```bash
python tools/board_regression.py --plan
```

Keep every actuator and external module disconnected. Replace `COM5` with the actual port and run:

```bash
python tools/board_regression.py --port COM5
```

On Raspberry Pi, use `.venv/bin/python` and a device such as `/dev/ttyACM0`. The runner requires:

1. B01: matching CRC-valid PONG.
2. B02: CLEAR followed by IDLE/NONE and zero motion fields.
3. B03: ARM acknowledgement and RUN status.
4. B04: 20 Hz-refreshed 200/200 mm/s straight commands with nonzero **simulated** feedback.
5. B05: 20 Hz-refreshed 150/350 mm/s differential commands with unequal **simulated** feedback.
6. B06: STOP, IDLE and zero targets/simulated feedback/duty.
7. B07: ESTOP and zero motion fields.
8. B08: explicit recovery/re-arm, one velocity command, then no refresh until FAULT/COMM_TIMEOUT and zero motion fields are observed.
9. B09: final CLEAR recovery to IDLE/NONE.

It writes `artifacts/board_regression.json` and `artifacts/board_regression.csv`, fails on malformed/CRC-invalid received frames, and returns nonzero on any failure. After a failure it attempts ESTOP; an unacknowledged ESTOP is prominently reported, not assumed successful. Do not rerun with motors attached: this firmware is actuator-disabled and its feedback remains simulated.

## 7. Run the basic manual checks for diagnosis

Replace `COM5` with your port. On Raspberry Pi, use a value such as `/dev/ttyACM0`.

```bash
python tools/bench_console.py ping --port COM5
python tools/bench_console.py demo --port COM5 --output artifacts/bench_log.csv
```

A valid ping must produce a decoded `PONG`. The demo requires valid PONG/ARM/STOP replies, sends straight and differential commands at 20 Hz, and saves decoded status samples. It does not enable actuators.

Expected high-level behavior:

1. Startup status is IDLE with no fault.
2. ARM enters RUN.
3. Target and simulated values change during the two motion phases.
4. STOP returns to IDLE and zeroes targets/output.
5. No `CRC_ERROR`, `REJECTED` or unexpected `COMM_TIMEOUT` appears during a continuously refreshed demo.

Transmission alone is not a pass; inspect the replies and CSV.

## 8. Test ESTOP and recovery manually

```bash
python tools/bench_console.py arm --port COM5
python tools/bench_console.py estop --port COM5
python tools/bench_console.py monitor --port COM5
```

Observe `ESTOP` in STATUS. Stop monitor mode with Ctrl+C, then run:

```bash
python tools/bench_console.py clear --port COM5
```

Confirm IDLE. A physical-board log or screen recording should capture the observed transitions.

## 9. Inject a communication timeout manually

1. ARM the controller and begin the demo.
2. Interrupt the host process with Ctrl+C while it is in RUN so velocity frames stop.
3. Reconnect with monitor mode.
4. Confirm that after more than 500 ms without velocity commands the controller reports `FAULT` and `COMM_TIMEOUT` with zero targets/duty.
5. Run CLEAR and confirm IDLE.

If the host process closes the USB device and the board resets when it is reopened, document that behavior and capture the fault before reconnecting if necessary. Do not mark this test passed without observing the fault state.

## 10. ROS 2 bridge — later bench step

The package uses standard `rclpy` APIs but has not been built/run here. In a ROS 2 environment supported by your OS:

```bash
cd ros2_ws
rosdep install --from-paths src --ignore-src -r -y
colcon build --symlink-install
source install/setup.bash
ros2 launch robot_bringup robot_bringup.launch.py
```

On Windows, use the appropriate ROS 2 setup script instead of `source`. Set the correct serial port in `config/robot_bringup.yaml`. Keep `auto_arm: false` initially; use the bench console to arm the actuator-disabled firmware.

In another terminal, publish a modest test command:

```bash
ros2 topic pub -r 10 /cmd_vel geometry_msgs/msg/Twist '{linear: {x: 0.1}, angular: {z: 0.0}}'
```

Stop publishing and confirm that the bridge commands zero after its local stale-command threshold while continuing MCU heartbeat frames. Check `mcu/status` and `diagnostics`. Record the exact ROS 2 distribution, OS and observed results before adding ROS 2 validation to the resume.
