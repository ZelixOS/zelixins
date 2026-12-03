"""Multi-desktop selection with optional, user-supplied preview images."""
from pathlib import Path
from installer_translations import DESKTOP_ES
from PyQt6.QtCore import Qt, QSize, QTimer
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                            QCheckBox, QComboBox, QPushButton, QToolButton,
                            QScrollArea, QFrame, QDialog, QStackedWidget)
from desktop_catalog import DESKTOPS, GREETER_NAMES, compatible_greeters, choose_greeter, find_image
from branding import asset_path, PAGE_TITLE_STYLE


class DesktopPage(QWidget):
    def __init__(self, main_window, translate, language):
        super().__init__(main_window)
        self.main_window = main_window
        self.translate = translate
        self.language = language
        self.asset_root = Path(__file__).resolve().parent
        self.cards = {}
        self.checkboxes = {}
        self.asset_signatures = {}
        self.focused_slug = DESKTOPS[0].slug
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 22, 28, 18)
        layout.setSpacing(10)
        self.title = QLabel()
        self.title.setStyleSheet(PAGE_TITLE_STYLE)
        self.subtitle = QLabel()
        self.subtitle.setWordWrap(True)
        self.subtitle.setStyleSheet('color: #a1a1a6; font-size: 13px;')
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)
        self.setStyleSheet("""
            QScrollArea#desktop_scroll { background: #121318; border: none; }
            QWidget#desktop_grid { background: #121318; }
            QScrollBar:vertical { background: #121318; width: 8px; margin: 0; }
            QScrollBar::handle:vertical { background: #55555a; border-radius: 2px; min-height: 24px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
            QFrame#desktop_card, QFrame#desktop_list { background: #131314; border: 1px solid #26262a; border-radius: 2px; }
            QFrame#desktop_row { background: transparent; border: none; border-left: 2px solid transparent; }
            QFrame#desktop_row[focused="true"] { background: #202023; border-left: 2px solid #f2f2f3; }
            QPushButton#desktop_name { background: transparent; border: none; text-align: left; padding: 6px; color: #f2f2f3; }
            QToolButton#desktop_preview { background: #101011; color: #a1a1a6; border: 1px solid #26262a; border-radius: 2px; }
            QToolButton#desktop_preview:hover { border-color: #a1a1a6; }
            QToolButton#wallpaper_preview { background: transparent; color: #c2c2c6; border: none; text-align: left; padding: 0; }
            QToolButton#wallpaper_preview:hover { color: white; }
        """)
        columns = QHBoxLayout()
        columns.setSpacing(12)
        layout.addLayout(columns, 1)
        list_panel = QFrame()
        list_panel.setObjectName('desktop_list')
        list_panel.setFixedWidth(220)
        list_layout = QVBoxLayout(list_panel)
        list_layout.setContentsMargins(10, 12, 10, 10)
        list_layout.setSpacing(7)
        self.selection_heading = QLabel()
        self.selection_heading.setStyleSheet('color: #f2f2f3; font-size: 12px; font-weight: 600;')
        list_layout.addWidget(self.selection_heading)
        self.list_hint = QLabel()
        self.list_hint.setWordWrap(True)
        self.list_hint.setStyleSheet('color: #a1a1a6; font-size: 11px;')
        list_layout.addWidget(self.list_hint)
        scroll = QScrollArea()
        scroll.setObjectName('desktop_scroll')
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content.setObjectName("desktop_grid")
        list_items = QVBoxLayout(content)
        list_items.setContentsMargins(0, 0, 5, 0)
        list_items.setSpacing(0)
        self.detail_stack = QStackedWidget()
        self.minimal_card = QFrame()
        self.minimal_card.setObjectName('desktop_card')
        minimal_layout = QVBoxLayout(self.minimal_card)
        minimal_layout.setContentsMargins(14, 12, 14, 12)
        minimal_layout.setSpacing(8)
        minimal_heading = QHBoxLayout()
        self.minimal_title = QLabel()
        self.minimal_title.setStyleSheet('font-size: 18px; font-weight: 600; color: #f2f2f3;')
        minimal_heading.addWidget(self.minimal_title)
        minimal_heading.addStretch()
        self.minimal_session = QLabel('TTY')
        self.minimal_session.setStyleSheet('color: #a1a1a6; background: #202023; border: 1px solid #3a3a3f; border-radius: 2px; padding: 3px 7px; font-size: 11px;')
        minimal_heading.addWidget(self.minimal_session)
        minimal_layout.addLayout(minimal_heading)
        self.minimal_preview = QToolButton()
        self.minimal_preview.setObjectName('desktop_preview')
        self.minimal_preview.setMinimumHeight(210)
        self.minimal_preview.setSizePolicy(self.minimal_preview.sizePolicy().Policy.Expanding, self.minimal_preview.sizePolicy().Policy.Fixed)
        self.minimal_preview.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.minimal_preview.clicked.connect(lambda: self.open_minimal_image())
        minimal_layout.addWidget(self.minimal_preview)
        self.minimal_description = QLabel()
        self.minimal_description.setWordWrap(True)
        self.minimal_description.setMinimumHeight(36)
        self.minimal_description.setStyleSheet('color: #d0d0d2; font-size: 12px;')
        minimal_layout.addWidget(self.minimal_description)
        self.minimal_detail = QLabel()
        self.minimal_detail.setWordWrap(True)
        self.minimal_detail.setStyleSheet('color: #a1a1a6; font-size: 11px;')
        minimal_layout.addWidget(self.minimal_detail)
        minimal_layout.addStretch()
        self.detail_stack.addWidget(self.minimal_card)
        self.minimal_check = QCheckBox()
        self.minimal_check.setAccessibleName('Minimal')
        self.minimal_check.toggled.connect(self.minimal_changed)
        minimal_row = QFrame()
        minimal_row.setObjectName('desktop_row')
        minimal_row_layout = QHBoxLayout(minimal_row)
        minimal_row_layout.setContentsMargins(7, 3, 7, 3)
        minimal_row_layout.setSpacing(4)
        minimal_row_layout.addWidget(self.minimal_check)
        self.minimal_name_button = QPushButton()
        self.minimal_name_button.setObjectName('desktop_name')
        self.minimal_name_button.clicked.connect(self.show_minimal)
        minimal_row_layout.addWidget(self.minimal_name_button, 1)
        list_items.addWidget(minimal_row)
        self.minimal_row = minimal_row
        for index, desktop in enumerate(DESKTOPS):
            row = QFrame()
            row.setObjectName('desktop_row')
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(7, 3, 7, 3)
            row_layout.setSpacing(4)
            checkbox = QCheckBox()
            checkbox.setAccessibleName(desktop.name)
            checkbox.setChecked(desktop.slug == 'kde-plasma')
            checkbox.toggled.connect(lambda checked, slug=desktop.slug: self.select_desktop(slug, checked))
            checkbox.toggled.connect(self.selection_changed)
            name_button = QPushButton(desktop.name)
            name_button.setObjectName('desktop_name')
            name_button.clicked.connect(lambda _checked=False, slug=desktop.slug: self.show_desktop(slug))
            row_layout.addWidget(checkbox)
            row_layout.addWidget(name_button, 1)
            list_items.addWidget(row)
            card = QFrame()
            card.setObjectName('desktop_card')
            body = QVBoxLayout(card)
            body.setContentsMargins(14, 12, 14, 12)
            body.setSpacing(8)
            heading = QHBoxLayout()
            heading.setSpacing(8)
            card_title = QLabel(desktop.name)
            card_title.setStyleSheet('font-size: 18px; font-weight: 600; color: #f2f2f3;')
            heading.addWidget(card_title)
            badge = QLabel(desktop.session)
            badge.setStyleSheet('color: #a1a1a6; background: #202023; border: 1px solid #3a3a3f; border-radius: 2px; padding: 3px 7px; font-size: 11px;')
            heading.addStretch()
            heading.addWidget(badge)
            body.addLayout(heading)
            preview = QToolButton()
            preview.setObjectName('desktop_preview')
            preview.setMinimumHeight(210)
            preview.setSizePolicy(preview.sizePolicy().Policy.Expanding, preview.sizePolicy().Policy.Fixed)
            preview.clicked.connect(lambda _=False, slug=desktop.slug: self.open_image(slug, 'preview'))
            body.addWidget(preview)
            description = QLabel()
            description.setWordWrap(True)
            description.setMinimumHeight(36)
            description.setStyleSheet('color: #d0d0d2; font-size: 12px;')
            body.addWidget(description)
            detail = QLabel()
            detail.setWordWrap(True)
            detail.setStyleSheet('color: #a1a1a6; font-size: 11px;')
            body.addWidget(detail)
            wallpaper = QToolButton()
            wallpaper.setObjectName('wallpaper_preview')
            wallpaper.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            wallpaper.setFixedHeight(25)
            wallpaper.clicked.connect(lambda _=False, slug=desktop.slug: self.open_image(slug, 'wallpaper'))
            body.addWidget(wallpaper, 0, Qt.AlignmentFlag.AlignLeft)
            body.addStretch()
            self.detail_stack.addWidget(card)
            self.checkboxes[desktop.name] = checkbox
            self.cards[desktop.slug] = dict(frame=card, row=row, name_button=name_button,
                                           preview=preview, wallpaper=wallpaper,
                                           description=description, detail=detail)
        list_items.addStretch()
        scroll.setWidget(content)
        list_layout.addWidget(scroll, 1)
        columns.addWidget(list_panel)
        columns.addWidget(self.detail_stack, 1)
        greeter_panel = QFrame()
        self.greeter_panel = greeter_panel
        greeter_panel.setStyleSheet('QFrame { background: #131314; border: 1px solid #26262a; border-radius: 2px; } QLabel { border: none; } QComboBox { min-height: 30px; }')
        greeter_row = QHBoxLayout(greeter_panel)
        greeter_row.setContentsMargins(14, 8, 14, 8)
        self.greeter_label = QLabel()
        self.greeter_label.setStyleSheet('font-weight: 600; color: #e5e8ef;')
        self.greeter_combo = QComboBox()
        self.greeter_combo.setMinimumWidth(190)
        greeter_row.addWidget(self.greeter_label)
        greeter_row.addWidget(self.greeter_combo, 1)
        layout.addWidget(greeter_panel)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setStyleSheet('color: #B5B5BE; font-size: 12px;')
        layout.addWidget(self.status)
        navigation = QHBoxLayout()
        self.back_btn = QPushButton()
        self.back_btn.clicked.connect(main_window.prev_page)
        self.next_btn = QPushButton()
        self.next_btn.setObjectName('primary_btn')
        self.next_btn.clicked.connect(main_window.next_page)
        navigation.addWidget(self.back_btn)
        navigation.addStretch()
        navigation.addWidget(self.next_btn)
        layout.addLayout(navigation)
        self.retranslate()
        # Refresh optional files added while the installer is open, without changing selection.
        self.asset_timer = QTimer(self)
        self.asset_timer.timeout.connect(self.refresh_assets)
        self.asset_timer.start(2000)

    def selected_desktops(self):
        if self.minimal_check.isChecked():
            return ['Minimal']
        return [desktop.name for desktop in DESKTOPS if self.checkboxes[desktop.name].isChecked()]

    def selected_greeter(self):
        if self.minimal_check.isChecked():
            return None
        return choose_greeter(self.selected_desktops(), self.greeter_combo.currentData())

    def minimal_changed(self, checked):
        if checked:
            for checkbox in self.checkboxes.values():
                checkbox.setChecked(False)
            if hasattr(self.main_window, 'profile_page'):
                self.main_window.profile_page.set_profile('minimal')
        self.selection_changed()

    def select_desktop(self, slug, checked):
        if checked:
            self.minimal_check.setChecked(False)
        self.show_desktop(slug)

    def show_desktop(self, slug):
        previous = self.focused_slug
        self.focused_slug = slug
        self.detail_stack.setCurrentWidget(self.cards[slug]['frame'])
        self.minimal_row.setProperty('focused', False)
        self.minimal_row.style().unpolish(self.minimal_row)
        self.minimal_row.style().polish(self.minimal_row)
        for changed_slug in {previous, slug}:
            row = self.cards[changed_slug]['row']
            row.setProperty('focused', changed_slug == slug)
            row.style().unpolish(row)
            row.style().polish(row)
        self.refresh_assets(slug=slug)

    def show_minimal(self):
        self.detail_stack.setCurrentWidget(self.minimal_card)
        self.minimal_row.setProperty('focused', True)
        self.minimal_row.style().unpolish(self.minimal_row)
        self.minimal_row.style().polish(self.minimal_row)

    def selection_changed(self):
        names = self.selected_desktops()
        if names == ['Minimal']:
            self.show_minimal()
            self.greeter_panel.hide()
            self.greeter_combo.clear()
            self.greeter_combo.setEnabled(False)
            self.next_btn.setEnabled(True)
            self.status.setText(self.translate('desktop_minimal_note'))
            self.selection_heading.setText(self.translate('desktop_selection_heading').format(count=1))
            return
        self.greeter_panel.show()
        options = compatible_greeters(names)
        previous = self.greeter_combo.currentData()
        recommended = choose_greeter(names) if options else None
        self.greeter_combo.blockSignals(True)
        self.greeter_combo.clear()
        for greeter in options:
            suffix = ' — ' + self.translate('desktop_recommended') if greeter == recommended else ''
            self.greeter_combo.addItem(GREETER_NAMES[greeter]+suffix, greeter)
        selected = previous if previous in options else recommended
        self.greeter_combo.setCurrentIndex(self.greeter_combo.findData(selected))
        self.greeter_combo.blockSignals(False)
        self.greeter_combo.setEnabled(bool(options))
        self.next_btn.setEnabled(bool(names and options))
        if not names:
            message = self.translate('desktop_none')
        elif not options:
            message = self.translate('desktop_incompatible')
        elif previous and previous not in options:
            message = self.translate('desktop_changed')
        else:
            message = self.translate('desktop_selected').format(count=len(names))
        self.status.setText(message)
        self.selection_heading.setText(self.translate('desktop_selection_heading').format(count=len(names)))

    def image_path(self, slug, kind):
        if kind == 'preview':
            return find_image(asset_path('previews', 'previews'), slug)
        if slug == 'kde-plasma':
            existing = asset_path('kde_wallpaper', 'zelixdeps/usr/share/wallpapers/Zelix/minimalistic.png')
            return existing if existing.is_file() else None
        return find_image(asset_path('backgrounds', 'backgrounds')/slug, 'wallpaper')

    def refresh_assets(self, force=False, slug=None):
        path = self.asset_root/'previews'/'minimal-console.png'
        try:
            signature = (str(path), path.stat().st_mtime_ns, path.stat().st_size)
        except OSError:
            signature = None
        if force or self.asset_signatures.get(('minimal', 'preview')) != signature:
            self.asset_signatures[('minimal', 'preview')] = signature
            pixmap = QPixmap(str(path)) if signature else QPixmap()
            if pixmap.isNull():
                self.minimal_preview.setIcon(QIcon())
                self.minimal_preview.setText(self.translate('preview_missing'))
                self.minimal_preview.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
                self.minimal_preview.setEnabled(False)
            else:
                self.minimal_preview.setText('')
                self.minimal_preview.setIcon(QIcon(pixmap))
                self.minimal_preview.setIconSize(QSize(640, 220))
                self.minimal_preview.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                self.minimal_preview.setEnabled(True)
                self.minimal_preview.setToolTip(self.translate('preview_enlarge'))
        for desktop in DESKTOPS:
            if slug is not None and desktop.slug != slug:
                continue
            for kind in ('preview', 'wallpaper'):
                path = self.image_path(desktop.slug, kind)
                try:
                    signature = (str(path), path.stat().st_mtime_ns, path.stat().st_size) if path else None
                except OSError:
                    path, signature = None, None
                key = (desktop.slug, kind)
                if not force and key in self.asset_signatures and signature == self.asset_signatures[key]:
                    continue
                self.asset_signatures[key] = signature
                button = self.cards[desktop.slug][kind]
                pixmap = QPixmap(str(path)) if path else QPixmap()
                if pixmap.isNull():
                    text = self.translate('preview_missing' if kind == 'preview' else 'wallpaper_unavailable')
                    button.setIcon(QIcon())
                    button.setText(text)
                    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
                    button.setEnabled(False)
                else:
                    button.setText('' if kind == 'preview' else self.translate('wallpaper_preview'))
                    button.setIcon(QIcon(pixmap))
                    button.setIconSize(QSize(640, 220) if kind == 'preview' else QSize(24, 24))
                    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly if kind == 'preview'
                                              else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                    button.setEnabled(True)
                    button.setToolTip(self.translate('preview_enlarge'))

    def open_minimal_image(self):
        path = self.asset_root/'previews'/'minimal-console.png'
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(self.translate('desktop_minimal'))
        layout = QVBoxLayout(dialog)
        label = QLabel()
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        available = self.screen().availableGeometry().size()
        label.setPixmap(pixmap.scaled(available.width()*3//4, available.height()*3//4,
                                      Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        layout.addWidget(label)
        dialog.exec()

    def open_image(self, slug, kind):
        path = self.image_path(slug, kind)
        pixmap = QPixmap(str(path)) if path else QPixmap()
        if pixmap.isNull():
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(next(d.name for d in DESKTOPS if d.slug == slug))
        layout = QVBoxLayout(dialog)
        label = QLabel()
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        available = self.screen().availableGeometry().size()
        label.setPixmap(pixmap.scaled(available.width()*3//4, available.height()*3//4,
                                    Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        layout.addWidget(label)
        dialog.exec()

    def retranslate(self):
        language = self.language()
        self.minimal_check.setText('')
        self.minimal_title.setText(self.translate('desktop_minimal'))
        self.minimal_name_button.setText(self.translate('desktop_minimal'))
        self.minimal_description.setText(self.translate('desktop_minimal_note'))
        self.minimal_detail.setText(self.translate('desktop_minimal_detail'))
        self.title.setText(self.translate('desktop_title'))
        self.subtitle.setText(self.translate('desktop_subtitle'))
        self.list_hint.setText(self.translate('desktop_list_hint'))
        self.greeter_label.setText(self.translate('greeter'))
        self.back_btn.setText(self.translate('back'))
        self.next_btn.setText(self.translate('next'))
        for desktop in DESKTOPS:
            card = self.cards[desktop.slug]
            description = desktop.description_tr if language == 'tr' else desktop.description_en
            appearance = desktop.appearance_tr if language == 'tr' else desktop.appearance_en
            if language == 'es':
                description, appearance = DESKTOP_ES[desktop.slug]
            card['description'].setText(description)
            card['detail'].setText(appearance)
            card['frame'].setToolTip(self.translate('desktop_login') + ' · '.join(GREETER_NAMES[g] for g in desktop.greeters))
        self.selection_changed()
        self.refresh_assets(force=True, slug=self.focused_slug)
        self.show_desktop(self.focused_slug)
