#!/usr/bin/env python3
"""Run the nine-check STM32 bench regression and save JSON/CSV evidence."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
import time
from typing import Any, Callable

from bench_console import BenchLink, save_rows

ROOT = Path(__file__).resolve().parents[1]
Status = dict[str, Any]
StatusPredicate = Callable[[Status], bool]

PLAN = [
    "B01 PING: require a CRC-valid PONG with the matching sequence.",
    "B02 Initialize: send CLEAR and observe IDLE with no active fault.",
    "B03 ARM: require ACK/OK and observe RUN.",
    "B04 Straight simulated phase: refresh VEL 200,200 at 20 Hz; observe targets and nonzero simulated feedback.",
    "B05 Differential simulated phase: refresh VEL 150,350 at 20 Hz; observe unequal simulated feedback.",
    "B06 STOP: require ACK/OK and observe IDLE with zero targets, simulated feedback and duty.",
    "B07 ESTOP: require ACK/OK and observe ESTOP with all motion fields zero.",
    "B08 Timeout setup and injection: CLEAR, ARM, send one VEL, then stop refreshing; observe FAULT/COMM_TIMEOUT with all motion fields zero.",
    "B09 Recovery: send CLEAR and observe IDLE with no active fault.",
    "Finally: fail if any received frame had a decode/CRC error; save JSON and all decoded STATUS rows as CSV.",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def zero_motion(status: Status) -> bool:
    return all(
        status[field] == 0
        for field in (
            "left_target_mm_s",
            "right_target_mm_s",
            "left_measured_mm_s",
            "right_measured_mm_s",
            "left_duty_permille",
            "right_duty_permille",
        )
    )


def wait_status(
    link: BenchLink,
    predicate: StatusPredicate,
    description: str,
    timeout: float,
    start_index: int | None = None,
) -> Status:
    """Wait for a newly observed STATUS satisfying predicate."""
    index = len(link.rows) if start_index is None else start_index
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        link.receive()
        for status in link.rows[index:]:
            if predicate(status):
                return status
        index = len(link.rows)
        time.sleep(0.01)
    recent = link.rows[-3:]
    raise TimeoutError(f"Timed out waiting for {description}; recent STATUS={recent}")


def acknowledge(link: BenchLink, name: str, *values: int) -> list[str]:
    sequence = link.send(name, None, *values)
    reply = link.wait_reply("ACK", sequence)
    if len(reply) < 4 or reply[0] != "ACK" or reply[3] != "OK":
        raise RuntimeError(f"Expected ACK/OK for {name}, received {reply}")
    return reply


def velocity_phase(
    link: BenchLink,
    left: int,
    right: int,
    duration: float,
    predicate: StatusPredicate,
    description: str,
    timeout: float,
) -> Status:
    start_index = len(link.rows)
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline:
        iteration = time.monotonic()
        acknowledge(link, "VEL", left, right)
        time.sleep(max(0.0, 0.05 - (time.monotonic() - iteration)))
    return wait_status(link, predicate, description, timeout, start_index)


class Regression:
    def __init__(self, link: BenchLink, phase_seconds: float, timeout: float):
        self.link = link
        self.phase_seconds = phase_seconds
        self.timeout = timeout
        self.checks: list[dict[str, Any]] = []

    def record(self, check_id: str, name: str, detail: str) -> None:
        entry = {
            "id": check_id,
            "name": name,
            "result": "PASS",
            "detail": detail,
            "observed_utc": utc_now(),
        }
        self.checks.append(entry)
        print(f"PASS {check_id}: {name} — {detail}")

    def run(self) -> None:
        sequence = self.link.send("PING")
        pong = self.link.wait_reply("PONG", sequence)
        if pong != ["PONG", str(sequence)]:
            raise RuntimeError(f"Unexpected PONG payload: {pong}")
        self.record("B01", "PING/PONG", f"CRC-valid reply for sequence {sequence}")

        acknowledge(self.link, "CLEAR")
        status = wait_status(
            self.link,
            lambda s: s["state"] == "IDLE" and s["fault"] == "NONE" and zero_motion(s),
            "safe IDLE initialization",
            self.timeout,
        )
        self.record("B02", "CLEAR/IDLE initialization", f"state={status['state']}, fault={status['fault']}")

        acknowledge(self.link, "ARM")
        status = wait_status(self.link, lambda s: s["state"] == "RUN", "RUN after ARM", self.timeout)
        self.record("B03", "ARM/RUN", f"state={status['state']}")

        status = velocity_phase(
            self.link,
            200,
            200,
            self.phase_seconds,
            lambda s: (
                s["state"] == "RUN"
                and s["left_target_mm_s"] == 200
                and s["right_target_mm_s"] == 200
                and s["left_measured_mm_s"] > 0
                and s["right_measured_mm_s"] > 0
            ),
            "straight command with nonzero simulated feedback",
            self.timeout,
        )
        self.record(
            "B04",
            "Refreshed straight phase",
            f"targets=200/200 mm/s, simulated={status['left_measured_mm_s']}/{status['right_measured_mm_s']} mm/s",
        )

        status = velocity_phase(
            self.link,
            150,
            350,
            self.phase_seconds,
            lambda s: (
                s["state"] == "RUN"
                and s["left_target_mm_s"] == 150
                and s["right_target_mm_s"] == 350
                and 0 < s["left_measured_mm_s"] < s["right_measured_mm_s"]
            ),
            "differential command with unequal simulated feedback",
            self.timeout,
        )
        self.record(
            "B05",
            "Refreshed differential phase",
            f"targets=150/350 mm/s, simulated={status['left_measured_mm_s']}/{status['right_measured_mm_s']} mm/s",
        )

        acknowledge(self.link, "STOP")
        status = wait_status(
            self.link,
            lambda s: s["state"] == "IDLE" and zero_motion(s),
            "IDLE and zero motion after STOP",
            self.timeout,
        )
        self.record("B06", "STOP/zero output", f"state={status['state']}; all motion fields zero")

        acknowledge(self.link, "ESTOP")
        status = wait_status(
            self.link,
            lambda s: s["state"] == "ESTOP" and zero_motion(s),
            "ESTOP and zero motion",
            self.timeout,
        )
        self.record("B07", "ESTOP/zero output", f"state={status['state']}; all motion fields zero")

        # A timeout is detected only in RUN, so explicitly recover and re-arm first.
        acknowledge(self.link, "CLEAR")
        wait_status(self.link, lambda s: s["state"] == "IDLE", "IDLE before timeout setup", self.timeout)
        acknowledge(self.link, "ARM")
        wait_status(self.link, lambda s: s["state"] == "RUN", "RUN before timeout setup", self.timeout)
        acknowledge(self.link, "VEL", 100, 100)
        wait_status(
            self.link,
            lambda s: s["state"] == "RUN" and s["left_target_mm_s"] == 100 and s["right_target_mm_s"] == 100,
            "active velocity command before timeout injection",
            self.timeout,
        )
        status = wait_status(
            self.link,
            lambda s: s["state"] == "FAULT" and s["fault"] == "COMM_TIMEOUT" and zero_motion(s),
            "FAULT/COMM_TIMEOUT with zero motion after commands stop",
            max(2.0, self.timeout),
        )
        self.record("B08", "Communication timeout", f"state={status['state']}, fault={status['fault']}; all motion fields zero")

        acknowledge(self.link, "CLEAR")
        status = wait_status(
            self.link,
            lambda s: s["state"] == "IDLE" and s["fault"] == "NONE" and zero_motion(s),
            "IDLE recovery after timeout",
            self.timeout,
        )
        self.record("B09", "CLEAR recovery", f"state={status['state']}, fault={status['fault']}")

        if self.link.errors:
            raise RuntimeError(f"Received {len(self.link.errors)} malformed/CRC-invalid frame(s)")


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def live(args: argparse.Namespace) -> int:
    started = time.monotonic()
    report: dict[str, Any] = {
        "schema_version": 1,
        "started_utc": utc_now(),
        "completed_utc": None,
        "host": {"system": platform.system(), "machine": platform.machine(), "python": platform.python_version()},
        "port": args.port,
        "baud": args.baud,
        "firmware_expected": "Stage-1 STM32F411 bench simulation, actuators disabled",
        "result": "FAIL",
        "checks": [],
        "protocol_errors": [],
        "error": None,
        "safety_action": None,
        "evidence_boundary": "Simulated wheel feedback is not measured motor speed; this test does not validate motors, encoders or a mobile robot.",
    }
    link: BenchLink | None = None
    regression: Regression | None = None
    exit_code = 1
    try:
        link = BenchLink(args.port, args.baud)
        regression = Regression(link, args.phase_seconds, args.timeout)
        regression.run()
        if len(regression.checks) != 9:
            raise RuntimeError(f"Internal error: expected nine checks, recorded {len(regression.checks)}")
        report["result"] = "PASS"
        exit_code = 0
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        print(f"FAIL: {report['error']}", file=sys.stderr)
        if link is not None:
            try:
                sequence = link.send("ESTOP")
                link.wait_reply("ACK", sequence, timeout=0.75)
                report["safety_action"] = "ESTOP sent and acknowledged after failure"
                print("Failure safety action: ESTOP acknowledged")
            except Exception as safety_exc:
                report["safety_action"] = f"ESTOP attempted but not confirmed: {type(safety_exc).__name__}: {safety_exc}"
                print(f"WARNING: {report['safety_action']}", file=sys.stderr)
    finally:
        if regression is not None:
            report["checks"] = regression.checks
        if link is not None:
            report["protocol_errors"] = list(link.errors)
            try:
                save_rows(link.rows, args.csv)
            finally:
                link.close()
        else:
            save_rows([], args.csv)
        report["completed_utc"] = utc_now()
        report["duration_seconds"] = round(time.monotonic() - started, 3)
        write_report(args.json, report)

    print(f"Regression result: {report['result']}")
    print(f"JSON evidence: {args.json}")
    print(f"CSV evidence: {args.csv}")
    print("Scope: actuator-disabled firmware and simulated feedback only; no motor or encoder validation.")
    return exit_code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="STM32 USB CDC port, for example COM5 or /dev/ttyACM0")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--phase-seconds", type=float, default=1.0, help="Duration of each refreshed motion phase")
    parser.add_argument("--timeout", type=float, default=2.0, help="Reply/status timeout in seconds")
    parser.add_argument("--plan", action="store_true", help="Print the sequence without opening hardware")
    parser.add_argument("--json", type=Path, default=ROOT / "artifacts/board_regression.json")
    parser.add_argument("--csv", type=Path, default=ROOT / "artifacts/board_regression.csv")
    args = parser.parse_args()
    if args.phase_seconds < 0.2 or args.phase_seconds > 10.0:
        parser.error("--phase-seconds must be between 0.2 and 10.0")
    if args.timeout < 0.5 or args.timeout > 30.0:
        parser.error("--timeout must be between 0.5 and 30.0")
    if args.plan:
        print("Plan only; no serial device was opened and no evidence files were written.")
        for index, step in enumerate(PLAN, 1):
            print(f"{index}. {step}")
        return 0
    if not args.port:
        parser.error("--port is required unless --plan is used")
    return live(args)


if __name__ == "__main__":
    raise SystemExit(main())
