from PySide6.QtCore import Slot, Qt, Signal
from PySide6.QtGui import (
    QResizeEvent,
    QCloseEvent,
    QColor,
    QFont,
    QMouseEvent
)
from PySide6.QtWidgets import (
        QMainWindow, QTableWidget, QTableWidgetItem, QHeaderView,
        QAbstractItemView, QListWidget, QListWidgetItem, QDockWidget,
        QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QDialog,
        QMessageBox, QSizePolicy
)
from qasync import asyncClose

from .Dialogs import ConnectionDialog, RowEditDialog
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

        Connection.query_events.insert_success.connect(self._on_db_change)
        Connection.query_events.update_success.connect(self._on_db_change)
        self._central_widget.request_insert.connect(self._on_insert_request)
        self._central_widget.request_update.connect(self._on_update_request)
        self._central_widget.request_refresh.connect(self._on_refresh_request)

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

    @Slot(str, dict)
    def _on_insert_request(self, table_name: str, data: dict):
        asyncio.ensure_future(Connection.insert_row(table_name, data))

    @Slot(str, dict, dict)
    def _on_update_request(self, table_name: str, data: dict, where: dict):
        asyncio.ensure_future(Connection.update_row(table_name, data, where))

    @Slot(str)
    def _on_refresh_request(self, table_name: str):
        asyncio.ensure_future(Connection.fetch_data(table_name))

    @Slot(str)
    def _on_db_change(self, table_name: str):
        """Called after INSERT/UPDATE succeeds — reload the table."""
        asyncio.ensure_future(Connection.fetch_data(table_name))

    @asyncClose
    async def closeEvent(self, event:QCloseEvent):
        await Connection.close_pool()
        event.accept()

class TableDataWidget(QWidget):
    """Table editor: grid + control buttons for INSERT/UPDATE/refresh."""

    request_insert = Signal(str, dict)         # table_name, data
    request_update = Signal(str, dict, dict)   # table_name, set_values, where
    request_refresh = Signal(str)              # table_name

    def __init__(self, parent=None):
        super().__init__(parent)
        self._table_name: str | None = None
        self._pk_columns: list[str] = []
        self._original_rows: list[dict] = []
        self._columns: list[str] = []

        self._grid = QTableWidget()
        self._grid.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._grid.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._grid.setAlternatingRowColors(True)
        self._grid.verticalHeader().setVisible(False)
        self._grid.setSortingEnabled(False)   # disabled: editor must not reorder rows

        layout = QVBoxLayout(self)
        layout.addWidget(self._grid, stretch=1)

        bar = QHBoxLayout()
        self._btn_add = QPushButton("Add row")
        self._btn_add.clicked.connect(self._on_add_row)
        self._btn_add.setEnabled(False)
        bar.addWidget(self._btn_add)

        self._btn_save = QPushButton("Save changes")
        self._btn_save.clicked.connect(self._on_save)
        self._btn_save.setEnabled(False)
        bar.addWidget(self._btn_save)

        self._btn_refresh = QPushButton("Refresh")
        self._btn_refresh.clicked.connect(self._on_refresh)
        self._btn_refresh.setEnabled(False)
        bar.addWidget(self._btn_refresh)
        bar.addStretch(1)
        layout.addLayout(bar)

        self._grid.itemChanged.connect(self._on_item_changed)

    def set_data(self, table_name: str, rows, pk_columns: tuple):
        self._table_name = table_name
        self._pk_columns = list(pk_columns)
        self._grid.blockSignals(True)   # suppress itemChanged during population
        self._grid.clear()
        self._original_rows = []
        self._columns = []

        if not rows:
            self._grid.setRowCount(0)
            self._grid.setColumnCount(0)
            self._btn_add.setEnabled(False)
            self._btn_save.setEnabled(False)
            self._btn_refresh.setEnabled(False)
            self._grid.blockSignals(False)
            return

        first = dict(rows[0])
        self._columns = list(first.keys())
        self._grid.setColumnCount(len(self._columns))
        self._grid.setHorizontalHeaderLabels(self._columns)
        self._grid.setRowCount(len(rows))

        for r, row in enumerate(rows):
            d = dict(row) if not isinstance(row, dict) else row
            self._original_rows.append(d)
            for c, col in enumerate(self._columns):
                self._grid.setItem(r, c, self._make_item(d.get(col)))

        self._grid.resizeColumnsToContents()
        self._grid.blockSignals(False)
        self._btn_add.setEnabled(True)
        self._btn_save.setEnabled(False)
        self._btn_refresh.setEnabled(True)

    @staticmethod
    def _make_item(value):
        if value is None:
            item = QTableWidgetItem("NULL")
            item.setForeground(Qt.GlobalColor.gray)
        else:
            item = QTableWidgetItem(str(value))
        return item

    def _on_item_changed(self, item):
        self._btn_save.setEnabled(True)

    def _on_add_row(self):
        if not self._columns:
            return
        dlg = RowEditDialog(
            self._columns,
            title=f"Add row to {self._table_name}",
            parent=self,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        data = {k: v for k, v in dlg.values().items() if v != ""}
        if not data:
            return
        self.request_insert.emit(self._table_name, data)

    def _on_save(self):
        if not self._pk_columns:
            QMessageBox.warning(
                self, "Save",
                "No primary key found for this table. "
                "Cannot determine which row to update."
            )
            return
        for r in range(self._grid.rowCount()):
            if r >= len(self._original_rows):
                continue
            original = self._original_rows[r]
            changes: dict = {}
            for c, col in enumerate(self._columns):
                item = self._grid.item(r, c)
                if item is None:
                    continue
                text = item.text()
                orig_val = original.get(col)
                orig_text = "NULL" if orig_val is None else str(orig_val)
                if text != orig_text:
                    changes[col] = None if text == "NULL" else text
            if not changes:
                continue
            where = {pk: original.get(pk) for pk in self._pk_columns}
            self.request_update.emit(self._table_name, changes, where)

    def _on_refresh(self):
        if self._table_name:
            self.request_refresh.emit(self._table_name)

    def clear_data(self):
        self._grid.clear()
        self._grid.setRowCount(0)
        self._grid.setColumnCount(0)
        self._table_name = None
        self._original_rows = []
        self._columns = []
        self._pk_columns = []
        self._btn_add.setEnabled(False)
        self._btn_save.setEnabled(False)
        self._btn_refresh.setEnabled(False)
