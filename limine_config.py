#!/usr/bin/env python3
"""Verify and finish Archinstall's Limine boot entries on the target."""
from pathlib import Path
import re
import sys
from branding import brand_text


def configure_limine(target, splash=False):
    name = brand_text('name', 'ZelixOS')
    if any(character in name for character in '\n\r/'):
        raise ValueError('Invalid boot menu name in branding configuration.')
    target = Path(target).resolve()
    if target == Path('/') or not (target / 'etc/passwd').is_file():
        raise ValueError('Expected a mounted target filesystem.')
    paths = [target / 'boot/EFI/BOOT/limine.conf',
             target / 'boot/EFI/arch-limine/limine.conf']
    available = [path for path in paths if path.is_file()]
    if len(available) != 1:
        raise ValueError('Expected one Limine configuration on the EFI partition.')
    path = available[0]
    original = path.read_text(encoding='utf-8')
    if not re.search(r'^/(?:Arch Linux|' + re.escape(name) + r') \(', original, re.MULTILINE):
        raise ValueError('Limine configuration has no Archinstall kernel entry.')
    lines = []
    for line in original.splitlines():
        if line.startswith('/Arch Linux ('):
            line = '/' + name + ' (' + line[len('/Arch Linux ('):]
        elif splash and re.match(r'^\s*cmdline:', line):
            prefix, params = line.split(':', 1)
            words = params.split()
            words.extend(word for word in ('quiet', 'splash') if word not in words)
            line = prefix + ': ' + ' '.join(words)
        lines.append(line)
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return path


if __name__ == '__main__':
    configure_limine(sys.argv[1], len(sys.argv) > 2 and sys.argv[2] == 'splash')
