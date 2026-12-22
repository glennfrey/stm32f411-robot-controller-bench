# Validation Record

Date of automated checks: 2026-12-22.

## Completed here

### Portable C++ tests

PlatformIO native test suite: **14/14 passed**.

Coverage includes:

- CRC standard vector and corruption detection.
- Safe initial state and command gating.
- Forward, reverse and differential simulated tracking.
- Command range enforcement and zero deceleration.
- Communication timeout and fault output suppression.
- Immediate ESTOP and explicit recovery.
- Control-period enforcement and normalized output bounds.

### Python tests

Standard-library unittest suite: **10/10 passed**.

Coverage includes frame round trips, malformed frames, CRC errors, status decoding, straight/spin/differential kinematics, proportional saturation and non-finite input rejection.

The console dry run printed valid example frames without opening a serial device. Python source files passed syntax compilation.

### Bring-up automation checks

- `tools/board_regression.py --plan` printed all nine physical checks and explicitly opened no serial device or evidence files.
- `tools/check_environment.py` produced a valid JSON inventory on the build host. It found no STM32 USB CDC candidate and reported DFU detection skipped because `dfu-util` was not installed. This is not a negative result for the user's physical board.
- The board runner's unavailable-device path returned nonzero and wrote a FAIL JSON report plus an empty, headed CSV. No hardware result was inferred.
- A host-side fake-link exercise drove the runner through B01–B09 in order, including ESTOP, re-arm, timeout and final recovery. This checked runner control flow only; it was not a physical-board test and is not included in the 24-test count.
- `scripts/pi_bootstrap.sh` passed Bash syntax/help checks and completed its `--skip-install` host path in an isolated Linux copy: environment creation, ten Python tests, dry runs, plan and JSON/log generation. It has not been executed on a Raspberry Pi or with package installation here.
- The C++ 14-test and Python 10-test suites were rerun after the automation edits. The total remains **24 host tests**; the new scripts were not counted as additional unit tests.

### Firmware cross-compilation

Target: PlatformIO `blackpill_f411ce`, STM32F411CEU6.

Result: **SUCCESS**.

Reported image usage:

- Flash: 27,056 bytes of 524,288 bytes (5.2%).
- RAM: 4,844 bytes of 131,072 bytes (3.7%).

This is a compile result, not proof that a particular physical board works.

## Not validated here

- ST-Link clone detection, SWD upload or physical flashing.
- STM32 clock configuration, USB CDC enumeration or PC13 LED on the user's board.
- Real serial ACK/STATUS behavior or CSV capture from hardware.
- A live B01–B09 automated board-regression run.
- Raspberry Pi OS setup, project bootstrap execution, USB enumeration or DFU/ST-Link detection on the user's hardware.
- ROS 2 package build, launch, `/cmd_vel`, topics or diagnostics.
- MPU6050, rotary encoders, motors, motor driver, sensors or Raspberry Pi.
- Real-time jitter, electrical integrity, motor control, odometry or obstacle stopping.

## Physical-board test record

Complete only from observed results:

| Check | Result | Evidence filename/notes |
|---|---|---|
| Board chip marking confirmed | Pending | |
| SWD upload succeeds | Pending | |
| PC13 heartbeat visible | Pending | |
| USB CDC serial port enumerates | Pending | |
| PING returns valid PONG (B01) | Pending | |
| CLEAR initializes IDLE/NONE (B02) | Pending | |
| ARM reaches RUN (B03) | Pending | |
| Straight refreshed phase observed (B04) | Pending | Simulated feedback only |
| Differential refreshed phase observed (B05) | Pending | Simulated feedback only |
| STOP reaches IDLE and zeroes outputs (B06) | Pending | |
| ESTOP acknowledged and state observed (B07) | Pending | |
| Timeout enters FAULT/COMM_TIMEOUT (B08) | Pending | |
| CLEAR returns controller to IDLE (B09) | Pending | |
| No malformed/CRC-invalid received frames | Pending | Recorded in runner JSON |
| Automated JSON/CSV logs saved and reviewed | Pending | `artifacts/board_regression.json` and `.csv` |

## Suggested evidence to retain

- Tool versions and full command output.
- `artifacts/environment.json` and `artifacts/pi_bootstrap.log` from the actual Raspberry Pi.
- Clear board/wiring photographs.
- `artifacts/board_regression.json` and `artifacts/board_regression.csv` from a live B01–B09 run.
- `artifacts/bench_log.csv` from any manual live demo used for diagnosis.
- A short screen recording of ping, demo, ESTOP, timeout and recovery.
- Issues found, fixes made and rerun results.

Update this file and the resume only after the corresponding evidence exists.
