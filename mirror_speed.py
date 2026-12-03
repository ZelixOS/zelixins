"""Rank a bounded sample of pacman mirrors from the live system."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen
from http.client import HTTPException


def candidates(text):
    return re.findall(r'^\s*#?\s*Server\s*=\s*(https://[^\s#]+/\$repo/os/\$arch)/?\s*$', text, re.MULTILINE)


def measure(server):
    url = server.replace('$repo', 'core').replace('$arch', 'x86_64') + '/core.db'
    sample_size = 65536
    request = Request(url, headers={'Range': f'bytes=0-{sample_size - 1}'})
    start = time.monotonic()
    try:
        with urlopen(request, timeout=3) as response:
            sample = response.read(sample_size)
    except (OSError, HTTPException, ValueError):
        return None
    # Captive portals and mirror error pages can also return HTTP 200.
    if len(sample) != sample_size or not sample.startswith((b'\x1f\x8b', b'\x28\xb5\x2f\xfd', b'\xfd7zXZ', b'BZh')):
        return None
    return time.monotonic() - start


def fastest_mirrors():
    servers = ['https://geo.mirror.pkgbuild.com/$repo/os/$arch']
    try:
        servers.extend(candidates(Path('/etc/pacman.d/mirrorlist').read_text()))
    except (OSError, UnicodeError):
        pass
    if len(set(servers)) < 4:
        try:
            with urlopen('https://archlinux.org/mirrorlist/all/https/', timeout=4) as response:
                servers.extend(candidates(response.read(512000).decode()))
        except (OSError, HTTPException, ValueError):
            pass
    servers = list(dict.fromkeys(servers))[:12]
    with ThreadPoolExecutor(max_workers=4) as pool:
        timings = zip(pool.map(measure, servers), servers)
        return [server for _, server in sorted((t, s) for t, s in timings if t is not None)[:3]]
