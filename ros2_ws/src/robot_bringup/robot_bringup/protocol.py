"""Pure protocol and kinematics helpers; no ROS dependency."""

from __future__ import annotations

import math
from typing import Any


class ProtocolError(ValueError):
    """Raised when a frame is malformed or fails its CRC check."""


def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def encode_frame(body: str) -> str:
    if not body or any(c in body for c in "\r\n*$"):
        raise ProtocolError("Body is empty or contains a reserved character")
    raw = body.encode("ascii")
    return f"${body}*{crc16_ccitt(raw):04X}\n"


def command(name: str, sequence: int, *values: int) -> str:
    if sequence < 0:
        raise ProtocolError("Sequence must be non-negative")
    fields = [name, str(sequence), *(str(int(v)) for v in values)]
    return encode_frame(",".join(fields))


def decode_frame(line: str) -> list[str]:
    line = line.strip()
    if not line.startswith("$") or line.count("*") != 1:
        raise ProtocolError("Expected exactly one $body*CRC frame")
    body, crc_text = line[1:].split("*")
    if len(crc_text) != 4 or not body:
        raise ProtocolError("Invalid body or CRC width")
    try:
        expected = int(crc_text, 16)
    except ValueError as exc:
        raise ProtocolError("CRC is not hexadecimal") from exc
    actual = crc16_ccitt(body.encode("ascii"))
    if actual != expected:
        raise ProtocolError(f"CRC mismatch: received {expected:04X}, computed {actual:04X}")
    return body.split(",")


def parse_status(fields: list[str]) -> dict[str, Any]:
    if len(fields) != 10 or fields[0] != "STATUS":
        raise ProtocolError("Expected STATUS with nine payload fields")
    if fields[2] not in {"IDLE", "RUN", "ESTOP", "FAULT"}:
        raise ProtocolError("Unknown controller state")
    return {
        "uptime_ms": int(fields[1]),
        "state": fields[2],
        "fault": fields[3],
        "left_target_mm_s": int(fields[4]),
        "right_target_mm_s": int(fields[5]),
        "left_measured_mm_s": int(fields[6]),
        "right_measured_mm_s": int(fields[7]),
        "left_duty_permille": int(fields[8]),
        "right_duty_permille": int(fields[9]),
    }


def twist_to_wheels_mm_s(
    linear_m_s: float,
    angular_rad_s: float,
    wheel_base_m: float,
    max_wheel_speed_m_s: float = 0.5,
) -> tuple[int, int]:
    values = (linear_m_s, angular_rad_s, wheel_base_m, max_wheel_speed_m_s)
    if not all(math.isfinite(v) for v in values):
        raise ValueError("Twist and geometry values must be finite")
    if wheel_base_m <= 0 or max_wheel_speed_m_s <= 0:
        raise ValueError("Wheel base and speed limit must be positive")
    left = linear_m_s - angular_rad_s * wheel_base_m / 2.0
    right = linear_m_s + angular_rad_s * wheel_base_m / 2.0
    peak = max(abs(left), abs(right))
    if peak > max_wheel_speed_m_s:
        scale = max_wheel_speed_m_s / peak
        left *= scale
        right *= scale
    return round(left * 1000.0), round(right * 1000.0)
