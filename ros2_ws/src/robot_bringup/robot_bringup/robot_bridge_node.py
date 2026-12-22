from __future__ import annotations

import itertools
import time

import rclpy
from rclpy.node import Node
import serial
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from geometry_msgs.msg import Twist
from std_msgs.msg import String

from robot_bringup.protocol import (
    ProtocolError,
    command,
    decode_frame,
    parse_status,
    twist_to_wheels_mm_s,
)


class RobotBridge(Node):
    def __init__(self) -> None:
        super().__init__("robot_bridge")
        self.declare_parameter("serial_port", "/dev/ttyACM0")
        self.declare_parameter("baud", 115200)
        self.declare_parameter("wheel_base_m", 0.22)
        self.declare_parameter("max_wheel_speed_m_s", 0.5)
        self.declare_parameter("command_period_s", 0.05)
        self.declare_parameter("auto_arm", False)

        port = self.get_parameter("serial_port").value
        baud = self.get_parameter("baud").value
        self.wheel_base = float(self.get_parameter("wheel_base_m").value)
        self.max_speed = float(self.get_parameter("max_wheel_speed_m_s").value)
        self.auto_arm = bool(self.get_parameter("auto_arm").value)
        self.serial = serial.Serial(port, baudrate=baud, timeout=0, write_timeout=0.2)
        self.sequence = itertools.count(1)
        self.linear = 0.0
        self.angular = 0.0
        self.last_twist = 0.0
        self.last_status = time.monotonic()
        self.arm_deadline = time.monotonic() + 1.0
        self.rx_buffer = bytearray()
        self.last_serial_error = ""

        self.create_subscription(Twist, "cmd_vel", self.on_twist, 10)
        self.status_pub = self.create_publisher(String, "mcu/status", 10)
        self.diag_pub = self.create_publisher(DiagnosticArray, "diagnostics", 10)
        period = float(self.get_parameter("command_period_s").value)
        if period < 0.02 or period > 0.25:
            raise ValueError("command_period_s must be between 0.02 and 0.25")
        self.create_timer(period, self.on_timer)
        self.get_logger().info(f"Connected to {port}; actuators depend on MCU build mode")

    def on_twist(self, message: Twist) -> None:
        self.linear = float(message.linear.x)
        self.angular = float(message.angular.z)
        self.last_twist = time.monotonic()

    def transmit(self, name: str, *values: int) -> None:
        frame = command(name, next(self.sequence), *values)
        self.serial.write(frame.encode("ascii"))

    def receive_frames(self) -> None:
        data = self.serial.read(self.serial.in_waiting or 1)
        if not data:
            return
        self.rx_buffer.extend(data)
        while b"\n" in self.rx_buffer:
            raw, _, remainder = self.rx_buffer.partition(b"\n")
            self.rx_buffer = bytearray(remainder)
            line = raw.decode("ascii", errors="replace").strip()
            try:
                fields = decode_frame(line)
                if fields[0] == "STATUS":
                    status = parse_status(fields)
                    self.last_status = time.monotonic()
                    message = String()
                    message.data = str(status)
                    self.status_pub.publish(message)
            except (ProtocolError, ValueError) as exc:
                self.get_logger().warning(f"Discarded MCU frame: {exc}")

    def publish_diagnostics(self) -> None:
        now = time.monotonic()
        item = DiagnosticStatus()
        item.name = "stm32_robot_controller"
        item.hardware_id = "STM32F411CEU6"
        if self.last_serial_error:
            item.level = DiagnosticStatus.ERROR
            item.message = self.last_serial_error
        elif now - self.last_status > 1.0:
            item.level = DiagnosticStatus.WARN
            item.message = "MCU status is stale"
        else:
            item.level = DiagnosticStatus.OK
            item.message = "MCU status is current"
        item.values = [KeyValue(key="status_age_s", value=f"{now - self.last_status:.3f}")]
        message = DiagnosticArray()
        message.header.stamp = self.get_clock().now().to_msg()
        message.status = [item]
        self.diag_pub.publish(message)

    def on_timer(self) -> None:
        try:
            if self.auto_arm and self.arm_deadline and time.monotonic() >= self.arm_deadline:
                self.transmit("ARM")
                self.arm_deadline = 0.0
            if time.monotonic() - self.last_twist > 0.30:
                self.linear = 0.0
                self.angular = 0.0
            left, right = twist_to_wheels_mm_s(
                self.linear, self.angular, self.wheel_base, self.max_speed
            )
            self.transmit("VEL", left, right)
            self.receive_frames()
            self.last_serial_error = ""
        except (serial.SerialException, OSError, ValueError) as exc:
            self.last_serial_error = str(exc)
            self.get_logger().error(f"MCU communication error: {exc}")
        self.publish_diagnostics()

    def destroy_node(self) -> None:
        try:
            self.transmit("STOP")
        except (serial.SerialException, OSError):
            pass
        self.serial.close()
        return super().destroy_node()


def main(args=None) -> None:
    rclpy.init(args=args)
    node = RobotBridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
