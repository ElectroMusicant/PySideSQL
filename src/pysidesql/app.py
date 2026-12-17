from PySide6.QtWidgets import QApplication
from typing import Sequence
import asyncio
import sys

from .constants import *

__all__ = ("create_qt_app", "EventLoop")

def create_qt_app(args:Sequence[str]) -> QApplication:
    app = QApplication(args)
    app.setApplicationName(MAIN_APP_NAME)

    return app
