# Architecture and Protocol

## Safety boundary

Stage 1 is an actuator-disabled controller bench. The STM32 computes targets, simulated feedback and normalized duty values, but configures no motor-driver outputs. A successful compile or serial demo proves only the corresponding software/bench behavior.

## Controller states

```text
                 ARM                    ESTOP
  BOOT/IDLE --------------> RUN ----------------> ESTOP
     ^                     |  ^                     |
     | STOP                |  | valid VEL           | CLEAR
     |                     v  |                     v
     |               timeout >500 ms             IDLE
     |                     |
     |                     v
     |                   FAULT
     |                     |
     +-------- CLEAR <------+
```

- `ARM` is accepted only from `IDLE` with no active fault.
- `VEL` is accepted only in `RUN`; each wheel is limited to ±2000 mm/s.
- In `RUN`, valid velocity frames must arrive at least every 500 ms. A timeout enters `FAULT`, zeroes targets/duty and resets the simulated plant.
- `ESTOP` immediately zeroes motion commands and simulated feedback. `STOP` does not clear an existing ESTOP.
- `CLEAR` returns ESTOP/FAULT to IDLE. Later hardware stages must add physical interlocks before this is allowed to re-enable actuators.
- The control step is 10 ms (100 Hz). The host should send velocity commands at 20 Hz or faster.

## PI controller and simulated plant

Each wheel uses a fixed-step PI controller with output saturation, integral limiting and back-calculation anti-windup. The Stage-1 plant applies a first-order update to simulated velocity. These gains are for the simulated plant only; do not reuse them as tuned motor gains without identification and testing.

## Serial framing

Frames are ASCII lines:

```text
$BODY*CCCC\n
```

`CCCC` is uppercase hexadecimal CRC-16/CCITT-FALSE (polynomial 0x1021, initial value 0xFFFF) over `BODY`, excluding `$`, `*` and the newline.

Commands:

```text
$PING,1*CRC
$ARM,2*CRC
$VEL,3,200,200*CRC
$STOP,4*CRC
$ESTOP,5*CRC
$CLEAR,6*CRC
```

Responses include:

```text
$PONG,1*CRC
$ACK,3,VEL,OK*CRC
$ACK,3,VEL,REJECTED*CRC
$STATUS,uptime,state,fault,left_target,right_target,left_sim,right_sim,left_duty,right_duty*CRC
```

Velocity and simulated velocity fields are integer mm/s. Duty fields are signed per mille (‰ of full scale), so 1000 corresponds to +1.0 normalized output.

## ROS 2 bridge

The supplied `rclpy` package:

- Subscribes to `geometry_msgs/Twist` on `cmd_vel`.
- Converts linear/angular velocity to differential wheel commands.
- Scales both wheels proportionally when either exceeds the configured speed limit.
- Commands zero velocity if `/cmd_vel` becomes stale, while continuing serial heartbeat frames.
- Publishes decoded controller status on `mcu/status` and `diagnostic_msgs` on `diagnostics`.
- Defaults to `auto_arm: false`.

The package source has not yet been built or run in a ROS 2 environment. Its pure protocol and kinematics helpers have host tests.
