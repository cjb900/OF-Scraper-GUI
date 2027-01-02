from ofscraper.gui.core.events import Signal


class AppSignals:
    """Central signal hub for cross-component communication in the GUI."""

    # Navigation
    navigate_to_page = Signal(str)  # page name
    help_anchor_requested = Signal(str)  # anchor id within Help/README

    # Scraper workflow
    action_selected = Signal(set)  # set of action names
    models_selected = Signal(list)  # list of model objects
    areas_selected = Signal(list)  # list of area strings
    scrape_paid_toggled = Signal(bool)
    scrape_labels_toggled = Signal(bool)
    advanced_scrape_configured = Signal(object)  # dict of advanced options
    discord_configured = Signal(str)   # discord level: "OFF", "SUMMARY", "LOW" or "NORMAL"
    check_options_changed = Signal(dict)  # {"fresh", "disk"} for the check actions
    msg_check_include_free_toggled = Signal(str)  # "paid_only" | "free_only" | "all"
    metadata_options_changed = Signal(dict)  # {"mode", "mark_stray", "hash"} for the metadata action
    paid_all_options_changed = Signal(dict)  # {"excluded", "mediatypes"} for the all-purchased action

    # Data loading
    data_loading_started = Signal()
    data_loading_finished = Signal(list)  # table data rows (appended)
    data_replace = Signal(list)           # table data rows (replaces all existing rows)
    data_loading_error = Signal(str)  # error message

    # Table / Downloads
    downloads_queued = Signal(list)  # list of row data to download
    download_cart_updated = Signal(int)  # count of items in cart

    # Progress
    progress_task_added = Signal(str, int)  # task_id, total
    progress_task_updated = Signal(str, int)  # task_id, current
    progress_task_removed = Signal(str)  # task_id
    overall_progress_updated = Signal(int, int)  # completed, total
    download_speed_updated = Signal(float)  # bytes per second
    total_bytes_updated = Signal(float)  # total bytes downloaded

    # Cell updates from download process
    cell_update = Signal(str, str, str)  # row_key, column_name, new_value
    # Batched cell updates: list of (row_key, column_name, new_value) tuples
    batch_cell_update = Signal(list)

    # Log
    log_message = Signal(str, str)  # level, message

    # Scraping lifecycle
    scraping_finished = Signal()  # emitted when scraper thread completes
    scrape_started = Signal()  # emitted when scraper background thread starts
    cancel_scrape_requested = Signal()  # UI requests current scrape cancel
    stop_cancel_requested = Signal()  # SIGTERM/docker stop is cancelling the scrape before exit
    # Host-callback phase for unified status strip:
    # ready | running | cancelling | daemon | complete
    scrape_phase_changed = Signal(str)
    # Per-model live badges (Select Models → scrape table)
    model_badges_reset = Signal(list)  # usernames at scrape start
    model_item_started = Signal(str)  # username now processing
    model_item_result = Signal(str, bool, str)  # username, ok, error

    # Media type filter from area selector page
    mediatypes_configured = Signal(list)  # list of media type strings e.g. ["Images", "Videos"]

    # Include post text flag from area selector page
    include_text_configured = Signal(bool)

    # Name .txt files from caption instead of File Format / post id
    text_filename_from_post_configured = Signal(bool)

    # Date range filter from area selector page
    date_range_configured = Signal(object)  # dict: {enabled, from_date, to_date} (date strings "YYYY-MM-DD")

    # Daemon mode
    daemon_configured = Signal(bool, float, bool, bool)  # enabled, interval_min, notify, sound
    daemon_refresh_configured = Signal(bool)  # re-read the creator list before each daemon run
    models_select_all = Signal(bool)  # sent just before models_selected: every creator was chosen
    daemon_next_run = Signal(str)  # countdown text like "Next run in 12:34 (≈ 9:52 PM)"
    daemon_last_run = Signal(str)  # compact last-run chip e.g. "Last run #2: 42 dl · 1 fail"
    daemon_run_starting = Signal(int)  # run number (emitted when a daemon re-run begins)
    daemon_stopped = Signal()  # emitted when daemon loop is cancelled
    stop_daemon_requested = Signal()  # UI requests daemon stop

    # Manual URL / post-ID scraping (bypasses model + area selection)
    manual_urls_confirmed = Signal(list)  # list of URL/ID strings

    # Notifications
    show_notification = Signal(str, str)  # title, message (system tray toast)

    # Like/Unlike results: dict of {post_id (int): status_str} where
    # status_str is "Liked", "Unliked", or "Failed"
    posts_liked_updated = Signal(object)

    # Status
    status_message = Signal(str)  # status bar text
    error_occurred = Signal(str, str)  # title, message
    info_report = Signal(str, str)  # title, report text (e.g. the dry run report)

    # Theme
    theme_changed = Signal(bool)  # True = dark, False = light

    # Global GUI text size (px, design baseline 13)
    font_size_changed = Signal(int)

    # Privacy / demo mode (mask secrets & paths in UI)
    privacy_mode_changed = Signal(bool)  # True = privacy on

    # Config / auth health (status strip chips)
    config_updated = Signal()  # emitted whenever config.json is written
    auth_updated = Signal()  # emitted whenever auth.json is saved
    health_refresh_requested = Signal()  # force status-strip health chips to recheck


app_signals = AppSignals()


def ensure_app_signals() -> AppSignals:
    """The one AppSignals (from when it had to be made after QApplication)."""
    return app_signals


def get_app_signals() -> AppSignals:
    return app_signals
