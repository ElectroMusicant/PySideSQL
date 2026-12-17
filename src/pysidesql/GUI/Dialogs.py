from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMessageBox, QWidget, QDialog,
    QDialogButtonBox, QFormLayout, QLabel,
    QLineEdit, QVBoxLayout,
)
from ..constants import *

TEXT = f"""
### {MAIN_APP_NAME}
version: {VERSION}

Simple educational Python Qt project, created for learning
PostgreSQL database server communication using desktop interface.
"""

class AboutApp(QMessageBox):
    def __init__(self, /, parent:QWidget|None=None, **kwargs):
        super().__init__(parent, **kwargs)

        self.setWindowTitle("About "+MAIN_WINDOW_TITLE)
        self.setText(TEXT)

class ConnectionDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Database Connection")
        self.setMinimumWidth(360)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        # --- host ---
        self.host_edit = QLineEdit()
        self.host_edit.setPlaceholderText("localhost")
        form.addRow(QLabel("Host:"), self.host_edit)

        # --- port ---
        self.port_edit = QLineEdit()
        self.port_edit.setPlaceholderText("5432")
        self.port_edit.setInputMask("99999")   # 1–5 digits
        form.addRow(QLabel("Port:"), self.port_edit)

        # --- login ---
        self.login_edit = QLineEdit()
        self.login_edit.setPlaceholderText("postgres")
        form.addRow(QLabel("Login:"), self.login_edit)

        # --- password ---
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow(QLabel("Password:"), self.password_edit)

        # --- database (optional) ---
        self.database_edit = QLineEdit()
        form.addRow(QLabel("Database (optional):"), self.database_edit)

        layout.addLayout(form)

        # --- OK / Cancel ---
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        # Disable OK until required fields are filled
        self.host_edit.textChanged.connect(self._update_ok_button)
        self.port_edit.textChanged.connect(self._update_ok_button)
        self.login_edit.textChanged.connect(self._update_ok_button)
        self.database_edit.textChanged.connect(self._update_ok_button)
        self.password_edit.textChanged.connect(self._update_ok_button)
        self._ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self._update_ok_button()

        # Focus the first field
        self.host_edit.setFocus()

    def _update_ok_button(self):
        """OK enabled when host, port, and login are non-empty."""
        valid = bool(self.password_edit.text())
        self._ok_button.setEnabled(valid)

    # --- convenience accessors ---

    def dsn(self) -> str:
        """Build a PostgreSQL DSN from the current field values."""
        host = self.host_edit.text().strip() or "localhost"
        port = self.port_edit.text().strip() or "5432"
        user = self.login_edit.text().strip() or "postgres"
        password = self.password_edit.text()
        database = self.database_edit.text().strip()

        # URL-encode user/password to handle special characters
        from urllib.parse import quote
        auth = quote(user, safe="")
        if password:
            auth += ":" + quote(password, safe="")
        dsn = f"postgresql://{auth}@{host}:{port}"
        if database:
            dsn += "/" + quote(database, safe="")
        return dsn

    def values(self) -> dict:
        """Return field values as a dict."""
        return {
            "host": self.host_edit.text().strip() or "localhost",
            "port": int(self.port_edit.text().strip() or "5432"),
            "login": self.login_edit.text().strip() or "postgres",
            "password": self.password_edit.text(),
            "database": self.database_edit.text().strip(),
        }

class RowEditDialog(QDialog):
    """Edit one row of a table.

    columns: column names to show as fields
    values:  optional dict pre-filling the fields (for UPDATE)
    title:   window title
    """

    def __init__(
        self,
        columns: list[str],
        values: dict | None = None,
        title: str = "Edit row",
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(360)
        self._edits: dict[str, QLineEdit] = {}

        layout = QVBoxLayout(self)
        form = QFormLayout()
        for col in columns:
            edit = QLineEdit()
            if values and col in values and values[col] is not None:
                edit.setText(str(values[col]))
            self._edits[col] = edit
            form.addRow(QLabel(f"{col}:"), edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> dict[str, str]:
        return {col: edit.text() for col, edit in self._edits.items()}
