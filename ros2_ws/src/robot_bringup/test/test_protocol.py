import time
import unittest

from robot_bringup.protocol import (
    ProtocolError,
    command,
    crc16_ccitt,
    decode_frame,
    encode_frame,
    parse_status,
    twist_to_wheels_mm_s,
)


class ProtocolTests(unittest.TestCase):
    def test_crc_standard_vector(self):
        self.assertEqual(crc16_ccitt(b"123456789"), 0x29B1)

    def test_command_round_trip(self):
        frame = command("VEL", 7, 250, -250)
        self.assertEqual(decode_frame(frame), ["VEL", "7", "250", "-250"])

    def test_crc_error_is_rejected(self):
        frame = encode_frame("PING,1")
        corrupted = frame.replace("PING", "PONG")
        with self.assertRaises(ProtocolError):
            decode_frame(corrupted)

    def test_malformed_frame_is_rejected(self):
        with self.assertRaises(ProtocolError):
            decode_frame("PING,1")

    def test_status_decode(self):
        fields = decode_frame(encode_frame("STATUS,10,RUN,NONE,100,200,90,190,100,200"))
        status = parse_status(fields)
        self.assertEqual(status["state"], "RUN")
        self.assertEqual(status["right_measured_mm_s"], 190)


class KinematicsTests(unittest.TestCase):
    def test_straight(self):
        self.assertEqual(twist_to_wheels_mm_s(0.2, 0.0, 0.22), (200, 200))

    def test_spin(self):
        self.assertEqual(twist_to_wheels_mm_s(0.0, 1.0, 0.22), (-110, 110))

    def test_differential_turn(self):
        self.assertEqual(twist_to_wheels_mm_s(0.2, 0.5, 0.22), (145, 255))

    def test_saturation_preserves_ratio(self):
        left, right = twist_to_wheels_mm_s(2.0, 0.0, 0.22, max_wheel_speed_m_s=0.5)
        self.assertEqual((left, right), (500, 500))

    def test_non_finite_input_is_rejected(self):
        with self.assertRaises(ValueError):
            twist_to_wheels_mm_s(float("nan"), 0.0, 0.22)


if __name__ == "__main__":
    unittest.main()
