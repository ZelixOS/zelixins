"""Follow the desktop's Qt color scheme in Zelix widget applications."""

import re

from PyQt6.QtCore import QObject, QEvent, Qt, QTimer
from PyQt6.QtGui import QGuiApplication, QPalette
from PyQt6.QtWidgets import QApplication, QWidget

_HEX = re.compile(r'#[0-9a-fA-F]{6}\b')
_RGB = re.compile(r'rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)')


def is_dark():
    scheme = QGuiApplication.styleHints().colorScheme()
    if scheme != Qt.ColorScheme.Unknown:
        return scheme == Qt.ColorScheme.Dark
    return QApplication.palette().color(QPalette.ColorRole.Window).lightness() < 128


def light_css(css):
    """Convert the monochrome dark palette, retaining colored status accents."""
    def convert(red, green, blue):
        low, high = min(red, green, blue), max(red, green, blue)
        value = (red + green + blue) / 3
        if high - low > 65 and high > 115:
            # Status colors remain recognizable, but bright ones need contrast on white.
            factor = min(1, 145 / high)
            return tuple(round(component * factor) for component in (red, green, blue))
        if value < 35:
            level = 255 if value < 12 else 248
        elif value < 75:
            level = 240 if value < 50 else 226
        elif value < 120:
            level = 205
        elif value < 175:
            level = 95
        else:
            level = 32 if value > 220 else 55
        return (level, level, level)

    def hex_color(match):
        color = match.group()[1:]
        rgb = convert(*(int(color[index:index + 2], 16) for index in (0, 2, 4)))
        return '#%02x%02x%02x' % rgb

    def rgba_color(match):
        rgb = convert(*(int(match.group(index)) for index in (1, 2, 3)))
        return 'rgba(%d, %d, %d, %s)' % (*rgb, match.group(4))

    return _RGB.sub(rgba_color, _HEX.sub(hex_color, css))


class SystemTheme(QObject):
    """Reapply source styles when the system changes, including later widgets."""

    def __init__(self, window, transform=lambda css: css):
        super().__init__(window)
        self.window = window
        self.transform = transform
        self.dark = is_dark()
        self._applying = False
        app = QApplication.instance()
        app.installEventFilter(self)
        QGuiApplication.styleHints().colorSchemeChanged.connect(self.refresh)
        app.paletteChanged.connect(self._palette_changed)
        self.refresh()

    def _palette_changed(self):
        if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Unknown:
            self.refresh()

    def _belongs(self, widget):
        return widget is self.window or self.window.isAncestorOf(widget)

    def _apply(self, widget, source):
        css = self.transform(source)
        if not self.dark:
            css = light_css(css)
        widget.setProperty("zelixRenderedCss", css)
        self._applying = True
        try:
            if widget.styleSheet() != css:
                widget.setStyleSheet(css)
        finally:
            self._applying = False

    def _remember(self, widget, source):
        widget.setProperty("zelixSourceCss", source)

    def eventFilter(self, obj, event):
        try:
            if not self._applying and isinstance(obj, QWidget) and self._belongs(obj):
                if event.type() == QEvent.Type.ChildAdded:
                    QTimer.singleShot(0, self.refresh)
                elif event.type() in (QEvent.Type.StyleChange, QEvent.Type.Show):
                    source = obj.styleSheet()
                    if source != obj.property("zelixRenderedCss"):
                        self._remember(obj, source)
                        self._apply(obj, source)
        except (RuntimeError, AttributeError):
            # Qt can still dispatch child events while the window is being destroyed.
            pass
        return False

    def refresh(self, *_args):
        previous = self.dark
        self.dark = is_dark()
        for widget in (self.window, *self.window.findChildren(QWidget)):
            source = widget.property("zelixSourceCss")
            if source is None:
                source = widget.styleSheet()
                if source:
                    self._remember(widget, source)
            if source:
                self._apply(widget, source)
        if previous != self.dark and hasattr(self, 'on_change'):
            self.on_change()
