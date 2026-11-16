"""HAVOC — start the Windows Qt visualizer and localhost bridge."""
import sys

if __name__ == "__main__":
    if sys.platform != "win32":
        print("HAVOC requires Windows 10/11 for foreground Roblox detection.")
        raise SystemExit(1)

    from PySide6.QtWidgets import QApplication
    from havoc.settings import Settings
    from havoc.transport import FrameStore, start_server
    from havoc.renderer import GameOverlay
    from havoc.ui import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Havoc Visual Engine")
    app.setOrganizationName("Havoc")
    app.setQuitOnLastWindowClosed(True)

    settings = Settings()
    store = FrameStore()
    overlay = GameOverlay(settings, store)
    panel = MainWindow(settings, store, overlay)
    start_server(store)
    panel.show()
    raise SystemExit(app.exec())
