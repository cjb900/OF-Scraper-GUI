FROM ubuntu:24.04

# Build arg: which version of ofscraper + GUI patch to use.
# Must match one of the patch_ofscraper_X.X.X_gui.py files in the repo root.
ARG GUI_PATCH_VERSION=3.20.3

ENV DEBIAN_FRONTEND=noninteractive \
    DISPLAY=:1 \
    SCREEN_WIDTH=1920 \
    SCREEN_HEIGHT=1080 \
    SCREEN_DEPTH=24 \
    VNC_PORT=5900 \
    NOVNC_PORT=6699 \
    GUI_RESTART_DELAY=5 \
    MODE=gui
# Start-up options; see docker-compose.yml and docs/docker.md.
# GUI_ARGS: appended to "ofscraper --gui" (one site). ONLYFANS_GUI_ARGS /
# FANSLY_GUI_ARGS: each starts that site. CLI_ARGS: for MODE=cli.
# VNC_PASSWORD (set it in docker-compose.yml, not here): when set, noVNC and
# VNC ask for it (VNC uses the first 8 characters).
ENV GUI_ARGS="" \
    ONLYFANS_GUI_ARGS="" \
    FANSLY_GUI_ARGS="" \
    CLI_ARGS=""

# ── System packages ──────────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    # Python
    python3 python3-venv python3-dev \
    # PyQt6 from apt — uses Ubuntu's system Qt, correctly linked to xcb libs
    python3-pyqt6 python3-pyqt6.qtwebengine \
    # Virtual display + VNC server in one (TigerVNC Xvnc). Unlike Xvfb + x11vnc,
    # it accepts screen-size requests from the viewer, so noVNC's resize=remote
    # makes the desktop match the browser window. Also syncs the clipboard.
    tigervnc-standalone-server \
    # vncpasswd, for the optional VNC_PASSWORD
    tigervnc-tools \
    # Minimal window manager so Qt windows don't get orphaned
    fluxbox \
    # noVNC dependencies
    novnc websockify \
    # Qt xcb platform dependencies
    libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
    libxcb-render-util0 libxcb-xinerama0 libxcb-xkb1 libxkbcommon-x11-0 \
    libegl1 libgl1 libfontconfig1 libdbus-1-3 \
    # Color emoji font (~11 MB). The base image has none, so the GUI's emoji
    # icons (sidebar, buttons, plugin pages) showed as empty boxes.
    fonts-noto-color-emoji \
    # Audio stub (prevents Qt from logging warnings)
    libasound2t64 \
    # ffmpeg — installed natively so all shared libraries (libavdevice etc.) are present.
    # A host bind-mount of /usr/bin/ffmpeg won't work because the host binary links
    # against host libraries that don't exist inside the container, causing DRM
    # decryption to silently fail and leaving every video stuck as a .part file.
    ffmpeg \
    # Playwright's bundled node needs libatomic.so.1; without it every
    # "playwright install" fails with exit 127 (Live Stream Monitor's
    # Install Chromium button, browser logins).
    libatomic1 \
    # Utilities
    curl wget ca-certificates git xdotool wmctrl \
    && rm -rf /var/lib/apt/lists/*

# ── Python virtual environment ────────────────────────────────────────────────
# --system-site-packages lets the venv use the apt-installed python3-pyqt6
RUN python3 -m venv --system-site-packages /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# ── Install ofscraper inside the venv ─────────────────────────────────────────
# PyQt6 is provided by the system package above — skip it here
# [postgres]: the driver for the optional PostgreSQL database (3.18.0+;
# an older version without that extra just warns and installs as before)
RUN pip install --no-cache-dir "ofscraper[postgres]==${GUI_PATCH_VERSION}"

# ── Playwright + Chromium's system libraries ──────────────────────────────────
# For plugins that drive Chromium (Live Stream Monitor). Both are in the image
# so they survive the container being recreated: a pip or apt install inside a
# running container is lost then, while the browser the plugin downloads stays
# in /root/.config/ofscraper/playwright_browsers on the config volume.
RUN pip install --no-cache-dir "playwright>=1.40.0" \
    && python -m playwright install-deps chromium \
    && rm -rf /var/lib/apt/lists/*

# ── Copy the selected GUI patch and apply it ──────────────────────────────────
WORKDIR /opt/ofscraper-gui
# The patches live at the repo root (3.14.7, 3.17.1, 3.18.1, 3.18.2, 3.19.0, 3.20.0 and 3.20.3 also have a copy
# in their OF-Scraper-X.X.X folder). Only the one being built is copied, so a
# change to another patch doesn't invalidate this layer.
COPY patch_ofscraper_${GUI_PATCH_VERSION}_gui.py ./

RUN python patch_ofscraper_${GUI_PATCH_VERSION}_gui.py -y --skip-pyqt6 \
    && python -c "from ofscraper.gui.patch_version import PATCH_ID; print(f'Applied GUI patch: {PATCH_ID}')"

# ── noVNC setup ───────────────────────────────────────────────────────────────
# Default to resize=remote so the virtual desktop resizes to match the browser
# viewport rather than scaling a fixed resolution down.
RUN printf '<!DOCTYPE html>\n<html><head>\n<meta http-equiv="refresh" content="0;url=vnc.html?autoconnect=true&resize=remote">\n</head></html>\n' \
    > /usr/share/novnc/index.html

# ── Entrypoint and health check ───────────────────────────────────────────────
COPY docker/entrypoint.sh /entrypoint.sh
COPY docker/healthcheck.sh /healthcheck.sh
# Strip Windows line endings: a script copied from a Windows checkout with CRLF
# fails to start ("exec /entrypoint.sh: no such file or directory").
RUN sed -i 's/\r$//' /entrypoint.sh /healthcheck.sh \
    && chmod +x /entrypoint.sh /healthcheck.sh

# GUI mode: healthy while the display and noVNC answer. CLI mode: always healthy.
HEALTHCHECK --interval=60s --timeout=10s --start-period=60s --retries=3 \
    CMD /healthcheck.sh

EXPOSE 6699

ENTRYPOINT ["/entrypoint.sh"]