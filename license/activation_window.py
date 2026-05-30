"""Activation dialog shown when no valid license is available."""

from __future__ import annotations

import os
import re
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QPixmap, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .validator import activate_license, get_current_hwid
from .hwid import export_hardware_info
from PySide6.QtWidgets import QTextEdit


class ActivationWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ativacao do Appex Optimizer")
        self.setModal(True)
        self.setMinimumSize(720, 430)

        self._hwid = get_current_hwid()
        self._logo_path = self._find_logo_path()
        if self._logo_path:
            self.setWindowIcon(QIcon(self._logo_path))

        self._build_ui()
        self._apply_styles()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(14)

        card = QFrame()
        card.setObjectName("ActivationCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(22, 20, 22, 20)
        card_layout.setSpacing(14)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(12)

        logo_label = QLabel()
        logo_label.setObjectName("LogoLabel")
        if self._logo_path:
            pix = QPixmap(self._logo_path)
            if not pix.isNull():
                logo_label.setPixmap(
                    pix.scaled(
                        58,
                        58,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
        top_row.addWidget(logo_label, 0, Qt.AlignmentFlag.AlignTop)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(2)

        title = QLabel("Ativacao do Appex Optimizer")
        title.setObjectName("Title")
        title.setFont(QFont("Segoe UI Semibold", 18, QFont.Weight.Bold))
        title_col.addWidget(title)

        subtitle_hint = QLabel("Licenciamento offline protegido por HWID unico")
        subtitle_hint.setObjectName("SubtitleHint")
        subtitle_hint.setFont(QFont("Segoe UI", 10))
        title_col.addWidget(subtitle_hint)

        top_row.addLayout(title_col, 1)
        card_layout.addLayout(top_row)

        divider = QFrame()
        divider.setObjectName("Divider")
        divider.setFixedHeight(1)
        card_layout.addWidget(divider)

        subtitle = QLabel("HWID deste computador:")
        subtitle.setObjectName("FieldLabel")
        subtitle.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        card_layout.addWidget(subtitle)

        hwid_box = QLineEdit(self._hwid)
        hwid_box.setReadOnly(True)
        hwid_box.setObjectName("hwidBox")
        hwid_box.setCursorPosition(0)
        self._hwid_box = hwid_box
        card_layout.addWidget(hwid_box)

        copy_row = QHBoxLayout()
        copy_row.addStretch(1)
        btn_copy = QPushButton("Copiar HWID")
        btn_copy.setObjectName("SecondaryButton")
        btn_copy.clicked.connect(self._copy_hwid)
        self._btn_copy = btn_copy
        copy_row.addWidget(btn_copy)
        btn_support = QPushButton("Suporte")
        btn_support.setObjectName("SecondaryButton")
        btn_support.clicked.connect(self._open_support_window)
        self._btn_support = btn_support
        copy_row.addWidget(btn_support)
        card_layout.addLayout(copy_row)

        lbl_license = QLabel("Digite sua licenca:")
        lbl_license.setObjectName("FieldLabel")
        lbl_license.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        card_layout.addWidget(lbl_license)

        license_input = QLineEdit()
        license_input.setPlaceholderText("XXXX-XXXX-XXXX-XXXX-XXXX")
        license_input.setMaxLength(24)
        license_input.setObjectName("licenseBox")
        license_input.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
        license_input.textChanged.connect(self._format_license_input)
        license_input.returnPressed.connect(self._activate)
        self._license_input = license_input
        card_layout.addWidget(license_input)

        info = QLabel("A licenca e vinculada exclusivamente a este computador.")
        info.setObjectName("InfoLabel")
        info.setWordWrap(True)
        info.setFont(QFont("Segoe UI", 9))
        card_layout.addWidget(info)

        action_row = QHBoxLayout()
        action_row.addStretch(1)

        btn_activate = QPushButton("Ativar")
        btn_activate.setObjectName("PrimaryButton")
        btn_activate.clicked.connect(self._activate)
        self._btn_activate = btn_activate
        action_row.addWidget(btn_activate)

        card_layout.addLayout(action_row)

        root.addWidget(card)

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QDialog {
                background-color: #09090b;
                color: #f2f4f8;
            }
            QFrame#ActivationCard {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #141419, stop:1 #0d0d12);
                border: 1px solid #4f1a23;
                border-radius: 14px;
            }
            QLabel#Title {
                color: #ffffff;
                background: transparent;
            }
            QLabel#SubtitleHint {
                color: #ff6c7f;
                background: transparent;
            }
            QLabel#FieldLabel {
                color: #f2f2f4;
                background: transparent;
            }
            QLabel#InfoLabel {
                color: #b9b9c0;
                background: transparent;
            }
            QLabel#LogoLabel {
                background: transparent;
                min-width: 58px;
                min-height: 58px;
            }
            QFrame#Divider {
                background-color: #5b1f2b;
                border: none;
            }
            QLabel {
                color: #f2f4f8;
                background: transparent;
            }
            QLineEdit {
                background-color: #0f1015;
                color: #f2f4f8;
                border: 1px solid #3e3e48;
                border-radius: 8px;
                padding: 10px 12px;
                selection-background-color: #8f1021;
            }
            QLineEdit:focus {
                border: 1px solid #ff1f2f;
            }
            QLineEdit#hwidBox {
                font-family: Consolas;
                font-size: 11px;
                color: #ecf3ff;
            }
            QLineEdit#licenseBox {
                letter-spacing: 1px;
            }
            QPushButton {
                background-color: #272a34;
                color: #ffffff;
                border: 1px solid #484d5f;
                border-radius: 8px;
                padding: 10px 16px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: #353a49;
            }
            QPushButton:pressed {
                background-color: #1c1f27;
            }
            QPushButton#PrimaryButton {
                background-color: #8f1021;
                border: 1px solid #ff5163;
                min-width: 120px;
            }
            QPushButton#PrimaryButton:hover {
                background-color: #b9152d;
            }
            QPushButton#SecondaryButton {
                background-color: #2b2f3b;
                border: 1px solid #565d73;
            }
            """
        )

    def _find_logo_path(self) -> str:
        app_base = os.path.dirname(os.path.abspath(sys.argv[0]))
        local_base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        bundle_base = getattr(sys, "_MEIPASS", None)

        candidates = [
            os.path.join("assets", "apex_optimize_logo_transparent.png"),
            os.path.join("assets", "apex_optimize_logo.png"),
            os.path.join("assets", "logo_opções.png"),
            os.path.join("assets", "apex_optimize_logo.ico"),
            "apex_optimize_logo_transparent.png",
            "apex_optimize_logo.png",
            "apex_optimize_logo.ico",
        ]

        roots = [app_base, local_base]
        if bundle_base:
            roots.append(bundle_base)

        for root in roots:
            for rel in candidates:
                candidate = os.path.join(root, rel)
                if os.path.isfile(candidate):
                    return candidate
        return ""

    def _format_license_input(self, text: str) -> None:
        raw = re.sub(r"[^A-Za-z0-9]", "", text or "").upper()[:20]
        grouped = "-".join(raw[i : i + 4] for i in range(0, len(raw), 4))
        if grouped == text:
            return
        cursor = self._license_input.cursorPosition()
        self._license_input.blockSignals(True)
        self._license_input.setText(grouped)
        self._license_input.blockSignals(False)
        self._license_input.setCursorPosition(min(cursor + 1, len(grouped)))

    def _copy_hwid(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self._hwid)
        QMessageBox.information(self, "HWID", "HWID copiado para a area de transferencia.")

    def _activate(self) -> None:
        typed = self._license_input.text().strip().upper()
        success, message = activate_license(typed)
        if success:
            QMessageBox.information(self, "Ativacao", message)
            self.accept()
        else:
            QMessageBox.warning(self, "Ativacao", message)

    def _open_support_window(self) -> None:
        info = export_hardware_info()
        dlg = QDialog(self)
        dlg.setWindowTitle("Suporte - Informacoes de Hardware")
        dlg.setModal(True)
        layout = QVBoxLayout(dlg)

        text = QTextEdit()
        text.setReadOnly(True)
        lines = [
            f"MachineGuid: {info.get('machine_guid','')}",
            f"Motherboard UUID: {info.get('motherboard_uuid','')}",
            f"ProcessorId: {info.get('processor_id','')}",
            f"Identificadores validos: {info.get('valid_count',0)}",
        ]
        text.setPlainText("\n".join(lines))
        layout.addWidget(text)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_copy = QPushButton("Copiar para area de transferencia")
        btn_copy.setObjectName("SecondaryButton")
        def _copy():
            QApplication.clipboard().setText(text.toPlainText())
            QMessageBox.information(dlg, "Copiado", "Informacoes copiadas para a area de transferencia.")
        btn_copy.clicked.connect(_copy)
        btn_row.addWidget(btn_copy)

        btn_close = QPushButton("Fechar")
        btn_close.setObjectName("PrimaryButton")
        btn_close.clicked.connect(dlg.accept)
        btn_row.addWidget(btn_close)

        layout.addLayout(btn_row)
        dlg.resize(640, 300)
        dlg.exec()
