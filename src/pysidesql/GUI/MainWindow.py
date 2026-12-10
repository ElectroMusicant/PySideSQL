from cmath import rect
from PySide6.QtCore import Slot, Qt
from PySide6.QtGui import (
    QResizeEvent,
    QColor,
    QFont,
    QMouseEvent
)
from PySide6.QtWidgets import QMainWindow, QWidget, QSizePolicy, QLabel, QMenu

from .Menus import FileMenu, ViewMenu, EditMenu, HelpMenu
from ..constants import *

class MainWindow(QMainWindow):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.setWindowTitle(MAIN_WINDOW_TITLE)
        menu = self.menuBar()

        self._central_widget = QLabel(scaledContents=True, wordWrap=False,
                    alignment=Qt.AlignmentFlag.AlignCenter)
        self._central_widget.setSizePolicy(
                    QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum
                )
        menu.setSizePolicy(
                    QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum
        )

        self._file_menu = FileMenu("&File")
        self._file_menu.exit_action.triggered.connect(self.close)
        self._file_menu.clear_action.triggered.connect(
            self.clear_label
        )
        self._file_menu.text_action.triggered.connect(
            self.set_label
        )

        self._view_menu = ViewMenu("&View")
        self._view_menu.colors_submenu.colorName.connect(
            self.set_label_color
        )

        self._view_menu.defaults.triggered.connect(
            self.set_label_color_default
        )

        self._options_menu = QMenu("O&ptions")

        self._edit_menu = EditMenu("&Edit", self._options_menu)
        self._edit_menu.lock_text_change.toggled.connect(
            self.lock_text_actions
        )
        self._help_menu = HelpMenu("&Help")

        self.set_label()
        self.set_label_color_default()
        self.setCentralWidget(self._central_widget)

        menu.addMenu(self._file_menu)
        menu.addMenu(self._edit_menu)
        menu.addMenu(self._view_menu)
        menu.addMenu(self._options_menu)
        menu.addMenu(self._help_menu)

    def mouseReleaseEvent(self, event:QMouseEvent):
        if event.button()==Qt.MouseButton.RightButton:
            self._file_menu.move(event.globalPos())
            self._file_menu.show()

    @Slot(bool)
    def lock_text_actions(self, val:bool):
        self._file_menu.text_action.setDisabled(val)
        self._file_menu.clear_action.setDisabled(val)
        self._view_menu.setDisabled(val)

    @Slot()
    def clear_label(self):
        self._central_widget.setText("")

    @Slot()
    def set_label_color_default(self):
        self._central_widget.setStyleSheet("font-size: 30pt; margin: 25px")

    @Slot()
    def set_label(self):
        self._central_widget.setText("Central widget")

    @Slot(str)
    def set_label_color(self, name:str):
        self._central_widget.setStyleSheet(f"font-size: 30pt; margin: 25px; color: '{name}'")
