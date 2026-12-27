# Luma Studio

Linux environments on ARM64 Android, with an optional desktop on Ubuntu.

**1.4 Lab** is a sideload test build. The Android app ID is `io.luma.studio`. Install alongside the previous Luma Android build and keep its data intact. This branch was built from the cloud project and feature notes. It does not include unshared source changes from the separate 1.3 project.

[دليل التجربة والنشر بالعربية](docs/Guide-ar.md) • [Test coverage](docs/TESTS.md) • [Desktop companion](link/README.md)

![Luma Activity with the dock visible over a maximized window](docs/Luma-Studio-dock.png)

The desktop screenshots were captured in a Linux test session. Hardware and process counts in them belong to that environment.

## Start here

1. Use a 64-bit ARM Android device, Android 9 or newer. Start with several GiB free and a reliable network. The app targets API 28 and newer devices may show compatibility warnings or block installation. A Google Play release requires more work.
2. Tap **+**, then choose Debian Bookworm, Luma and Minimal for a first test. Set a Linux username and password, review approximate download and installed sizes and create the container. Keep the screen open while packages install. A failed package stage can be retried from the container card.
3. Choose Terminal or Desktop. You can start terminal-only, then add a desktop in container settings. The maintenance shell runs as guest administrator. Linux signs in automatically. The password has no role in unlocking the Android app.
4. In desktop mode, slide one finger as a trackpad, tap to click, double tap for the context menu, hold to drag and scroll with two fingers. Tap the floating keyboard icon to type. Hold it for shortcuts. The terminal uses the Termux view, emulator and PTY with extra keys. It runs the distribution's Bash, so install packages with apt or pacman.
5. For PC access, install Luma Link, enable it in settings and end the current session. Follow [the Link instructions](link/README.md). Do not expose VNC or ADB to the internet.

![Luma Link running on a Linux test desktop](docs/Luma-Link.png)

## Scope

- Debian comes from the debuerreotype Docker Debian artifacts repository, Ubuntu Base from Canonical, and Arch Linux ARM from an ALARM mirror. Image URLs, byte counts and SHA-256 values are pinned in Spec.java. A changed archive is rejected. Arch is experimental and its rolling image needs regular pin updates. There is no CPU emulation on the phone. The old Luma v1.0 archive can be imported from the empty list. Graphical package setup still needs a network.
- Luma, Xfce and LXDE run on X11 with a TigerVNC server. GNOME is disabled because the current session lacks the standard systemd and logind user session. The phone display uses incremental RGB565 updates over a Unix socket. PC-only mode avoids decoding the same picture on Android.
- PulseAudio uses a private Unix socket and a monitor stream to Android AudioTrack or the computer. Browsers and Electron apps may require sandbox capabilities unavailable in PRoot. The project does not turn off browser sandboxing.
- Containers share one Android app identity. They have different file trees and one active session. PRoot provides no VM-level isolation. Never run untrusted images, scripts or apps. Stop Link on the phone to end remote access. Android can stop background work. Back up files before deleting a container, clearing app data or changing signing keys.
- Storage is a warning checked on demand. The optional memory setting limits virtual address space per process and can prevent programs from starting. Neither is a hard container quota. Leave memory at Android default for the first run.

## Build on Linux x86-64

Install curl, unzip, zip, tar and xz-utils. Run as a regular user. Read the Android SDK terms in setup. The pinned toolchain is installed in .tools. No Android Studio or Gradle installation is required.

```sh
bash setup.sh
bash build.sh check
bash build.sh
bash link/build.sh
```

The Android output is dist/Luma-arm64.apk. The Linux package is link/LumaLink-1.4.deb. To repackage changes in ui/usr run bash package-ui.sh before building. It uses a deterministic tar stream and updates the overlay checksum. The overlay is included in the APK. Rebuilding the bundled PTY with a current Android NDK is optional via bash termux/rebuild.sh.

The first local APK build creates a private key under signing/. Back it up securely offline. The test APK provided separately was signed by a different key. Locally generated APKs cannot update it in place. Start your public release series with a key you control. Keep .tools/, signing/ and dist/ out of Git.

## Source and attribution

Read notices/README.txt, termux/LICENSE.md and ui/usr/share/doc/luma-session/copyright. The distribution archives and optional proprietary packages are downloaded at install time. This private test tree contains third-party code and artwork under several licenses. Review redistribution, corresponding source and trademark requirements before public release. Select a compatible license for your own contributions. Luma Studio is independent of Termux, Debian, Canonical, Arch Linux ARM, Microsoft and Google.
