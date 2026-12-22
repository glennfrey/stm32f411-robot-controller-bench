# Hardware Roadmap and Missing Components

## Parts already identified from the supplied records

- STM32F411CEU6 Black Pill–style development board.
- Raspberry Pi 3 Model B+ starter kit.
- Arduino Mega 2560 and Arduino Uno R3.
- ESP8266 ESP-01S, not ESP32.
- MPU6050 accelerometer/gyroscope.
- Two manual rotary-encoder modules.
- SG90/SG92R servo and 28BYJ-48 stepper with ULN2003 driver.
- Plain 130 DC motor, magnetic switch, RFID-RC522, OLED, joystick, buttons, LEDs and buzzer.

Physical condition and pin compatibility have not been verified.

## Essential purchases for a solid mobile-robot project

### 1. Encoder-equipped drivetrain

Buy **two geared DC motors with built-in quadrature Hall or magnetic encoders**, matching wheels and mounting brackets. Choose motor voltage, RPM, torque and encoder voltage together. The manual rotary-encoder modules and plain 130 motor cannot provide wheel odometry.

### 2. Dual motor driver

Use a dual H-bridge appropriate for the selected motors. A TB6612FNG or DRV8833 class board may suit small motors only when its continuous and peak ratings cover the measured stall-current requirements with margin. The ULN2003 stepper board is not a dual DC-motor driver.

### 3. Mechanics

A differential-drive chassis, caster wheel, standoffs, brackets, screws and a stable sensor mast are required. Keep the center of gravity low and route power wires away from encoder signals.

### 4. Power system

Select a battery/protected pack and its correct charger, main switch, fuse, power connectors and regulators. The Raspberry Pi needs a suitable regulated 5 V supply. The motor supply and logic supply require a deliberate common-ground and grounding/layout plan. Do not power motors or a servo from STM32 GPIO or rely on a breadboard for motor current.

### 5. Distance sensing

An HC-SR04 can be used with proper Echo level shifting for the STM32, potentially mounted on the existing SG90 servo for scanning. A compatible time-of-flight sensor is an alternative. Confirm the exact sensor and supply voltage before assigning pins.

### 6. Test equipment and interconnections

The selected ST-Link V2-compatible dongle, a multimeter, Dupont signal wires and soldered power connections are the minimum. A small USB logic analyzer is strongly recommended for encoder/PWM/UART timing evidence.

## Strong diagnostic additions

- Bump/limit switches for collision and fault-injection tests.
- INA219/INA226 current sensing and battery-voltage monitoring.
- Independent motor-power kill switch for bench testing.
- Additional distance sensors for left/right coverage.

These improve diagnosability but are not substitutes for correct driver selection, power design or mechanical stability.

## Later milestones

### Stage 2 — one motor on the bench

- Identify motor current and encoder electrical requirements.
- Connect one driver channel and one encoder-equipped motor with wheels off the ground.
- Implement timer-based encoder capture and hardware PWM/direction outputs.
- Verify polarity, encoder direction, open-loop limits and emergency stop.
- Identify the plant and tune one velocity loop with logged step responses.

### Stage 3 — dual-motor mobile base

- Add the second motor, closed-loop control and wheel odometry.
- Validate straight-line tracking, differential turns, saturation and recovery.
- Add distance sensing, IMU and fault injection.
- Measure stopping response, odometry error and control-loop timing.

### Stage 4 — ROS 2 integration

- Build/run the supplied bridge in a supported ROS 2 environment.
- Validate `/cmd_vel`, stale-command handling, status and diagnostics.
- Add launch tests, bag/log capture and reproducible setup instructions.
- Only then consider mapping, localization or autonomous navigation.

A separate wiring table must be produced after the exact motor, driver, encoder and sensor part numbers are known. Guessing those connections now would be unsafe and technically weak.
