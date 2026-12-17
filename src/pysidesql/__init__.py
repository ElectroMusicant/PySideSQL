from pysidesql.Connection import AuthData
from PySide6.QtWidgets import QApplication, QMessageBox
from . import app
from . import Connection
from .GUI import MainWindow
import sys
import asyncio
import qasync

application = app.create_qt_app(sys.argv[1:])

async def main(app: QApplication):
    win = MainWindow()
    exception_dialog = QMessageBox(win)
    exception_dialog.setIcon(QMessageBox.Icon.Critical)
    win.show()

    # Wait for either pool_ready or pool_failed via signals

    def on_failed(msg, exc_type):
        exception_dialog.setWindowTitle(f"Exception '{exc_type}'")
        exception_dialog.setText(msg)
        exception_dialog.exec()

    def on_query_failed(msg, exc_type):
        exception_dialog.setWindowTitle(f"Query failure '{exc_type}'")
        exception_dialog.setText(msg)
        exception_dialog.exec()

    def on_ready():
        asyncio.ensure_future(Connection.fetch_schema())
        win.connection_ready.emit()

    def on_closed():
        win.connection_closed.emit()

    def on_init():
        win.table_list.setEnabled(False)
        win._central_widget.clear_data()

    Connection.db_events.pool_initializing.connect(on_init)
    Connection.db_events.pool_failed.connect(on_failed)
    Connection.db_events.pool_ready.connect(on_ready)
    Connection.db_events.pool_closed.connect(on_closed)
    Connection.query_events.query_failed.connect(on_query_failed)
    Connection.query_events.schema_list.connect(win.table_list.load_schema)


    close_event = asyncio.Event()
    app.aboutToQuit.connect(close_event.set)
    await close_event.wait()

def run():
    event_loop = qasync.QEventLoop()
    asyncio.set_event_loop(event_loop)

    event_loop.run_until_complete(main(application))
    event_loop.close()

__all__ = ("run", )
