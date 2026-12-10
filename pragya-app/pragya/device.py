"""This laptop's hardware identity: serial number, network (MAC) address, maker and model.

Sama's device records (RMS) know a laptop by its BIOS serial number and MAC address, so we
send the same two values. They identify the laptop, never a child. Nothing here needs admin.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import uuid

_BAD_SERIALS = {"", "0", "none", "default string", "to be filled by o.e.m.", "system serial number",
                "not applicable", "n/a", "invalid", "chassis serial number", "123456789"}

_PS = r"""
$b = Get-CimInstance Win32_BIOS -ErrorAction SilentlyContinue
$c = Get-CimInstance Win32_ComputerSystem -ErrorAction SilentlyContinue
$e = Get-CimInstance Win32_SystemEnclosure -ErrorAction SilentlyContinue
$p = Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Where-Object { $_.PermanentAddress } |
     Sort-Object @{e={ if ($_.Name -match 'Wi-?Fi|Wireless|WLAN') {0} elseif ($_.Name -match 'Ethernet') {1} else {2} }}, ifIndex |
     Select-Object -First 1
$n = Get-CimInstance Win32_NetworkAdapter -Filter "PhysicalAdapter=True" -ErrorAction SilentlyContinue |
     Where-Object { $_.MACAddress -and $_.PNPDeviceID -notmatch '^(ROOT|SWD)\\' } |
     Sort-Object @{e={ if ($_.NetConnectionID -match 'Wi-?Fi|Wireless|WLAN') {0} elseif ($_.NetConnectionID -match 'Ethernet') {1} else {2} }}, Index |
     Select-Object -First 1
[pscustomobject]@{
  serial = "$($b.SerialNumber)"; enclosure = "$($e.SerialNumber)"
  maker = "$($c.Manufacturer)"; model = "$($c.Model)"
  permanent = "$($p.PermanentAddress)"; mac = "$($n.MACAddress)"
} | ConvertTo-Json -Compress
"""


def _run(cmd: list[str], timeout: float = 12.0) -> str:
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=flags)
        return out.stdout or ""
    except (OSError, subprocess.SubprocessError):
        return ""


def clean_serial(value) -> str:
    s = re.sub(r"\s+", " ", str(value or "")).strip()[:64]
    return "" if s.lower() in _BAD_SERIALS or set(s) <= {"0", " "} else s


def clean_mac(value) -> str:
    """AA:BB:CC:DD:EE:FF, or '' for an empty, broadcast or made-up (locally administered) address.
    Windows and macOS can show a random Wi-Fi address that changes; that cannot identify a laptop."""
    hexes = re.sub(r"[^0-9A-Fa-f]", "", str(value or ""))
    if len(hexes) != 12 or hexes.strip("0") == "" or hexes.upper() == "F" * 12:
        return ""
    if int(hexes[:2], 16) & 0b11:  # multicast or locally administered
        return ""
    return ":".join(hexes[i:i + 2] for i in range(0, 12, 2)).upper()


def _node_mac() -> str:
    return clean_mac(f"{uuid.getnode():012x}")  # clean_mac drops Python's random fallback


def detect() -> dict:
    """Best effort; any field the laptop does not report is left empty."""
    info = {"serial_number": "", "mac_address": "", "manufacturer": "", "model": ""}
    if os.name == "nt":
        raw = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS])
        try:
            d = json.loads(raw.strip() or "{}")
        except ValueError:
            d = {}
        info["serial_number"] = clean_serial(d.get("serial")) or clean_serial(d.get("enclosure"))
        info["mac_address"] = clean_mac(d.get("permanent")) or clean_mac(d.get("mac"))
        info["manufacturer"] = str(d.get("maker") or "").strip()[:60]
        info["model"] = str(d.get("model") or "").strip()[:80]
    elif sys.platform == "darwin":
        out = _run(["ioreg", "-c", "IOPlatformExpertDevice", "-d", "2"])
        m = re.search(r'"IOPlatformSerialNumber" = "([^"]+)"', out)
        info["serial_number"] = clean_serial(m.group(1) if m else "")
        info["manufacturer"] = "Apple"
        info["model"] = _run(["sysctl", "-n", "hw.model"]).strip()[:80]
    else:
        for key, path in (("serial_number", "product_serial"), ("manufacturer", "sys_vendor"), ("model", "product_name")):
            try:
                with open(f"/sys/class/dmi/id/{path}", encoding="utf-8") as f:
                    info[key] = f.read().strip()[:80]
            except OSError:
                pass
        info["serial_number"] = clean_serial(info["serial_number"])
    if not info["mac_address"] and sys.platform == "darwin":
        m = re.search(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}", _run(["networksetup", "-getmacaddress", "en0"]))
        info["mac_address"] = clean_mac(m.group(0) if m else "")
    if not info["mac_address"]:
        info["mac_address"] = _node_mac()
    return info
