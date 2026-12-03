"""Filesystem, home layout, and partition-plan selection."""
import os
import shutil
import subprocess
from PyQt6.QtCore import Qt, QProcess, QSignalBlocker
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QComboBox,
                            QCheckBox, QSpinBox, QPushButton, QScrollArea,
                            QTreeWidget, QTreeWidgetItem, QMessageBox, QFrame, QRadioButton, QButtonGroup)
from disk_layout import (ESP_TYPES, FILESYSTEMS, OTHER_FORMATS, build_partitions,
                         build_existing_partitions, probe_partitions, partition_device)
from branding import PAGE_TITLE_STYLE


class DiskConfigPage(QWidget):
    def __init__(self, parent, translate, scan_disks, disk_size, is_uefi):
        super().__init__(parent)
        self.main_window, self.tr_text = parent, translate
        self._scan_disks, self._disk_size, self._is_uefi = scan_disks, disk_size, is_uefi
        self._size_bytes = 0
        self.partition_snapshot = []
        self._partition_probe_error = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(scroll.Shape.NoFrame)
        scroll.setStyleSheet('QScrollArea { background: #121318; border: none; } QScrollBar:vertical { background: #121318; width: 7px; margin: 0; } QScrollBar::handle:vertical { background: #4b5668; border-radius: 3px; min-height: 28px; } QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; } QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }')
        body = QWidget()
        body.setObjectName('diskContent')
        body.setStyleSheet('QWidget#diskContent { background: #0b0b0c; }')
        content = QVBoxLayout(body)
        content.setContentsMargins(0, 0, 10, 0)
        content.setSpacing(12)
        self.title_label = QLabel()
        self.title_label.setStyleSheet(PAGE_TITLE_STYLE)
        content.addWidget(self.title_label)
        self.warn_label = QLabel()
        self.warn_label.setWordWrap(True)
        self.warn_label.setStyleSheet('color: #f0a6a6; font-size: 12px;')
        content.addWidget(self.warn_label)
        self.mode_panel = QFrame()
        self.mode_panel.setStyleSheet('QFrame { background: #131314; border: 1px solid #26262a; } QLabel { border: none; }')
        mode_layout = QVBoxLayout(self.mode_panel)
        mode_layout.setContentsMargins(16, 12, 16, 12)
        mode_layout.setSpacing(6)
        self.mode_group = QButtonGroup(self)
        self.mode_buttons = {}
        self.mode_notes = {}
        for mode in ('replace', 'erase', 'manual'):
            button = QRadioButton()
            note = QLabel()
            note.setWordWrap(True)
            note.setStyleSheet('color: #a1a1a6; font-size: 11px;')
            mode_layout.addWidget(button)
            mode_layout.addWidget(note)
            self.mode_group.addButton(button)
            self.mode_buttons[mode] = button
            self.mode_notes[mode] = note
        self.mode_buttons['erase'].setChecked(True)
        for button in self.mode_buttons.values():
            button.toggled.connect(self.refresh_layout)
        content.addWidget(self.mode_panel)
        self.form = QFormLayout()
        self.form.setSpacing(10)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.disk_select_label = QLabel()
        self.disk_combo = QComboBox()
        self.refresh_btn = QPushButton()
        disk_panel = QFrame()
        disk_panel.setStyleSheet('QFrame { background: #131314; border: 1px solid #26262a; } QLabel { border: none; }')
        disk_row = QHBoxLayout(disk_panel)
        disk_row.setContentsMargins(16, 10, 16, 10)
        disk_row.addWidget(self.disk_select_label)
        disk_row.addWidget(self.disk_combo, 1)
        disk_row.addWidget(self.refresh_btn)
        content.insertWidget(2, disk_panel)
        self.root_fs_label = QLabel()
        self.root_fs_combo = QComboBox()
        self.home_fs_label = QLabel()
        self.home_fs_combo = QComboBox()
        for combo in (self.root_fs_combo, self.home_fs_combo):
            for filesystem in FILESYSTEMS:
                combo.addItem('Btrfs' if filesystem == 'btrfs' else filesystem.upper(), filesystem)
            combo.insertSeparator(combo.count())
            for filesystem in OTHER_FORMATS:
                combo.addItem(filesystem.upper(), filesystem)
                combo.model().item(combo.count() - 1).setEnabled(False)
        self.form.addRow(self.root_fs_label, self.root_fs_combo)
        self.separate_home_check = QCheckBox()
        self.form.addRow('', self.separate_home_check)
        self.root_size_label = QLabel()
        self.root_size_spin = QSpinBox()
        self.root_size_spin.setRange(20, 1024 * 1024)
        self.root_size_spin.setValue(50)
        self.root_size_spin.setSuffix(' GiB')
        self.root_size_spin.setStyleSheet('QSpinBox { background: #17181d; border: 1px solid #282932; border-radius: 2px; padding: 8px; font-size: 14px; }')
        self.form.addRow(self.root_size_label, self.root_size_spin)
        self.form.addRow(self.home_fs_label, self.home_fs_combo)
        self.compression_check = QCheckBox()
        self.compression_check.setChecked(True)
        self.form.addRow('', self.compression_check)
        self.zram_check = QCheckBox()
        self.zram_check.setChecked(True)
        self.form.addRow('', self.zram_check)
        self.zram_note = QLabel()
        self.zram_note.setWordWrap(True)
        self.zram_note.setStyleSheet('color: #a5afbf; font-size: 11px;')
        self.form.addRow('', self.zram_note)
        form_panel = QWidget()
        form_panel.setObjectName('diskFormPanel')
        form_panel.setStyleSheet('QWidget#diskFormPanel { background: #131314; border: 1px solid #26262a; border-radius: 2px; } QLabel { border: none; }')
        self.form.setContentsMargins(16, 14, 16, 14)
        form_panel.setLayout(self.form)
        content.addWidget(form_panel)
        self.existing_panel = QFrame()
        self.existing_panel.setStyleSheet('QFrame { background: #131314; border: 1px solid #26262a; } QLabel { border: none; }')
        existing_form = QFormLayout(self.existing_panel)
        existing_form.setContentsMargins(16, 14, 16, 14)
        existing_form.setSpacing(10)
        self.existing_root_label = QLabel()
        self.existing_root_combo = QComboBox()
        self.existing_root_combo.setPlaceholderText(self.tr_text('disk_choose_partition'))
        existing_form.addRow(self.existing_root_label, self.existing_root_combo)
        self.existing_boot_label = QLabel()
        self.existing_boot_combo = QComboBox()
        self.existing_boot_combo.setPlaceholderText(self.tr_text('disk_choose_partition'))
        existing_form.addRow(self.existing_boot_label, self.existing_boot_combo)
        self.existing_home_label = QLabel()
        self.existing_home_combo = QComboBox()
        existing_form.addRow(self.existing_home_label, self.existing_home_combo)
        self.existing_fs_label = QLabel()
        self.existing_fs_combo = QComboBox()
        for filesystem in FILESYSTEMS:
            self.existing_fs_combo.addItem('Btrfs' if filesystem == 'btrfs' else filesystem.upper(), filesystem)
        existing_form.addRow(self.existing_fs_label, self.existing_fs_combo)
        self.format_boot_check = QCheckBox()
        self.format_home_check = QCheckBox()
        existing_form.addRow('', self.format_boot_check)
        existing_form.addRow('', self.format_home_check)
        self.editor_btn = QPushButton()
        existing_form.addRow('', self.editor_btn)
        self.editor_btn.clicked.connect(self.open_partition_editor)
        self.partition_editor = QProcess(self)
        self.partition_editor.finished.connect(self.refresh_partitions)
        self.partition_editor.stateChanged.connect(lambda state: self.setEnabled(
            state == QProcess.ProcessState.NotRunning))
        self.partition_editor.errorOccurred.connect(lambda _error: QMessageBox.warning(
            self, self.tr_text('disk_title'), self.tr_text('disk_editor_missing')))
        content.addWidget(self.existing_panel)
        self.filesystem_note = QLabel()
        self.filesystem_note.setWordWrap(True)
        self.filesystem_note.setStyleSheet('color: #a5afbf; font-size: 11px;')
        content.addWidget(self.filesystem_note)
        self.layout_title = QLabel()
        self.layout_title.setStyleSheet('font-size: 13px; font-weight: 600;')
        content.addWidget(self.layout_title)
        self.untouched_label = QLabel()
        self.untouched_label.setWordWrap(True)
        self.untouched_label.setStyleSheet('color: #a1a1a6; font-size: 11px;')
        content.addWidget(self.untouched_label)
        self.partition_tree = QTreeWidget()
        self.partition_tree.setColumnCount(5)
        self.partition_tree.setRootIsDecorated(True)
        self.partition_tree.setStyleSheet('QTreeWidget { background: #191b22; border: 1px solid #30333d; border-radius: 2px; } QTreeWidget::item { height: 26px; } QHeaderView::section { background: #242933; color: #b8c4d6; padding: 7px; border: none; }')
        self.partition_tree.setMinimumHeight(170)
        content.addWidget(self.partition_tree)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet('font-size: 12px; color: #aab7c9;')
        content.addWidget(self.status_label)
        content.addStretch()
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        self.scroll = scroll
        navigation = QHBoxLayout()
        self.back_btn = QPushButton()
        self.back_btn.clicked.connect(parent.prev_page)
        self.next_btn = QPushButton()
        self.next_btn.clicked.connect(parent.next_page)
        navigation.addWidget(self.back_btn)
        navigation.addStretch()
        navigation.addWidget(self.next_btn)
        outer.addLayout(navigation)
        self.refresh_btn.clicked.connect(self.refresh_disks)
        self.disk_combo.currentIndexChanged.connect(self._disk_changed)
        self.existing_root_combo.currentIndexChanged.connect(self._root_partition_changed)
        for combo in (self.existing_boot_combo, self.existing_home_combo, self.existing_fs_combo):
            combo.currentIndexChanged.connect(self.refresh_layout)
        self.existing_boot_combo.currentIndexChanged.connect(lambda: self.format_boot_check.setChecked(False))
        self.existing_home_combo.currentIndexChanged.connect(lambda: self.format_home_check.setChecked(False))
        for checkbox in (self.format_boot_check, self.format_home_check):
            checkbox.toggled.connect(self.refresh_layout)
        for checkbox in (self.separate_home_check, self.compression_check):
            checkbox.toggled.connect(self.refresh_layout)
        for combo in (self.root_fs_combo, self.home_fs_combo):
            combo.currentIndexChanged.connect(self.refresh_layout)
        self.root_size_spin.valueChanged.connect(self.refresh_layout)
        self.retranslate()
        self.refresh_disks(initial=True)

    def kernel_count(self):
        system = getattr(self.main_window, 'system_page', None)
        return len(system.selected_kernels()) if system else 1

    def selected_mode(self):
        return next(mode for mode, button in self.mode_buttons.items() if button.isChecked())

    def storage_settings(self):
        if self.selected_mode() != 'erase':
            root = self.existing_root_combo.currentData()
            home = self.existing_home_combo.currentData() if self.selected_mode() == 'manual' else None
            by_path = {part['path']: part for part in self.partition_snapshot}
            return {'mode': self.selected_mode(), 'root_fs': self.existing_fs_combo.currentData(),
                    'separate_home': bool(home), 'home_fs': by_path.get(home, {}).get('fs', ''),
                    'root_gib': by_path.get(root, {}).get('size', 0) // 1024**3,
                    'compression': self.compression_check.isChecked(), 'encrypted': False}
        return {'root_fs': self.root_fs_combo.currentData(),
                'mode': 'erase',
                'separate_home': self.separate_home_check.isChecked(),
                'home_fs': self.home_fs_combo.currentData(), 'root_gib': self.root_size_spin.value(),
                'compression': self.compression_check.isChecked(),
                'encrypted': False}

    def zram_enabled(self):
        return self.zram_check.isChecked()

    def planned_partitions(self, size_bytes=None):
        settings = self.storage_settings()
        if settings['mode'] != 'erase':
            return build_existing_partitions(
                self.partition_snapshot, self.existing_root_combo.currentData(),
                self.existing_boot_combo.currentData(),
                self.existing_home_combo.currentData() if settings['mode'] == 'manual' else None,
                root_fs=self.existing_fs_combo.currentData(),
                format_home=self.format_home_check.isChecked() if settings['mode'] == 'manual' else False,
                format_boot=self.format_boot_check.isChecked() if settings['mode'] == 'manual' else False,
                uefi=self._is_uefi(), kernel_count=self.kernel_count(),
                compression=self.compression_check.isChecked())
        return build_partitions(self._size_bytes if size_bytes is None else size_bytes,
                                self._is_uefi(), self.kernel_count(),
                                **{key: value for key, value in settings.items() if key not in ('encrypted', 'mode')})

    def validate_settings(self, show_error=True):
        try:
            if self.selected_mode() != 'erase':
                path = self.disk_combo.currentText().split(' ')[0]
                if probe_partitions(path) != self.partition_snapshot:
                    raise ValueError('disk_layout_stale')
            self.planned_partitions(self._disk_size(self.disk_combo.currentText().split(' ')[0]))
            return True
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            if show_error:
                QMessageBox.warning(self, self.tr_text('disk_title'), self.tr_text(str(error)))
            return False

    def refresh_disks(self, _checked=False, *, initial=False):
        previous = self.disk_combo.currentText()
        self.disk_combo.blockSignals(True)
        self.disk_combo.clear()
        self.disk_combo.addItems(self._scan_disks())
        index = self.disk_combo.findText(previous)
        if not initial:
            self.disk_combo.setCurrentIndex(index)
        self.disk_combo.blockSignals(False)
        self._disk_changed()

    def _disk_changed(self, *_args):
        path = self.disk_combo.currentText().split(' ')[0]
        self._size_bytes = self._disk_size(path) if path else 0
        self.refresh_partitions()

    def refresh_partitions(self, *_args):
        path = self.disk_combo.currentText().split(' ')[0]
        self.format_boot_check.setChecked(False)
        self.format_home_check.setChecked(False)
        try:
            self.partition_snapshot = probe_partitions(path) if path else []
            self._partition_probe_error = None
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            self.partition_snapshot = []
            self._partition_probe_error = str(error) if isinstance(error, ValueError) else 'policy_disk_missing'
        for combo in (self.existing_root_combo, self.existing_boot_combo, self.existing_home_combo):
            combo.blockSignals(True)
            combo.clear()
        self.existing_home_combo.addItem(self.tr_text('disk_no_home'), None)
        for part in self.partition_snapshot:
            if part['mounted']:
                continue
            description = f"{part['path']} · {part['size'] / 1024**3:.1f} GiB · {part['fs'] or '-'}"
            if part['size'] >= 20 * 1024**3:
                self.existing_root_combo.addItem(description, part['path'])
            if (part['parttype'] in ESP_TYPES if self._is_uefi() else part['fs'] == 'ext4'):
                self.existing_boot_combo.addItem(description, part['path'])
            if part['size'] >= 8 * 1024**3 and part['fs'] in FILESYSTEMS:
                self.existing_home_combo.addItem(description, part['path'])
        for name, combo in (('root', self.existing_root_combo), ('boot', self.existing_boot_combo),
                            ('home', self.existing_home_combo)):
            combo.setCurrentIndex(0 if name == 'home' else -1)
            combo.blockSignals(False)
        self._root_partition_changed()

    def _root_partition_changed(self, *_args):
        root = next((part for part in self.partition_snapshot
                     if part['path'] == self.existing_root_combo.currentData()), None)
        if root:
            index = self.existing_fs_combo.findData(root['fs'])
            with QSignalBlocker(self.existing_fs_combo):
                self.existing_fs_combo.setCurrentIndex(index if index >= 0 else 0)
        self.refresh_layout()

    def open_partition_editor(self):
        disk = self.disk_combo.currentText().split(' ')[0]
        executable = shutil.which('gparted')
        if not executable or not disk:
            QMessageBox.warning(self, self.tr_text('disk_title'), self.tr_text('disk_editor_missing'))
            return
        if self.partition_editor.state() != QProcess.ProcessState.NotRunning:
            return
        program = executable if os.geteuid() == 0 else shutil.which('pkexec')
        if not program:
            QMessageBox.warning(self, self.tr_text('disk_title'), self.tr_text('disk_editor_missing'))
            return
        args = [disk] if os.geteuid() == 0 else [executable, disk]
        self.partition_editor.start(program, args)

    def refresh_layout(self, *_args):
        settings = self.storage_settings()
        erase = settings['mode'] == 'erase'
        self.warn_label.setText(self.tr_text('disk_warn' if erase else 'disk_preserve_warn'))
        self.existing_panel.setVisible(not erase)
        self.existing_home_label.setVisible(settings['mode'] == 'manual')
        self.existing_home_combo.setVisible(settings['mode'] == 'manual')
        self.format_boot_check.setVisible(settings['mode'] == 'manual')
        self.format_home_check.setVisible(settings['mode'] == 'manual')
        if not self.existing_home_combo.currentData() and self.format_home_check.isChecked():
            self.format_home_check.blockSignals(True)
            self.format_home_check.setChecked(False)
            self.format_home_check.blockSignals(False)
        self.format_home_check.setEnabled(bool(self.existing_home_combo.currentData()))
        self.editor_btn.setVisible(settings['mode'] == 'manual')
        for widget in (self.root_fs_combo, self.separate_home_check, self.root_size_spin,
                       self.home_fs_combo):
            self.form.setRowVisible(widget, erase)
        separate = settings['separate_home']
        if erase:
            self.form.setRowVisible(self.root_size_spin, separate)
            self.form.setRowVisible(self.home_fs_combo, separate)
        btrfs = settings['root_fs'] == 'btrfs' or (separate and settings['home_fs'] == 'btrfs')
        self.compression_check.setEnabled(btrfs)
        maximum = max(20, (self._size_bytes // 1024**2 - max(1024, 512*self.kernel_count()) - 2) // 1024 - 8)
        self.root_size_spin.blockSignals(True)
        self.root_size_spin.setMaximum(maximum if separate else 1024 * 1024)
        self.root_size_spin.blockSignals(False)
        self.partition_tree.clear()
        try:
            if not erase and self._partition_probe_error:
                raise ValueError(self._partition_probe_error)
            partitions = self.planned_partitions()
            disk = self.disk_combo.currentText().split(' ')[0]
            selected_paths = {part.get('dev_path') for part in partitions if part.get('dev_path')}
            untouched = [part for part in self.partition_snapshot if part['path'] not in selected_paths]
            self.untouched_label.setVisible(not erase and bool(untouched))
            self.untouched_label.setText(self.tr_text('disk_untouched').format(
                partitions=', '.join(part['path'] for part in untouched)))
            for number, part in enumerate(partitions, 1):
                item = QTreeWidgetItem(self.partition_tree, [part.get('dev_path') or partition_device(disk, number),
                    part['mountpoint'] or '/', part['fs_type'],
                    f"{part['size']['value'] / (1024 if part['size']['unit'] == 'MiB' else
                        1024**3 // part['size']['sector_size']['value']):.1f} GiB",
                    self.tr_text('disk_action_keep' if part['status'] == 'existing' else
                                 'disk_action_create' if part['status'] == 'create' else 'disk_action_format')])
                for subvolume in part['btrfs']:
                    QTreeWidgetItem(item, [subvolume['name'], subvolume['mountpoint'], 'Btrfs', '-'])
                item.setExpanded(True)
            self.partition_tree.resizeColumnToContents(0)
            self.partition_tree.resizeColumnToContents(1)
            row_count = len(partitions) + sum(len(part['btrfs']) for part in partitions)
            self.partition_tree.setFixedHeight(max(140, 40 + row_count * 27))
            self.status_label.setText(self.tr_text('disk_layout_ready' if erase else 'disk_preserve_ready'))
            self.next_btn.setEnabled(True)
        except ValueError as error:
            self.untouched_label.hide()
            self.status_label.setText(self.tr_text(str(error)))
            self.next_btn.setEnabled(False)

    def retranslate(self):
        self.existing_root_combo.setPlaceholderText(self.tr_text('disk_choose_partition'))
        self.existing_boot_combo.setPlaceholderText(self.tr_text('disk_choose_partition'))
        for mode, button in self.mode_buttons.items():
            button.setText(self.tr_text('disk_mode_' + mode))
            self.mode_notes[mode].setText(self.tr_text('disk_mode_' + mode + '_note'))
        for widget, key in ((self.title_label, 'disk_title'), (self.warn_label, 'disk_warn'),
            (self.disk_select_label, 'disk_select'), (self.refresh_btn, 'disk_refresh'),
            (self.existing_root_label, 'disk_existing_root'),
            (self.existing_boot_label, 'disk_existing_boot'),
            (self.existing_home_label, 'disk_existing_home'),
            (self.existing_fs_label, 'disk_root_fs'),
            (self.format_boot_check, 'disk_format_boot'),
            (self.format_home_check, 'disk_format_home'),
            (self.editor_btn, 'disk_open_editor'),
            (self.root_fs_label, 'disk_root_fs'), (self.separate_home_check, 'disk_separate_home'),
            (self.root_size_label, 'disk_root_size'), (self.home_fs_label, 'disk_home_fs'),
            (self.compression_check, 'disk_compression'), (self.zram_check, 'zram_option'),
            (self.zram_note, 'zram_disk_note'),
            (self.filesystem_note, 'disk_filesystem_note'),
            (self.layout_title, 'disk_layout_preview'),
            (self.back_btn, 'back'), (self.next_btn, 'next')):
            widget.setText(self.tr_text(key))
        for combo in (self.root_fs_combo, self.home_fs_combo):
            for index in range(combo.count()):
                filesystem = combo.itemData(index)
                if filesystem in OTHER_FORMATS:
                    combo.setItemData(index, self.tr_text('disk_format_role_' + filesystem), Qt.ItemDataRole.ToolTipRole)
        self.partition_tree.setHeaderLabels([self.tr_text(key) for key in
            ('disk_column_device', 'disk_column_mount', 'disk_column_fs', 'disk_column_size',
             'disk_column_action')])
        self.refresh_layout()
