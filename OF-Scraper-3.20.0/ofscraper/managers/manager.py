from __future__ import annotations

from typing import TYPE_CHECKING, Union

import ofscraper.main.close.exit as exit_manager
import ofscraper.utils.console as console
import ofscraper.utils.logs.logs as logs
import ofscraper.utils.settings as settings
import ofscraper.utils.system.system as system
from ofscraper.managers.model import ModelManager

# only for the type hints: importing these at startup would be circular
if TYPE_CHECKING:
    from ofscraper.managers.profile import ProfileManager
    from ofscraper.managers.sessionHandler import SessionHandler
    from ofscraper.managers.stats import StatsManager


def _gui_closed():
    """The GUI closed normally: the process exits 0. run.main() exits with the
    worst outcome recorded in the run, and the GUI's scrapes record theirs
    (a partial download is 4), so closing a site's window after one showed
    "stopped unexpectedly (exit code 4)" in the tab window."""
    try:
        import ofscraper.main.close.exit_status as exit_status

        exit_status.reset()
    except Exception:
        pass


Manager = None


def start_manager():
    global Manager
    if not isinstance(Manager, mainManager):
        Manager = mainManager()
        Manager.start()


class mainManager:
    def __init__(self) -> None:
        self._stats_manager: Union[None, StatsManager] = None
        self._profile_manager: Union[None, ProfileManager] = None
        self._session: Union[None, SessionHandler] = None
        self._model_manager: Union[None, ModelManager] = None

    def start(self):
        import ofscraper.utils.args.accessors.read as read_args
        args = read_args.retriveArgs()
        if getattr(args, "gui", False):
            # On Windows, pre-load plugin DLLs (e.g. torch/c10.dll) before
            # PyQt6 is imported.  PyQt6.QtCore's Python extension initializer
            # (SIP) modifies process state that breaks torch's DllMain when it
            # runs later.  Loading the DLLs first avoids WinError 1114.
            try:
                import sys as _sys
                if _sys.platform == "win32":
                    from ofscraper.plugins.manager import plugin_manager as _pm
                    _pm.preload_for_windows_gui()
            except Exception:
                pass
            try:
                from ofscraper.gui.app import launch_gui
            except ModuleNotFoundError as e:
                msg = str(e) or repr(e)
                if "PyQt6" in msg:
                    print(
                        "ERROR: GUI requested but PyQt6 is not installed.\n\n"
                        "Install it with:\n"
                        "  python -m pip install PyQt6\n\n"
                        "Then re-run:\n"
                        "  ofscraper --gui\n"
                    )
                    return
                raise
            except ImportError as e:
                msg = str(e) or repr(e)
                print(
                    "ERROR: GUI requested but the GUI could not be imported.\n"
                    f"Details: {msg}\n\n"
                    "Try reinstalling dependencies, then re-run `ofscraper --gui`.\n"
                )
                return
            from ofscraper.gui import site_context

            if not site_context.is_child() and site_context.tabs_enabled():
                # the tab window: each site runs in its own GUI process
                from ofscraper.gui.site_host import run_site_host

                run_site_host(self)
                _gui_closed()
                return
            launch_gui(self)
            _gui_closed()
            return
        self.initLogs()
        self.print_name()
        self.pick()
        exit_manager.shutdown()

    @property
    def profile_manager(self) -> ProfileManager:
        """
        Lazily initializes and returns the ProfileManager instance.
        """
        if self._profile_manager is None:
            from ofscraper.managers.profile import ProfileManager

            self._profile_manager = ProfileManager()
        return self._profile_manager

    @property
    def session(self) -> SessionHandler:
        """
        Lazily initializes and returns the SessionHandler instance.
        """
        if self._session is None:
            from ofscraper.managers.sessionHandler import SessionHandler

            self._session = SessionHandler()
        return self._session

    @property
    def stats_manager(self) -> StatsManager:
        """
        Lazily initializes and returns the StatsManager instance.
        This prevents circular imports at startup.
        """
        if self._stats_manager is None:
            # Import is moved inside the property, delaying it until first access
            from ofscraper.managers.stats import StatsManager

            self._stats_manager = StatsManager()
        return self._stats_manager

    def pick(self):
        migrate = getattr(settings.get_settings(), "migrate_sqlite_to_postgres", None)
        if migrate:
            import ofscraper.commands.postgres_import as postgres_import

            try:
                postgres_import.migrate(migrate)
            except SystemExit as exc:
                # a failed migration exits with its code, which skips the
                # shutdown in start(); 130 is shut down by main.open.run
                if exc.code != 130:
                    exit_manager.shutdown()
                raise
            return
        # imported lazily per command: the commands import the classes and
        # helpers that import this module, and skipping unused commands keeps
        # startup fast
        cmd = settings.get_settings().command
        if cmd in [
            "post_check",
            "msg_check",
            "paid_check",
            "story_check",
        ]:
            import ofscraper.commands.check as check

            check.checker()
        elif cmd == "metadata":
            import ofscraper.commands.metadata.metadata as metadata

            metadata.process_selected_areas()
        elif cmd == "manual":
            import ofscraper.commands.manual as manual

            manual.manual_download()
        elif cmd == "db":
            from ofscraper.commands.db import db

            db()
        else:
            import ofscraper.commands.scraper.scraper as actions

            actions.main()

    def print_name(self):
        import ofscraper.__main__ as entrypoint

        if getattr(entrypoint, "_banner_printed", False):
            return
        console.get_shared_console().print(entrypoint._BANNER + "\n")

    def initLogs(self):
        if len(system.get_dupe_ofscraper()) > 0:
            # a warning, so shown even when --output quiets the shared console
            console.get_console().print(
                "[bold yellow]Warning another OF-Scraper instance was detected[bold yellow]\n\n\n"
            )
        logs.printStartValues()

    @property
    def current_model_manager(self) -> ModelManager:
        """
        Gets the ModelManager for the currently active profile.
        If a manager for this profile doesn't exist, it creates one.
        """
        return self.profile_manager.current_model_manager

    @property
    def model_manager(self) -> ModelManager:
        """
        Lazily initializes and returns the ModelManager instance.
        Used by the GUI to access and manage fetched model/account data.
        """
        if self._model_manager is None:
            self._model_manager = ModelManager()
        return self._model_manager
