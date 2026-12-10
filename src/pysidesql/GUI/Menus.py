from .Dialogs import AboutApp
from PySide6.QtCore import Qt, QKeyCombination, QObject, Signal, Slot, QEvent
from PySide6.QtGui import QAction, QActionGroup, QPixmap
from PySide6.QtWidgets import QMenu, QMenuBar, QWidget, QMessageBox
from ..constants import *

class FileMenu(QMenu):
    def __init__(self, title:str, /, **kwargs):
        super().__init__(title, **kwargs)

        self.text_action = self.addAction("Say text")
        self.clear_action = self.addAction("Clear text")
        self.addSeparator()
        self.exit_action = self.addAction("Exit")
        self.exit_action.setShortcut(QKeyCombination(Qt.Modifier.ALT|Qt.Key.Key_F4))

class EditMenu(QMenu):
    def __init__(self, title:str, target:QMenu, /, **kwargs):
        super().__init__(title, **kwargs)
        self._target = target

        t_title = target.title().replace("&", '')
        length = len(target.actions())
        self._add_action = self.addAction(f"Push action into '{t_title}'")
        self._rename_action = self.addAction(f"Rename first action in '{t_title}'")
        self._rename_action.setEnabled(length>0)
        self._pop_action = self.addAction(f"Pop action from '{t_title}'")
        self._pop_action.setEnabled(length>0)

        self.lock_text_change = self.addAction("Lock text actions")
        self.lock_text_change.setCheckable(True)

        self.addActions(
            (self._add_action, self._rename_action, self._pop_action)
        )

        self.addSeparator()

        self.addAction(self.lock_text_change)

        self._add_action.triggered.connect(self.add)
        self._rename_action.triggered.connect(self.rename)
        self._pop_action.triggered.connect(self.remove)

    @Slot()
    def add(self):
        self._target.addAction("New action")
        self._target.update()
        self._update_actions()

    @Slot()
    def rename(self):
        self._target.actions()[0].setText("Renamed Action")

    @Slot()
    def remove(self):
        self._target.removeAction(self._target.actions()[-1])
        self._target.update()
        self._update_actions()

    @Slot()
    def _update_actions(self):
        length = len(self._target.actions())
        self._rename_action.setEnabled(length>0)
        self._pop_action.setEnabled(length>0)

class ViewMenu(QMenu):
    def __init__(self, title:str, /, **kwargs):
        super().__init__(title, **kwargs)

        self.colors_submenu = ColorsMenu("Text color")
        self.addMenu(self.colors_submenu)
        self.addSeparator()
        self.defaults = self.addAction("&Default color")

class ColorAction(QAction):
    def __init__(self, color_name: str, /, parent: QObject | None = None, **kwargs):
        super().__init__(color_name, parent, **kwargs)

        self.color = color_name.replace("&", '').lower()

        pixmap = QPixmap(32, 32)
        pixmap.fill(self.color)
        self.setIcon(pixmap)
        self.setIconVisibleInMenu(True)

class ColorsMenu(QMenu):
    colorName = Signal(str)

    COLORS = ("Red", "Orange", "Yellow", "Green", "Cyan", "Blue", "Magenta", "Black", "White")

    def __init__(self, title:str, /, **kwargs):
        super().__init__(title, **kwargs)

        self._group = QActionGroup(self)
        for name in self.COLORS:
            action = ColorAction("&"+name)
            self._group.addAction(action)
            self.addAction(action)

        self._group.triggered.connect(self.emit_color)

    @Slot(ColorAction)
    def emit_color(self, action:ColorAction):
        self.colorName.emit(action.color)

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
