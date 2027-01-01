"""The tab window: OnlyFans and Fansly, each in its own GUI process.

ofscraper keeps config, auth, sessions and settings in process-wide state, so
one process can only work on one site. This window starts one GUI process per
site (see site_context.site_command) and shows each in a tab, embedding the
child's main window with QWindow.fromWinId + QWidget.createWindowContainer.
Both sites can scrape at the same time; their files never mix.

Embedding another process's window needs X11 (Linux, including XWayland and
Docker) or Windows. Elsewhere (macOS, Wayland-only) the same window works as a
launcher and each site opens in its own window.

The children report over their stdout (site_context.send) and are asked to
quit over their stdin; see site_context.
"""

from __future__ import annotations

import logging
import os
import platform
import signal
import sys

log = logging.getLogger("shared")

# how long the children get to stop their scrapes before they are killed
QUIT_TIMEOUT_MS = 30_000


def prefer_x11() -> None:
    """On Linux, run on X11 (XWayland under Wayland): embedding needs it."""
    if platform.system() != "Linux":
        return
    if os.environ.get("QT_QPA_PLATFORM"):
        return
    if os.environ.get("DISPLAY"):
        os.environ["QT_QPA_PLATFORM"] = "xcb"


def embedding_supported(app) -> bool:
    return app.platformName() in ("xcb", "windows")


# Windows: AppUserModelID shared with the site processes (app.launch_gui), so
# the taskbar shows the GUI's icon instead of python.exe's
WINDOWS_APP_ID = "OFScraper.GUI.1"


def set_windows_app_id() -> None:
    if platform.system() != "Windows":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(WINDOWS_APP_ID)
    except Exception as e:
        log.debug(f"[GUI] could not set the Windows app id: {e}")


