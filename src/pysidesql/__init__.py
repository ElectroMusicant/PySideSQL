from . import app
import sys
from .GUI import MainWindow

def run():
    application = app.create_qt_app(sys.argv[1:])
    main_win = MainWindow()
    main_win.show()

    sys.exit(application.exec())

__all__ = ("run", )
