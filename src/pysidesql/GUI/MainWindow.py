from PySide6.QtCore import Slot, Qt, Signal
from PySide6.QtGui import (
    QResizeEvent,
    QCloseEvent,
    QColor,
    QFont,
    QMouseEvent
)
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QSizePolicy,
    QTableWidget,
    QMenu,
    QFrame,
    QHeaderView,
    QListWidget,
    QVBoxLayout,
    QDockWidget,
    QAbstractItemView,
    QTableWidgetItem, QListWidgetItem
)
from qasync import asyncClose

from .Dialogs import ConnectionDialog
from .. import Connection
from .Menus import FileMenu, HelpMenu, ConnectionMenu
from ..constants import *
import asyncio

class PgTableList(QListWidget):
    def __init__(self):
        super().__init__()

        self.itemDoubleClicked.connect(
            self._request_data
        )

    @Slot(QListWidgetItem)
    def _request_data(self, table_name:QListWidgetItem):
        asyncio.ensure_future(Connection.fetch_data(table_name.text()))

    @Slot(tuple)
    def load_schema(self, seq:tuple):
        self.clear()
        for name in seq:
            self.addItem(name)
        self.setEnabled(True)

class MainWindow(QMainWindow):
    connection_ready = Signal()
    connection_closed = Signal()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.setWindowTitle(MAIN_WINDOW_TITLE)
        menu = self.menuBar()

        menu.setSizePolicy(
                    QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum
        )

        self._connect_dialog = ConnectionDialog(self)
        self._connect_dialog.accepted.connect(
            self._fetch_init_connection
        )

        # Data view
        self._central_widget = TableDataWidget()
        self._central_widget.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred
        )

        Connection.query_events.select_result.connect(
            self._central_widget.set_data
        )

        self.table_list = PgTableList()
        self.table_list.setAlternatingRowColors(True)
        self.table_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.table_list.setEnabled(False)

        self.dock = QDockWidget("Schema Browser", self)
        self.dock.setWidget(self.table_list)
        self.dock.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )
        self.dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.dock)
        # Sensible default width; user can drag the dock border to resize
        self.dock.setMinimumWidth(100)
        self._file_menu = FileMenu("&File")
        self._file_menu.exit_action.triggered.connect(self.close)

        self._connection_menu = ConnectionMenu("&Connection")
        self._connection_menu._create_action.triggered.connect(
            self._connect_dialog.show
        )

        self._connection_menu._close_action.triggered.connect(
            lambda: asyncio.ensure_future(Connection.close_pool())
        )

        self.connection_ready.connect(
            lambda: self._connection_menu._close_action.setEnabled(True)
        )
        self.connection_closed.connect(self._clear)

        self._help_menu = HelpMenu("&Help")

        menu.addMenu(self._file_menu)
        menu.addMenu(self._connection_menu)
        menu.addMenu(self._help_menu)

        self.setCentralWidget(self._central_widget)

    @Slot()
    def _clear(self):
        self.table_list.clear()
        self._central_widget.clear_data()
        self._connection_menu._close_action.setEnabled(False)

    @Slot()
    def _fetch_init_connection(self):
        data = Connection.AuthData(**self._connect_dialog.values())
        asyncio.ensure_future(Connection.init_pool(data))

    @asyncClose
    async def closeEvent(self, event:QCloseEvent):
        await Connection.close_pool()
        event.accept()

class TableDataWidget(QTableWidget):
    """QTableWidget subclass for displaying Postgre table data."""

    def __init__(self, parent=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.horizontalHeader().setDefaultSectionSize(120)

    def set_data(self, rows, columns=None):
        """
        Populate the table.

        rows: tuple[asyncpg.Record] or tuple[dict]
        columns: optional tuple[str]; if None, taken from the first row's keys.
        """
        self.setSortingEnabled(False)   # disable during bulk insert
        self.clear()

        if not rows:
            self.setRowCount(0)
            self.setColumnCount(0)
            return

        # asyncpg.Record behaves like a dict; dict() normalizes both
        first = dict(rows[0])
        cols = list(columns) if columns else list(first.keys())

        self.setColumnCount(len(cols))
        self.setHorizontalHeaderLabels([str(c) for c in cols])
        self.setRowCount(len(rows))

        for r, row in enumerate(rows):
            d = dict(row) if not isinstance(row, dict) else row
            for c, col in enumerate(cols):
                value = d.get(col)
                self.setItem(r, c, self._make_item(value))

        self.resizeColumnsToContents()

    @staticmethod
    def _make_item(value):
        if value is None:
            item = QTableWidgetItem("NULL")
            item.setForeground(Qt.GlobalColor.gray)
            item.setData(Qt.ItemDataRole.UserRole, None)
        else:
            item = QTableWidgetItem(str(value))
            item.setData(Qt.ItemDataRole.UserRole, value)
        return item

    def clear_data(self):
        self.clear()
        self.setRowCount(0)
        self.setColumnCount(0)
