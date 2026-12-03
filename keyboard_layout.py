"""Apply an XKB layout to key events received by the installer only."""
import ctypes
import ctypes.util
from pathlib import Path

from PyQt6.QtCore import QObject, QEvent, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QWidget


class _RuleNames(ctypes.Structure):
    _fields_ = [(name, ctypes.c_char_p) for name in
                ('rules', 'model', 'layout', 'variant', 'options')]


def console_layouts():
    """Resolve console names to XKB layouts and variants used by the live system."""
    mapping = {}
    table = Path('/usr/share/systemd/kbd-model-map')
    if table.is_file():
        for line in table.read_text().splitlines():
            fields = line.partition('#')[0].split()
            if len(fields) >= 4:
                variant = fields[3].split(',')[0]
                mapping.setdefault(fields[0], (fields[1].split(',')[0], None if variant == '-' else variant))
    for name in ('trq', 'tr_q-latin5'):
        mapping[name] = ('tr', None)
    for name in ('tr-f', 'trf', 'tr_f-latin5', 'trf-fgGIod'):
        mapping[name] = ('tr', 'f')
    mapping.setdefault('uk', ('gb', None))
    return mapping


class AppKeyboardLayout(QObject):
    def __init__(self, app, window):
        super().__init__(window)
        self.window = window
        library = ctypes.util.find_library('xkbcommon')
        if not library:
            raise RuntimeError('libxkbcommon is required for app keyboard layouts')
        self.xkb = ctypes.CDLL(library)
        self._declare_functions()
        self.layouts = console_layouts()
        self.context = self.xkb.xkb_context_new(0)
        self.keymap = None
        self.state = None
        self.layout = None
        self._sending_translated = False
        self.app = app
        app.installEventFilter(self)

    def _declare_functions(self):
        xkb = self.xkb
        xkb.xkb_context_new.argtypes = [ctypes.c_int]
        xkb.xkb_context_new.restype = ctypes.c_void_p
        xkb.xkb_context_unref.argtypes = [ctypes.c_void_p]
        xkb.xkb_keymap_new_from_names.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RuleNames), ctypes.c_int]
        xkb.xkb_keymap_new_from_names.restype = ctypes.c_void_p
        xkb.xkb_state_new.argtypes = [ctypes.c_void_p]
        xkb.xkb_state_new.restype = ctypes.c_void_p
        xkb.xkb_state_update_key.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        xkb.xkb_state_key_get_utf8.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t]
        xkb.xkb_state_key_get_utf8.restype = ctypes.c_int
        xkb.xkb_keymap_unref.argtypes = [ctypes.c_void_p]
        xkb.xkb_state_unref.argtypes = [ctypes.c_void_p]

    def set_layout(self, layout):
        if not layout or not layout.isascii() or not layout.replace('-', '').replace('_', '').isalnum():
            raise ValueError('Invalid XKB layout name')
        layout, variant = self.layouts.get(layout, (layout, None))
        names = _RuleNames(None, None, layout.encode(), variant.encode() if variant else None, None)
        keymap = self.xkb.xkb_keymap_new_from_names(self.context, ctypes.byref(names), 0)
        if not keymap:
            raise ValueError('Unknown XKB layout: ' + layout)
        state = self.xkb.xkb_state_new(keymap)
        if not state:
            self.xkb.xkb_keymap_unref(keymap)
            raise RuntimeError('Unable to initialize XKB state')
        if self.state:
            self.xkb.xkb_state_unref(self.state)
            self.xkb.xkb_keymap_unref(self.keymap)
        self.keymap, self.state, self.layout = keymap, state, layout

    def eventFilter(self, watched, event):
        if (self._sending_translated or self.state is None
                or event.type() not in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease)):
            return False
        if not isinstance(watched, QWidget) or not (watched is self.window or self.window.isAncestorOf(watched)):
            return False
        keycode = event.nativeScanCode()
        if not keycode:
            return False
        # Both Qt xcb and Qt Wayland already report nativeScanCode in XKB units.
        pressed = event.type() == QEvent.Type.KeyPress
        if not event.isAutoRepeat():
            self.xkb.xkb_state_update_key(self.state, keycode, int(pressed))
        text_buffer = ctypes.create_string_buffer(16)
        size = self.xkb.xkb_state_key_get_utf8(self.state, keycode, text_buffer, len(text_buffer))
        text = text_buffer.value.decode('utf-8') if size > 0 else ''
        if not text or not text.isprintable():
            return False
        modifiers = event.modifiers()
        if modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier):
            return False
        upper = text.upper()
        key = ord(upper) if len(upper) == 1 else event.key()
        translated = QKeyEvent(event.type(), key, modifiers, keycode,
                               event.nativeVirtualKey(), event.nativeModifiers(), text,
                               event.isAutoRepeat(), event.count())
        self._sending_translated = True
        try:
            self.app.sendEvent(watched, translated)
        finally:
            self._sending_translated = False
        return True

    def clear_layout(self):
        if self.state:
            self.xkb.xkb_state_unref(self.state)
            self.xkb.xkb_keymap_unref(self.keymap)
            self.state = self.keymap = self.layout = None

    def close(self):
        self.app.removeEventFilter(self)
        self.clear_layout()
        if self.context:
            self.xkb.xkb_context_unref(self.context)
            self.context = None
