#!/usr/bin/env bash
# Build the native window for this system and put it where the GUI looks for it.
#   ./build.sh            this Linux system
#   ./build.sh windows    64-bit Windows, with the MinGW-w64 compiler
#                         (rustup target add x86_64-pc-windows-gnu; Debian: gcc-mingw-w64-x86-64)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
export CARGO_BUILD_JOBS="${CARGO_BUILD_JOBS:-4}"
out=../ofscraper/gui/rust_bin
mkdir -p "$out"
if [ "${1:-}" = windows ]; then
    cargo build --release --target x86_64-pc-windows-gnu
    install -m 755 target/x86_64-pc-windows-gnu/release/ofscraper-gui.exe "$out/ofscraper-gui-windows-x86_64.exe"
else
    cargo build --release
    install -m 755 target/release/ofscraper-gui "$out/ofscraper-gui-linux-$(uname -m)"
fi
ls -lh "$out"
