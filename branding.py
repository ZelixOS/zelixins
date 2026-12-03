"""Installer branding loaded from the packaged config directory."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / 'config' / 'branding.json'
_COLOR = re.compile(r'#[0-9a-fA-F]{6}\b')


def load_branding(path=CONFIG):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Branding config must be a JSON object')
    colors = data.get('colors', {})
    if not isinstance(colors, dict) or any(
        not _COLOR.fullmatch(key) or not isinstance(value, str) or not _COLOR.fullmatch(value)
        for key, value in colors.items()
    ):
        raise ValueError('Branding colors must map six-digit hex colors to six-digit hex colors')
    return data


BRAND = load_branding()
PAGE_TITLE_STYLE = 'font-size: 28px; font-weight: 600; color: #f2f2f3;'


def brand_text(key, fallback):
    value = BRAND.get('brand', {}).get(key, fallback)
    return value if isinstance(value, str) and value else fallback


def asset_path(key, fallback):
    """Resolve image paths inside the packaged installer directory."""
    value = BRAND.get('images', {}).get(key, fallback)
    if not isinstance(value, str):
        raise ValueError('Invalid image path for ' + key)
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError('Image path escapes installer directory: ' + key)
    return path


def themed(css):
    colors = {key.lower(): value for key, value in BRAND.get('colors', {}).items()}
    return _COLOR.sub(lambda match: colors.get(match.group().lower(), match.group()), css)


def install_brand_styles(window):
    from theme_support import SystemTheme
    return SystemTheme(window, themed)
