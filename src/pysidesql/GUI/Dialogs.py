from PySide6.QtWidgets import QMessageBox, QWidget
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
