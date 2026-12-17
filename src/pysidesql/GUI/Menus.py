from .Dialogs import AboutApp
from PySide6.QtCore import Qt, QKeyCombination, QObject, Signal, Slot, QEvent
from PySide6.QtWidgets import QMenu, QWidget, QMessageBox
from ..constants import *

class FileMenu(QMenu):
    def __init__(self, title:str, /, **kwargs):
        super().__init__(title, **kwargs)

        self.exit_action = self.addAction("Exit")
        self.exit_action.setShortcut(QKeyCombination(Qt.Modifier.ALT|Qt.Key.Key_F4))

class HelpMenu(QMenu):
    def __init__(self, title:str, /, **kwargs):
        super().__init__(title, **kwargs)
        self._about_dialog = AboutApp(textFormat=Qt.TextFormat.MarkdownText)

        self._app_desc_action = self.addAction("&About app")
        self._qt_desc_action = self.addAction("About &Qt")

        self._app_desc_action.triggered.connect(
            lambda: self._about_dialog.exec()
        )
        self._qt_desc_action.triggered.connect(
            lambda: QMessageBox.aboutQt(None)
        )

class ConnectionMenu(QMenu):
    def __init__(self, title:str, /, **kwargs):
        super().__init__(title, **kwargs)

        self._create_action = self.addAction("&Create connection")
        self._close_action = self.addAction("C&lose connection")
        self._close_action.setEnabled(False)
