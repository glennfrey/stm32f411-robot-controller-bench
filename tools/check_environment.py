#!/usr/bin/env python3
"""Report local host, serial and DFU evidence without changing the system."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TOOL_NAMES = ("dfu-util", "platformio", "pio", "st-info", "st-flash", "ros2")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def serial_report() -> dict[str, Any]:
    report: dict[str, Any] = {
        "pyserial_available": False,
        "pyserial_version": None,
        "ports": [],
        "possible_stm32_cdc_ports": [],
        "error": None,
    }
    try:
        import serial
        from serial.tools import list_ports
    except ImportError:
        report["error"] = "pyserial is not installed; serial-port enumeration was skipped"
        return report

    report["pyserial_available"] = True
    report["pyserial_version"] = getattr(serial, "VERSION", getattr(serial, "__version__", "unknown"))
    try:
        for item in sorted(list_ports.comports(), key=lambda port: port.device):
            entry = {
                "device": item.device,
                "description": item.description,
                "hwid": item.hwid,
                "vid": item.vid,
                "pid": item.pid,
                "manufacturer": item.manufacturer,
                "product": item.product,
            }
            report["ports"].append(entry)
            searchable = " ".join(
                str(entry[key] or "") for key in ("description", "hwid", "manufacturer", "product")
            ).lower()
            if any(token in searchable for token in ("stm32", "0483:df11", "usb serial", "usb cdc")):
                report["possible_stm32_cdc_ports"].append(item.device)
    except Exception as exc:  # Port enumeration can fail because of host permissions.
        report["error"] = f"{type(exc).__name__}: {exc}"
    return report


def dfu_report() -> dict[str, Any]:
    executable = shutil.which("dfu-util")
    report: dict[str, Any] = {
        "installed": executable is not None,
        "executable": executable,
        "command": "dfu-util -l" if executable else None,
        "returncode": None,
        "stdout": "",
        "stderr": "",
        "candidate_lines": [],
        "possible_stm32_dfu": False,
        "error": None,
    }
    if not executable:
        report["error"] = "dfu-util is not installed; DFU enumeration was skipped"
        return report
    try:
        result = subprocess.run(
            [executable, "-l"], capture_output=True, text=True, timeout=15, check=False
        )
        report["returncode"] = result.returncode
        report["stdout"] = result.stdout
        report["stderr"] = result.stderr
        lines = (result.stdout + "\n" + result.stderr).splitlines()
        candidates = [
            line.strip()
            for line in lines
            if "0483:df11" in line.lower()
            or ("stm32" in line.lower() and "dfu" in line.lower())
        ]
        report["candidate_lines"] = candidates
        report["possible_stm32_dfu"] = bool(candidates)
    except (OSError, subprocess.SubprocessError) as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
    return report


def build_report() -> dict[str, Any]:
    serial = serial_report()
    dfu = dfu_report()
    return {
        "schema_version": 1,
        "generated_utc": utc_now(),
        "scope": "Host inventory only; no upload, flashing, reset or physical-board test was performed.",
        "host": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "architecture": platform.architecture()[0],
            "processor": platform.processor(),
            "hostname": platform.node(),
            "os_name": os.name,
        },
        "python": {
            "version": platform.python_version(),
            "implementation": platform.python_implementation(),
            "executable": sys.executable,
        },
        "tools": {name: shutil.which(name) for name in TOOL_NAMES},
        "serial": serial,
        "dfu": dfu,
        "interpretation": {
            "serial_candidate_is_not_board_validation": True,
            "dfu_candidate_is_not_flash_validation": True,
            "physical_actions_still_required": [
                "Confirm the STM32F411CEU6 chip marking and exact board pinout.",
                "Select and verify a safe ST-Link or USB DFU connection.",
                "Flash the firmware and observe USB CDC enumeration.",
                "Run tools/board_regression.py against the actual serial port.",
            ],
        },
    }


def print_summary(report: dict[str, Any]) -> None:
    host = report["host"]
    serial = report["serial"]
    dfu = report["dfu"]
    print(f"Host: {host['system']} {host['release']} ({host['machine']})")
    print(f"Python: {report['python']['version']} at {report['python']['executable']}")
    print(f"pyserial: {serial['pyserial_version'] or 'not installed'}")
    print(f"Serial ports found: {len(serial['ports'])}")
    for port in serial["ports"]:
        print(f"  {port['device']}: {port['description']} [{port['hwid']}]")
    print(f"Possible STM32 USB CDC candidates: {serial['possible_stm32_cdc_ports'] or 'none detected'}")
    if not dfu["installed"]:
        print("DFU: dfu-util not installed; detection skipped")
    else:
        print(f"DFU: command returned {dfu['returncode']}; possible STM32 DFU={dfu['possible_stm32_dfu']}")
        for line in dfu["candidate_lines"]:
            print(f"  {line}")
    print("Inventory only: no firmware was uploaded and no physical-board check was performed.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "artifacts/environment.json", help="JSON report path"
    )
    parser.add_argument("--quiet", action="store_true", help="Write JSON without the terminal summary")
    args = parser.parse_args()

    report = build_report()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if not args.quiet:
        print_summary(report)
    print(f"Saved environment report to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
