#!/usr/bin/env python3
"""Run reproducible bench checks against the STM32 over USB CDC."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import itertools
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ros2_ws/src/robot_bringup"))

from robot_bringup.protocol import (  # noqa: E402
    ProtocolError,
    command,
    decode_frame,
    encode_frame,
    parse_status,
)


class BenchLink:
    def __init__(self, port: str, baud: int):
        try:
            import serial
        except ImportError as exc:
            raise RuntimeError("Install pyserial: python -m pip install pyserial") from exc
        self.serial = serial.Serial(port, baudrate=baud, timeout=0.02, write_timeout=1.0)
        self.sequence = itertools.count(1)
        self.rx_buffer = bytearray()
        self.rows: list[dict[str, object]] = []
        self.replies: list[list[str]] = []
        self.errors: list[str] = []
        time.sleep(1.0)  # Allow a board reset triggered by opening the port.

    def close(self) -> None:
        self.serial.close()

    def next_sequence(self) -> int:
        return next(self.sequence)

    def send(self, name: str, sequence: int | None = None, *values: int) -> int:
        seq = self.next_sequence() if sequence is None else sequence
        self.serial.write(command(name, seq, *values).encode("ascii"))
        self.serial.flush()
        return seq

    def receive(self) -> None:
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
                    status["received_utc"] = datetime.now(timezone.utc).isoformat()
                    self.rows.append(status)
                    print(status)
                else:
                    self.replies.append(fields)
                    print(fields)
            except (ProtocolError, ValueError) as exc:
                message = f"{exc}; raw={line!r}"
                self.errors.append(message)
                print(f"RX ERROR: {message}", file=sys.stderr)

    def wait_reply(self, prefix: str, sequence: int, timeout: float = 2.0) -> list[str]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.receive()
            for fields in self.replies:
                if len(fields) < 2 or fields[1] != str(sequence):
                    continue
                if fields[0] == "ACK" and fields[-1] != "OK":
                    raise RuntimeError(f"Controller rejected command: {fields}")
                if fields[0] == prefix or fields[0] == "ACK":
                    return fields
            time.sleep(0.01)
        raise TimeoutError(f"No valid {prefix}/ACK reply for sequence {sequence}")


def dry_run_demo() -> None:
    sequence = itertools.count(1)
    frames = [command("PING", next(sequence)), command("ARM", next(sequence))]
    frames += [command("VEL", next(sequence), 200, 200)]
    frames += [command("VEL", next(sequence), 150, 350)]
    frames += [command("VEL", next(sequence), 0, 0)]
    frames += [command("STOP", next(sequence)), command("ESTOP", next(sequence))]
    print("Dry run only; no serial device was opened.")
    print("A live demo repeats each velocity command at 20 Hz.")
    for frame in frames:
        print(frame, end="")


def save_rows(rows: list[dict[str, object]], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "received_utc", "uptime_ms", "state", "fault",
        "left_target_mm_s", "right_target_mm_s",
        "left_measured_mm_s", "right_measured_mm_s",
        "left_duty_permille", "right_duty_permille",
    ]
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {len(rows)} status samples to {output}")


def live(args: argparse.Namespace) -> int:
    link = BenchLink(args.port, args.baud)
    try:
        if args.action == "monitor":
            print("Monitoring; Ctrl+C to exit. No commands are sent.")
            while True:
                link.receive()
                time.sleep(0.02)
            return 0

        if args.action == "ping":
            seq = link.send("PING")
            link.wait_reply("PONG", seq)
            print("PASS: valid PONG and CRC received")
        elif args.action in {"estop", "arm", "stop", "clear"}:
            action = args.action.upper()
            seq = link.send(action)
            link.wait_reply("ACK", seq)
            print(f"PASS: controller acknowledged {action}")
        elif args.action == "demo":
            seq = link.send("PING")
            link.wait_reply("PONG", seq)
            seq = link.send("ARM")
            link.wait_reply("ACK", seq)
            phases = [(2.0, 200, 200), (2.0, 150, 350), (1.0, 0, 0)]
            try:
                for duration, left, right in phases:
                    deadline = time.monotonic() + duration
                    while time.monotonic() < deadline:
                        seq = link.send("VEL", None, left, right)
                        link.receive()
                        time.sleep(0.05)
                seq = link.send("STOP")
                link.wait_reply("ACK", seq)
            except Exception:
                link.send("ESTOP")
                raise
        else:
            raise ValueError(args.action)

        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            link.receive()
            time.sleep(0.01)
        if args.output and link.rows:
            save_rows(link.rows, args.output)
        print(f"Last transmitted sequence: {seq}")
        print("Review the decoded replies and state transitions above; do not infer a pass from transmission alone.")
        return 0
    finally:
        link.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["ping", "demo", "estop", "arm", "stop", "clear", "monitor"])
    parser.add_argument("--port", help="Serial port, for example COM5 or /dev/ttyACM0")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--dry-run", action="store_true", help="Print frames without hardware")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/bench_log.csv")
    args = parser.parse_args()
    if args.dry_run:
        dry_run_demo()
        return 0
    if not args.port:
        parser.error("--port is required unless --dry-run is used")
    return live(args)


if __name__ == "__main__":
    raise SystemExit(main())
