from PySide6.QtWidgets import QApplication
from typing import Sequence
import sys

from .constants import *

def create_qt_app(args:Sequence[str]) -> QApplication:
    app = QApplication(args)
    app.setApplicationName(MAIN_APP_NAME)

    return app
