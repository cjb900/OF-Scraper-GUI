#!/usr/bin/env bash
# Build the Rust window and put it where the GUI looks for it.
#   ./build.sh          release build, copied to ofscraper/gui/rust_bin/
#   ./build.sh debug    quick build, copied there too
# Tauri's development files come from the system, or from .rust-sysroot/ at the
# top of the repository when that exists (unpacked packages, not installed).
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sysroot="$(cd "$here/../.." && pwd)/.rust-sysroot"
if [ -d "$sysroot/usr" ]; then
    lib="$sysroot/usr/lib/x86_64-linux-gnu"
    export PKG_CONFIG_PATH="$lib/pkgconfig:$sysroot/usr/share/pkgconfig"
    # the path can hold a space, so cargo's separated form
    export CARGO_ENCODED_RUSTFLAGS="-Lnative=$lib"
fi
export CARGO_BUILD_JOBS="${CARGO_BUILD_JOBS:-4}"
cd "$here"
if [ "${1:-}" = debug ]; then cargo build; kind=debug; else cargo build --release; kind=release; fi
mkdir -p ../ofscraper/gui/rust_bin
install -m 755 "target/$kind/ofscraper-gui" "../ofscraper/gui/rust_bin/ofscraper-gui-linux-$(uname -m)"
ls -lh ../ofscraper/gui/rust_bin
