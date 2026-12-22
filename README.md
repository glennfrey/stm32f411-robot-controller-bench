# STM32F411 Robot Motion Controller — Bench Prototype

Stage 1 of a differential-drive robot controller for Glenn Frey Olamit's robotics software/firmware portfolio.

This repository contains real, reproducible bench-bring-up code. It does **not** claim that a mobile robot, motor driver, wheel encoders, ROS 2 runtime, or physical STM32 board has already been tested.

## Validation status

| Item | Current status |
|---|---|
| Portable C++ controller and CRC logic | **14/14 host tests passed** on 2026-12-22 |
| Python protocol and differential-drive kinematics | **10/10 host tests passed** on 2026-12-22 |
| Bring-up automation | Syntax, dry-run/plan, environment-report and failure-path checks passed; **live board run pending** |
| STM32F411CEU6 firmware | **Cross-compiled successfully**; 27,056 bytes flash and 4,844 bytes RAM reported |
| STM32 USB CDC, onboard LED and serial commands | **Physical-board validation pending** |
| ROS 2 `rclpy` bridge | Source supplied; **ROS 2 build/runtime validation pending** |
| Real motors, encoders, odometry and obstacle stopping | **Not implemented or validated in Stage 1** |

The firmware intentionally drives **no motor pins**. Its measured wheel speeds come from a simulated first-order motor plant. Do not describe the simulated speeds as measured motor speeds.

## Stage-1 architecture

```text
Windows PC or Raspberry Pi
  bench_console.py or ROS 2 robot_bridge
                 |
          CRC-16 ASCII frames
                 |
              USB CDC
                 |
       STM32F411CEU6 Black Pill
  IDLE / RUN / ESTOP / FAULT state handling
  100 Hz PI controller + simulated motor plant
  PC13 heartbeat + 10 Hz status telemetry
```

The current firmware uses the STM32 Arduino core to make initial USB/ST-Link bring-up straightforward. The portable C++ core can be reused in a later Zephyr or STM32Cube HAL stage, but **Stage 1 is not a Zephyr implementation**.

## What is included

- `src/` and `include/`: firmware, fixed-rate controller, simulated plant, state/fault handling and CRC.
- `test/`: host-side C++ tests.
- `tools/bench_console.py`: ping, arm, stop, ESTOP, clear, monitor and scripted demo commands; live runs can save CSV telemetry.
- `tools/check_environment.py`: non-destructive host, serial-port and optional `dfu-util -l` inventory saved as JSON.
- `tools/board_regression.py`: one-command, nine-check physical-board regression with JSON/CSV evidence, failure ESTOP attempt and nonzero failure exit status.
- `scripts/pi_bootstrap.sh`: project-local Raspberry Pi Python setup, host tests and safe dry runs; optional PlatformIO checks compile but never upload.
- `ros2_ws/src/robot_bringup/`: `rclpy` serial bridge, `/cmd_vel` conversion, status/diagnostic publishers, launch and parameter files.
- `firmware/`: prebuilt Stage-1 STM32 image for convenience; rebuilding from source is preferred.
- `docs/BENCH_GUIDE.md`: first physical test procedure.
- `docs/ARCHITECTURE.md`: protocol and state-machine details.
- `docs/HARDWARE_ROADMAP.md`: required components and later milestones.
- `docs/VALIDATION.md`: evidence boundary and physical test record.
- `docs/RESUME_EVIDENCE.md`: claims that are supportable now and after later tests.

## Quick host checks

From this directory, with Python and PlatformIO installed:

```bash
python -m platformio test -e native
cd ros2_ws/src/robot_bringup
python -m unittest discover -s test -v
cd ../../..
python tools/bench_console.py demo --dry-run
python tools/board_regression.py --plan
python tools/check_environment.py
```

The environment command writes `artifacts/environment.json`. It enumerates serial ports when pyserial is installed and runs `dfu-util -l` only when that tool is already installed. Detection is inventory evidence, not proof of a successful flash or board regression.

Build the firmware without uploading:

```bash
python -m platformio run -e blackpill_f411ce
```

On Raspberry Pi/Linux, verify the supplied prebuilt artifacts with `sha256sum -c firmware/SHA256SUMS.txt`.

## Raspberry Pi host preparation

After you have installed/booted Raspberry Pi OS and extracted this project, run:

```bash
bash scripts/pi_bootstrap.sh
```

This creates `.venv`, installs pyserial, runs the ten Python tests and safe dry-run/plan checks, and writes `artifacts/environment.json` plus `artifacts/pi_bootstrap.log`. It does not install an OS, erase media, use sudo, open a serial device or upload firmware. To also install PlatformIO, rerun the 14 C++ tests and compile the STM32 image without uploading:

```bash
bash scripts/pi_bootstrap.sh --with-platformio
```

An existing environment can be used without package installation via `--skip-install`. Internet access is needed for initial package installation unless the packages are already cached.

## First physical test

Read `docs/BENCH_GUIDE.md` fully. In brief:

1. Solder and inspect the STM32 headers. Keep all motors and external modules disconnected.
2. Connect the ST-Link's GND, SWCLK and SWDIO to the board's GND, SCK and DIO. Handle 3.3 V power according to the exact ST-Link clone's documentation and avoid dual power sources.
3. Upload with `python -m platformio run -e blackpill_f411ce -t upload`.
4. Connect the STM32 USB port to the computer and identify its serial port. Use `python tools/check_environment.py` to retain an inventory report.
5. Preview the automated sequence with `python tools/board_regression.py --plan`.
6. Run `python tools/board_regression.py --port COM5` on Windows, replacing COM5 with the actual port. On Raspberry Pi, use the `.venv/bin/python` interpreter and a port such as `/dev/ttyACM0`.
7. Require all nine checks to pass and review `artifacts/board_regression.json` and `.csv`. A failed check returns a nonzero status; the runner attempts ESTOP but warns if ESTOP is not acknowledged.
8. Use the manual console procedures in `docs/BENCH_GUIDE.md` for diagnosis if the automated runner fails.

## Hardware still required for the complete robot

- Two geared DC motors with built-in quadrature encoders.
- A suitably rated dual DC motor driver.
- Wheels, chassis, caster, mounts and mechanical hardware.
- Safe battery/logic power distribution, regulator, switch, fuse and suitable wiring.
- Distance sensing with correct voltage interfacing.
- Multimeter and reliable soldered power connections.

The two rotary-encoder modules already purchased are useful manual-control knobs, not wheel encoders. See `docs/HARDWARE_ROADMAP.md` before buying the drivetrain parts.
