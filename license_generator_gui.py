from __future__ import annotations

import os
import re
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from license.crypto import generate_license_for_hwid
from license.hwid import generate_hwid


def _normalize_hwid(value: str) -> str:
    return re.sub(r"[^A-Fa-f0-9]", "", str(value or "")).upper()


class LicenseGeneratorWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Gerador de Licenca - Appex Optimizer")
        self.setMinimumSize(760, 420)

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
        card.setObjectName("GeneratorCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(22, 20, 22, 20)
        card_layout.setSpacing(14)

        top_row = QHBoxLayout()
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
        title_col.setSpacing(2)

        title = QLabel("Gerador de Licenca Offline")
        title.setObjectName("Title")
        title.setFont(QFont("Segoe UI Semibold", 18, QFont.Weight.Bold))
        title_col.addWidget(title)

        subtitle = QLabel("Gere a chave a partir de um HWID SHA-256 (64 hex)")
        subtitle.setObjectName("SubtitleHint")
        subtitle.setFont(QFont("Segoe UI", 10))
        title_col.addWidget(subtitle)

        top_row.addLayout(title_col, 1)
        card_layout.addLayout(top_row)

        divider = QFrame()
        divider.setObjectName("Divider")
        divider.setFixedHeight(1)
        card_layout.addWidget(divider)

        hwid_label = QLabel("HWID (SHA-256):")
        hwid_label.setObjectName("FieldLabel")
        hwid_label.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        card_layout.addWidget(hwid_label)

        self._hwid_input = QLineEdit()
        self._hwid_input.setObjectName("hwidBox")
        self._hwid_input.setPlaceholderText("Cole aqui o HWID com 64 caracteres hex")
        self._hwid_input.textChanged.connect(self._on_hwid_changed)
        self._hwid_input.returnPressed.connect(self._generate_license)
        card_layout.addWidget(self._hwid_input)

        hwid_actions = QHBoxLayout()
        btn_auto_hwid = QPushButton("Usar HWID Local")
        btn_auto_hwid.setObjectName("SecondaryButton")
        btn_auto_hwid.clicked.connect(self._fill_local_hwid)
        hwid_actions.addWidget(btn_auto_hwid)

        btn_copy_hwid = QPushButton("Copiar HWID")
        btn_copy_hwid.setObjectName("SecondaryButton")
        btn_copy_hwid.clicked.connect(self._copy_hwid)
        hwid_actions.addWidget(btn_copy_hwid)
        hwid_actions.addStretch(1)
        card_layout.addLayout(hwid_actions)

        license_label = QLabel("Licenca gerada:")
        license_label.setObjectName("FieldLabel")
        license_label.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        card_layout.addWidget(license_label)

        self._license_output = QLineEdit()
        self._license_output.setObjectName("licenseBox")
        self._license_output.setReadOnly(True)
        self._license_output.setPlaceholderText("XXXXX-XXXXX-XXXXX-XXXXX-XXXXX")
        self._license_output.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
        card_layout.addWidget(self._license_output)

        bottom_actions = QHBoxLayout()

        btn_copy_license = QPushButton("Copiar Licenca")
        btn_copy_license.setObjectName("SecondaryButton")
        btn_copy_license.clicked.connect(self._copy_license)
        bottom_actions.addWidget(btn_copy_license)

        bottom_actions.addStretch(1)

        btn_generate = QPushButton("Gerar Licenca")
        btn_generate.setObjectName("PrimaryButton")
        btn_generate.clicked.connect(self._generate_license)
        bottom_actions.addWidget(btn_generate)

        card_layout.addLayout(bottom_actions)

        self._status = QLabel("Pronto para gerar.")
        self._status.setObjectName("InfoLabel")
        card_layout.addWidget(self._status)

        root.addWidget(card)

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QWidget {
                background-color: #09090b;
                color: #f2f4f8;
            }
            QFrame#GeneratorCard {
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
                min-width: 140px;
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
        local_base = os.path.dirname(os.path.abspath(__file__))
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

    def _on_hwid_changed(self, text: str) -> None:
        normalized = _normalize_hwid(text)
        if normalized != text:
            cursor = self._hwid_input.cursorPosition()
            self._hwid_input.blockSignals(True)
            self._hwid_input.setText(normalized)
            self._hwid_input.setCursorPosition(min(cursor, len(normalized)))
            self._hwid_input.blockSignals(False)
        self._status.setText(f"HWID: {len(normalized)}/64")

    def _fill_local_hwid(self) -> None:
        hwid = generate_hwid()
        self._hwid_input.setText(hwid)
        self._status.setText("HWID local carregado.")

    def _copy_hwid(self) -> None:
        value = self._hwid_input.text().strip()
        if not value:
            self._status.setText("Nada para copiar no HWID.")
            return
        QApplication.clipboard().setText(value)
        self._status.setText("HWID copiado.")

    def _copy_license(self) -> None:
        value = self._license_output.text().strip()
        if not value:
            self._status.setText("Nenhuma licenca gerada ainda.")
            return
        QApplication.clipboard().setText(value)
        self._status.setText("Licenca copiada.")

    def _generate_license(self) -> None:
        hwid = _normalize_hwid(self._hwid_input.text())
        if len(hwid) != 64:
            QMessageBox.warning(
                self,
                "HWID invalido",
                "Informe um HWID SHA-256 com exatamente 64 caracteres hex.",
            )
            self._status.setText("HWID invalido.")
            return

        try:
            key = generate_license_for_hwid(hwid)
        except Exception as exc:
            QMessageBox.critical(self, "Erro", f"Falha ao gerar licenca: {exc}")
            self._status.setText("Erro ao gerar licenca.")
            return

        self._license_output.setText(key)
        self._status.setText("Licenca gerada com sucesso.")


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    window = LicenseGeneratorWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())