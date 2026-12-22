# Resume Evidence Boundary

## Supportable now

The automated work completed in this package supports wording equivalent to:

> Developing an STM32F411 and Raspberry Pi robot-controller bench prototype with fixed-rate C++ PI control, CRC-checked serial commands, differential-drive kinematics and timeout/ESTOP handling; passed 24 host tests and compiled firmware, with ROS 2 and physical-board validation pending.

The phrase **in development** must remain. The 24 tests are host tests, not hardware-in-the-loop tests.

## After successful STM32 bench tests

Only if PING, demo, ESTOP, timeout and recovery pass on the physical board, the wording may be strengthened to:

> Implemented and board-tested an STM32F411 robot-controller bench prototype with USB serial telemetry, CRC-checked commands, fixed-rate PI control and validated timeout/ESTOP recovery; retained CSV test evidence.

Do not call simulated wheel speeds motor measurements.

## After real encoder-motor tests

A later claim about closed-loop motor control requires actual encoder-equipped motors, a motor driver, logged response data and observed safe stopping. Include measured values only when they are available.

## After ROS 2 runtime tests

A ROS 2 claim requires a successful package build and observed `/cmd_vel`, MCU status and diagnostics behavior. Merely supplying an `rclpy` source package does not establish ROS 2 experience.

## Full mobile-robot claim

Reserve claims about mobile-robot odometry, obstacle avoidance or autonomous behavior for a physical robot with reproducible test routes, logged error/stopping metrics and a demonstration video.
