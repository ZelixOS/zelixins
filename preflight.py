"""Read-only checks before starting a disk installation."""
import os
import re
import subprocess

MIN_DISK_BYTES = 25 * 1024**3


def available_packages(packages, runner=subprocess.run):
    """Return missing official repository packages, or None if probe failed."""
    packages = sorted(set(packages))
    if not packages:
        return []
    try:
        result = runner(['pacman', '-Si', '--', *packages], capture_output=True,
                        text=True, env={**os.environ, 'LC_ALL': 'C'}, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = set(re.findall(r'^Name\s*:\s*(\S+)', result.stdout, re.MULTILINE))
    missing = sorted(set(packages) - found)
    errors = result.stderr.strip().splitlines()
    expected = {f"error: package '{name}' was not found" for name in missing}
    if result.returncode or errors or missing:
        if not missing or result.returncode != 1 or set(errors) != expected:
            return None
    return missing


def check_installation(network, disk_exists, disk_bytes, uefi, bootloader,
                       packages, package_probe=available_packages):
    """Return ordered (check, passed, detail) records."""
    missing = package_probe(packages) if network else None
    firmware_ok = bootloader in {'Grub', 'Systemd-boot', 'Refind', 'Limine'} and (uefi or bootloader == 'Grub')
    return [
        ('network', network, ''),
        ('disk', disk_exists and disk_bytes >= MIN_DISK_BYTES,
         f'{disk_bytes / 1024**3:.2f} GiB / {MIN_DISK_BYTES // 1024**3} GiB' if disk_exists else ''),
        ('firmware', firmware_ok, 'UEFI' if uefi else 'BIOS'),
        ('packages', missing == [], ', '.join(missing or []) if missing is not None else ('preflight_probe_failed' if network else 'preflight_requires_network')),
    ]