def _user32():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    hwnd = wintypes.HWND
    user32.GetParent.argtypes = [hwnd]
    user32.GetParent.restype = hwnd
    user32.GetClientRect.argtypes = [hwnd, ctypes.POINTER(wintypes.RECT)]
    user32.MapWindowPoints.argtypes = [hwnd, hwnd, ctypes.POINTER(wintypes.POINT), wintypes.UINT]
    user32.MoveWindow.argtypes = [hwnd, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL]
    user32.GetWindowLongPtrW.argtypes = [hwnd, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [hwnd, ctypes.c_int, ctypes.c_ssize_t]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowPos.argtypes = [hwnd, hwnd, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    return ctypes, wintypes, user32


_GWL_STYLE = -16
_WS_CHILD = 0x40000000
_WS_POPUP = 0x80000000
_WS_FRAME = 0x00C00000 | 0x00040000 | 0x00080000 | 0x00020000 | 0x00010000  # caption, sizing border, menu, min/max
_SWP_FRAME = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020  # no size/move/zorder/activate, frame changed


def fit_foreign_window(win_id: int, top_id: int, x: int, y: int, w: int, h: int) -> bool:
    """Windows: place an embedded window of another process over its container.

    ``x, y, w, h`` is the container's area in the top-level window's client
    coordinates, in physical pixels. Qt parents the foreign window to the
    top-level window (the container itself stays non-native: asking for its
    winId would make it a native window drawn over the child) and places it
    in device-independent pixels; this maps the area into the child's actual
    parent and moves it there.
    """
    if platform.system() != "Windows" or not win_id or not top_id:
        return False
    try:
        ctypes, wintypes, user32 = _user32()
        child, top = wintypes.HWND(win_id), wintypes.HWND(top_id)
        style = user32.GetWindowLongPtrW(child, _GWL_STYLE) & 0xFFFFFFFF
        wanted = (style & ~(_WS_FRAME | _WS_POPUP)) | _WS_CHILD
        if wanted != style:
            user32.SetWindowLongPtrW(child, _GWL_STYLE, ctypes.c_int32(wanted).value)
            user32.SetWindowPos(child, None, 0, 0, 0, 0, _SWP_FRAME)
        corner = wintypes.POINT(x, y)
        parent = user32.GetParent(child)
        if parent and parent != top:
            user32.MapWindowPoints(top, parent, ctypes.byref(corner), 1)
        return bool(user32.MoveWindow(child, corner.x, corner.y, max(1, w), max(1, h), True))
    except Exception as e:
        log.debug(f"[GUI] could not size the embedded window: {e}")
        return False


def _last_site() -> str | None:
    try:
        from ofscraper.gui.utils.gui_settings import load_gui_settings

        site = load_gui_settings().get("last_site")
        from ofscraper.gui import site_context

        return site if site in site_context.SITES else None
    except Exception:
        return None


def _remember_site(site: str) -> None:
    try:
        from ofscraper.gui.utils.gui_settings import load_gui_settings, save_gui_settings

        settings = load_gui_settings()
        if settings.get("last_site") != site:
            settings["last_site"] = site
            save_gui_settings(settings, quiet=True)
    except Exception:
        pass


def _host_breadcrumb(stage: str, detail: str = "") -> None:
    """A line in the crash breadcrumb file, marked as the tab host's."""
    try:
        from ofscraper.gui.utils import crash_diagnostics

        crash_diagnostics.set_role("host")
        crash_diagnostics.breadcrumb(stage, detail)
    except Exception:
        pass


def run_site_host(manager=None) -> None:
    """Entry point for ``ofscraper --gui`` (outside a child process)."""
    from ofscraper.gui import rust_host

    if rust_host.run(manager):
        return
    prefer_x11()
    set_windows_app_id()

    from PyQt6.QtCore import QTimer
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QApplication

    import ofscraper.utils.args.accessors.read as read_args
    from ofscraper.gui import site_context

    args = read_args.retriveArgs()
    requested = site_context.FANSLY if getattr(args, "site", None) == "fansly" else (
        site_context.ONLYFANS if getattr(args, "site", None) == "onlyfans" else None
    )
    initial = requested or _last_site() or site_context.ONLYFANS
    forwarded = site_context.strip_site_args(sys.argv[1:])
    onlyfans_config = getattr(args, "config", None)

    app = QApplication(sys.argv[:1])
    app.setApplicationName("OF-Scraper")
    _host_breadcrumb("startup")
    try:
        from ofscraper.gui.utils.crash_diagnostics import start_heartbeat

        start_heartbeat(app)
    except Exception:
        pass
    app.setStyle("Fusion")
    try:
        import pathlib

        icon = pathlib.Path(__file__).parent / "assets" / "icon.png"
        if icon.exists():
            app.setWindowIcon(QIcon(str(icon)))
    except Exception:
        pass
    try:
        from ofscraper.gui.styles import get_dark_theme_qss, get_light_theme_qss
        from ofscraper.gui.utils.gui_settings import load_gui_settings

        light = load_gui_settings().get("theme", "dark") == "light"
        app.setStyleSheet(get_light_theme_qss() if light else get_dark_theme_qss())
    except Exception:
        pass

    _, host_window_class = _define_classes()
    window = host_window_class(
        initial=initial,
        forwarded=forwarded,
        onlyfans_config=onlyfans_config,
        embed=embedding_supported(app),
    )
    window.show()
    per_site = site_context.startup_site_args()
    if per_site and forwarded:
        log.warning(
            "[GUI] ONLYFANS_GUI_ARGS / FANSLY_GUI_ARGS are set, so the other "
            f"start-up options are not used: {' '.join(forwarded)}"
        )
    plan = site_context.startup_plan(initial, forwarded, per_site)
    for site, extra in plan:
        if extra:
            log.info(f"[GUI] starting {site} with: {' '.join(extra)}")
    window.start_sites(plan)

    # docker stop / SIGTERM: stop the children the clean way, then exit
    def _on_sigterm(signum, frame):
        QTimer.singleShot(0, window.close)

    try:
        signal.signal(signal.SIGTERM, _on_sigterm)
        # let Python run the handler while Qt's loop is waiting
        pump = QTimer()
        pump.start(250)
        pump.timeout.connect(lambda: None)
        app._ofs_signal_pump = pump
    except Exception:
        pass

    code = app.exec()
    _host_breadcrumb("host_exit", f"code={code}")


# Qt classes are defined lazily so importing this module never needs PyQt6
def _define_classes():
    from PyQt6.QtCore import QEvent, QObject, QPoint, QProcess, Qt, QTimer
    from PyQt6.QtGui import QWindow
    from PyQt6.QtWidgets import (
        QLabel,
        QMainWindow,
        QMessageBox,
        QStackedWidget,
        QSystemTrayIcon,
        QTabWidget,
        QVBoxLayout,
        QWidget,
    )

    from ofscraper.gui import site_context
    from ofscraper.gui.widgets.styled_button import StyledButton

    class _FitOnResize(QObject):
        """Keeps the embedded window the container's size (see fit_foreign_window)."""

        def __init__(self, tab):
            super().__init__(tab)
            self.tab = tab

        def eventFilter(self, obj, event):
            if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
                # after Qt's own resize of the foreign window
                QTimer.singleShot(0, self.tab.fit_child)
            return False

    class SiteTab(QWidget):
        """One site: a Start screen, or the site's embedded window."""

        def __init__(self, host, site, embed):
            super().__init__()
            self.host = host
            self.site = site
            self.embed = embed
            self.label = site_context.site_label(site)
            self.process = None
            self.busy = False
            self.ready = False  # the site said it's up ("ready")
            self.container = None
            self._win_id = 0
            self._buffer = b""
            # the private channel to the site (see site_context.LOCAL_CHANNEL):
            # a local server per start, the site's connection once it's made
            self._server = None
            self._channel = None

            self.stack = QStackedWidget(self)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(self.stack)

            self.start_page = QWidget()
            start_layout = QVBoxLayout(self.start_page)
            start_layout.addStretch()
            self.message = QLabel(f"{self.label} isn't running.")
            self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.message.setWordWrap(True)
            start_layout.addWidget(self.message)
            self.start_btn = StyledButton(f"Start {self.label}", primary=True)
            self.start_btn.clicked.connect(self.start)
            start_layout.addWidget(self.start_btn, 0, Qt.AlignmentFlag.AlignCenter)
            self.show_btn = StyledButton(f"Show {self.label} window")
            self.show_btn.clicked.connect(self.raise_window)
            self.show_btn.hide()
            start_layout.addWidget(self.show_btn, 0, Qt.AlignmentFlag.AlignCenter)
            start_layout.addStretch()
            self.stack.addWidget(self.start_page)

        # --- process ----------------------------------------------------------------

        def running(self) -> bool:
            return self.process is not None and self.process.state() != QProcess.ProcessState.NotRunning

        def start(self, extra=None):
            if self.running():
                return
            command = site_context.site_command(
                self.site,
                extra=extra if extra is not None else [],
                config=self.host.onlyfans_config,
            )
            proc = QProcess(self)
            env = site_context.child_environment(self.embed, self.site)
            try:
                site_context.quit_file_for(self.site).unlink(missing_ok=True)
            except OSError:
                pass
            from ofscraper.gui.utils import devtools_loader

            env.update(devtools_loader.site_environment(self.host, self.site))
            self._open_channel(env)
            from PyQt6.QtCore import QProcessEnvironment

            penv = QProcessEnvironment()
            for k, v in env.items():
                penv.insert(k, v)
            proc.setProcessEnvironment(penv)
            proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
            proc.readyReadStandardOutput.connect(self._read)
            proc.finished.connect(self._finished)
            self.process = proc
            self.ready = False
            self._buffer = b""
            self.message.setText(f"Starting {self.label}…")
            self.start_btn.hide()
            self.show_btn.hide()
            log.info(f"[GUI] starting {self.label}: {' '.join(command[:4])} …")
            proc.start(command[0], command[1:])
            self._child_pid = int(proc.processId() or 0)
            _host_breadcrumb("child_start", f"site={self.site} pid={self._child_pid}")

        # --- the private channel ----------------------------------------------------

        def _open_channel(self, env):
            """A local server only this site connects to (its name goes in the
            site's environment). Messages to the site go over it once the site
            has connected; stdin stays as the fallback."""
            self._close_channel()
            try:
                from PyQt6.QtNetwork import QLocalServer

                name = site_context.local_channel_name(self.site)
                QLocalServer.removeServer(name)
                server = QLocalServer(self)
                server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
                if not server.listen(name):
                    log.debug(f"[GUI] {self.label}: no private channel ({server.errorString()})")
                    return
                server.newConnection.connect(self._channel_connected)
                self._server = server
                env[site_context.ENV_LOCAL_CHANNEL] = name
            except Exception as e:
                log.debug(f"[GUI] {self.label}: no private channel ({e})")

        def _channel_connected(self):
            server = self._server
            if server is None:
                return
            while server.hasPendingConnections():
                sock = server.nextPendingConnection()
                if self._channel is not None:
                    self._channel.abort()
                self._channel = sock
                sock.readyRead.connect(sock.readAll)  # the site doesn't talk on it
                sock.disconnected.connect(lambda s=sock: self._channel_lost(s))
                log.debug(f"[GUI] {self.label}: private channel connected")

        def _channel_lost(self, sock):
            if self._channel is sock:
                self._channel = None
                log.debug(f"[GUI] {self.label}: private channel closed")

        def _close_channel(self):
            if self._channel is not None:
                try:
                    self._channel.abort()
                except Exception:
                    pass
                self._channel = None
            if self._server is not None:
                try:
                    self._server.close()
                except Exception:
                    pass
                self._server = None

        def send(self, data: bytes) -> bool:
            """A message to the site: over the private channel when it's
            connected, else on its stdin."""
            if not self.running():
                return False
            sock = self._channel
            try:
                from PyQt6.QtNetwork import QLocalSocket

                if sock is not None and sock.state() == QLocalSocket.LocalSocketState.ConnectedState:
                    sock.write(data)
                    sock.flush()
                    return True
            except Exception as e:
                log.debug(f"[GUI] {self.label}: private channel write failed ({e})")
            self.process.write(data)
            return True

        def request_quit(self):
            if self.running():
                try:
                    self.send(b"quit\n")
                except Exception:
                    pass
                # and a file, for a site whose stdin channel has ended
                # (site_context._read_stdin watches for it then)
                try:
                    site_context.quit_file_for(self.site).touch()
                except OSError:
                    pass

        def kill(self):
            if self.running():
                self.process.kill()

        def raise_window(self):
            # separate-window mode: nothing to raise from here; the child is its
            # own window. Starting again brings up a new one if it was closed.
            if not self.running():
                self.start()

        # --- messages from the child -------------------------------------------------

        def _read(self):
            self._buffer += bytes(self.process.readAllStandardOutput())
            while b"\n" in self._buffer:
                raw, self._buffer = self._buffer.split(b"\n", 1)
                line = raw.decode("utf-8", "replace").rstrip("\r")
                parsed = site_context.parse_channel_line(line)
                if parsed is None:
                    # the child's console output, labelled
                    try:
                        sys.stdout.write(f"[{self.label}] {line}\n")
                        sys.stdout.flush()
                    except Exception:
                        pass
                    continue
                self._on_message(*parsed)

        def _on_message(self, kind, payload):
            if kind == "window" and self.embed and isinstance(payload, dict):
                self._embed(int(payload.get("id") or 0))
            elif kind == "ready":
                self.ready = True
                if not self.embed:
                    self.message.setText(f"{self.label} is open in its own window.")
                    self.show_btn.hide()
            elif kind == "busy":
                self.busy = True
                self.host.update_tab(self)
            elif kind == "idle":
                self.busy = False
                self.host.update_tab(self)
            elif kind == "devtools_panel":
                # a site's Test control button or Ctrl+Alt+D: the window's panel
                opener = getattr(self.host, "_ofs_open_test_panel", None)
                if opener is not None:
                    QTimer.singleShot(0, opener)
            elif kind == "shared_setting" and isinstance(payload, dict):
                # Privacy, theme or text size changed in this tab: the other
                # tab follows (site_context.share_setting)
                self.host.share_setting(self, payload)
            elif kind == "close_all":
                # Update now in a tab: close every site, as the close button does
                QTimer.singleShot(0, self.host.close)
            elif kind == "notify" and isinstance(payload, dict):
                self.host.notify(
                    f"{self.label}: {payload.get('title', '')}", payload.get("message", "")
                )

        def _embed(self, win_id):
            if not win_id or self.container is not None:
                return
            foreign = QWindow.fromWinId(win_id)
            if foreign is None:
                self.message.setText(
                    f"Couldn't embed the {self.label} window; it stays open on its own."
                )
                return
            self.container = QWidget.createWindowContainer(foreign, self)
            self.container.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self._win_id = win_id
            self.container.installEventFilter(_FitOnResize(self))
            self.stack.addWidget(self.container)
            self.stack.setCurrentWidget(self.container)
            QTimer.singleShot(0, self.fit_child)
            QTimer.singleShot(0, self.focus_child)

        def focus_child(self):
            """Windows: put the keyboard focus in the embedded window, so typing
            reaches it (see site_context.take_keyboard_focus)."""
            if self.container is None or not self._win_id or not self.container.isVisible():
                return
            if site_context.take_keyboard_focus(self._win_id):
                log.debug(f"[GUI] keyboard focus moved into the {self.label} tab")

        def fit_child(self):
            if self.container is None or not self._win_id:
                return
            container = self.container
            if not container.isVisible():
                return
            top = container.window()
            ratio = container.devicePixelRatioF()
            corner = container.mapTo(top, QPoint(0, 0))
            fit_foreign_window(
                self._win_id,
                int(top.winId()),  # the top-level window is native already
                round(corner.x() * ratio),
                round(corner.y() * ratio),
                round(container.width() * ratio),
                round(container.height() * ratio),
            )

        def _finished(self, code, status):
            # how each site's window ended, so a window that vanished can be
            # told apart from one that was closed (the window can't log a kill)
            _host_breadcrumb(
                "child_exit",
                f"site={self.site} pid={getattr(self, '_child_pid', 0)} code={code} "
                f"status={'crash' if status == QProcess.ExitStatus.CrashExit else 'normal'} "
                f"host_closing={int(bool(self.host.closing))}",
            )
            self.busy = False
            self.ready = False
            self._close_channel()
            try:
                site_context.quit_file_for(self.site).unlink(missing_ok=True)
            except OSError:
                pass
            if self.container is not None:
                self.stack.removeWidget(self.container)
                self.container.deleteLater()
                self.container = None
            self._win_id = 0
            self.stack.setCurrentWidget(self.start_page)
            crashed = status == QProcess.ExitStatus.CrashExit or code not in (0, 130)
            self.message.setText(
                f"{self.label} stopped unexpectedly (exit code {code}). See the console for details."
                if crashed and not self.host.closing
                else f"{self.label} isn't running."
            )
            self.start_btn.show()
            self.host.update_tab(self)
            self.host.child_finished()

    class SiteHostWindow(QMainWindow):
        def __init__(self, initial, forwarded, onlyfans_config, embed):
            super().__init__()
            self.setWindowTitle("OF-Scraper")
            self.resize(1500, 950)
            self.embed = embed
            self.onlyfans_config = onlyfans_config
            self.forwarded = forwarded
            self.initial = initial
            self.closing = False
            self._close_deadline = None

            self.tabs = QTabWidget(self)
            self.tabs.setDocumentMode(True)
            self.site_tabs = {}
            for site in site_context.SITES:
                tab = SiteTab(self, site, embed)
                self.site_tabs[site] = tab
                self.tabs.addTab(tab, tab.label)
            self.tabs.currentChanged.connect(self._on_tab_changed)
            self.setCentralWidget(self.tabs)
            # testing installs: one test control server for both tabs
            from ofscraper.gui.utils import devtools_loader

            devtools_loader.install_window(self)
            if not embed:
                self.resize(520, 300)
                self.statusBar().showMessage(
                    "Each site opens in its own window on this system."
                )

            self.tray = None
            try:
                if QSystemTrayIcon.isSystemTrayAvailable():
                    from PyQt6.QtWidgets import QApplication

                    self.tray = QSystemTrayIcon(QApplication.windowIcon(), self)
                    self.tray.setToolTip("OF-Scraper")
                    self.tray.show()
            except Exception:
                self.tray = None

        def start_site(self, site, extra=None):
            tab = self.site_tabs[site]
            self.tabs.setCurrentWidget(tab)
            tab.start(extra=list(extra or []))

        def start_sites(self, plan):
            """Start the sites in ``plan`` ([(site, options)], the one to show
            first): GUI_ARGS goes to one site, ONLYFANS_GUI_ARGS and
            FANSLY_GUI_ARGS each start their own (see site_context.startup_plan)."""
            for i, (site, extra) in enumerate(plan):
                if i == 0:
                    self.start_site(site, extra)
                else:
                    self.site_tabs[site].start(extra=list(extra))

        def _on_tab_changed(self, index):
            tab = self.tabs.widget(index)
            if tab is not None:
                _remember_site(tab.site)
                QTimer.singleShot(0, tab.focus_child)

        def changeEvent(self, event):
            super().changeEvent(event)
            # back from Alt+Tab or a dialog: typing goes to the shown site
            if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
                tab = self.tabs.currentWidget()
                if tab is not None and hasattr(tab, "focus_child"):
                    QTimer.singleShot(0, tab.focus_child)

        def share_setting(self, source, payload):
            """Pass a tab's Privacy / theme / text size change to the other tabs;
            a theme change restyles the tab bar too."""
            if payload.get("key") == "theme":
                try:
                    from PyQt6.QtWidgets import QApplication

                    from ofscraper.gui.styles import (
                        get_dark_theme_qss,
                        get_light_theme_qss,
                        set_theme,
                    )

                    dark = payload.get("value") != "light"
                    set_theme(dark)
                    QApplication.instance().setStyleSheet(
                        get_dark_theme_qss() if dark else get_light_theme_qss()
                    )
                except Exception as e:
                    log.debug(f"[GUI] tab bar theme not changed: {e}")
            for tab in self.site_tabs.values():
                if tab is source or not tab.running():
                    continue
                try:
                    tab.send(site_context.child_message("shared_setting", payload))
                except Exception as e:
                    log.debug(f"[GUI] could not pass {payload.get('key')} to {tab.label}: {e}")

        def update_tab(self, tab):
            index = self.tabs.indexOf(tab)
            text = ("● " if tab.busy else "") + tab.label
            self.tabs.setTabText(index, text)
            self.tabs.setTabToolTip(
                index, f"{tab.label}: downloading" if tab.busy else tab.label
            )

        def notify(self, title, message):
            if self.tray is not None:
                try:
                    self.tray.showMessage(
                        title, message, QSystemTrayIcon.MessageIcon.Information, 5000
                    )
                except Exception:
                    pass

        # --- closing ----------------------------------------------------------------------

        def closeEvent(self, event):
            running = [t for t in self.site_tabs.values() if t.running()]
            if not running:
                event.accept()
                return
            if not self.closing:
                busy = [t.label for t in running if t.busy]
                if busy:
                    answer = QMessageBox.question(
                        self,
                        "Stop downloads?",
                        f"{' and '.join(busy)} {'is' if len(busy) == 1 else 'are'} still "
                        "downloading. Stop and close?",
                    )
                    if answer != QMessageBox.StandardButton.Yes:
                        event.ignore()
                        return
                self.closing = True
                self.statusBar().showMessage("Stopping… waiting for the sites to close")
                for tab in running:
                    tab.request_quit()
                QTimer.singleShot(QUIT_TIMEOUT_MS, self._kill_children)
            event.ignore()

        def child_finished(self):
            if self.closing and not any(t.running() for t in self.site_tabs.values()):
                self.close()

        def _kill_children(self):
            for tab in self.site_tabs.values():
                tab.kill()

    return SiteTab, SiteHostWindow


def __getattr__(name):
    if name in ("SiteTab", "SiteHostWindow"):
        site_tab, host_window = _define_classes()
        globals().update(SiteTab=site_tab, SiteHostWindow=host_window)
        return globals()[name]
    raise AttributeError(name)
