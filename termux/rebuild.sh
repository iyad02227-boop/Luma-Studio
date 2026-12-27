#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
cc="${ANDROID_NDK_HOME:?Set ANDROID_NDK_HOME to a current NDK}/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android28-clang"
target=native/arm64-v8a/libtermux.so
"$cc" -O2 -shared -fPIC -fvisibility=hidden -Wl,-z,max-page-size=16384,-soname,libtermux.so termux/termux.c -o "$target"
sed -i '/  native\/arm64-v8a\/libtermux.so$/d' components.sha256
sha256sum "$target" >>components.sha256
