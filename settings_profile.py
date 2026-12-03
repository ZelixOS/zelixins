"""Versioned, credential-free installer preferences."""
import json
from pathlib import Path

FIELDS = {'locale', 'keyboard', 'timezone', 'kernels', 'bootloader', 'desktops',
          'greeter', 'mirror_regions', 'profile', 'components', 'packages',
          'multilib', 'root_fs', 'home_fs', 'separate_home', 'root_gib', 'compression', 'zram'}


def read_settings(path):
    if Path(path).stat().st_size > 65536:
        raise ValueError('Settings file is too large')
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('version') != 1 or set(data) != FIELDS | {'version'}:
        raise ValueError('Unsupported settings file')
    for key, value in data.items():
        if key == 'version':
            continue
        if key in {'kernels', 'desktops', 'mirror_regions', 'components', 'packages'}:
            if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                raise ValueError('Invalid setting: ' + key)
        elif key in {'multilib', 'separate_home', 'compression', 'zram'}:
            if not isinstance(value, bool):
                raise ValueError('Invalid setting: ' + key)
        elif key == 'root_gib':
            if not isinstance(value, int) or not 20 <= value <= 1024 * 1024:
                raise ValueError('Invalid setting: ' + key)
        elif key == 'greeter' and value is None:
            continue
        elif not isinstance(value, str):
            raise ValueError('Invalid setting: ' + key)
    return data


def write_settings(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
