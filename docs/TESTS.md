# 1.4 Lab test record

## Completed in the cloud workspace

- Built the ARM64 APK with Android SDK 35, checked zip alignment, native library alignment and verified its v3 APK signature. Inspected the exported PTY JNI symbols. No private signing material is in this source archive.
- Downloaded the three base archives, checked byte counts and SHA-256. Unpacked Debian and Ubuntu to disk with the Java reader. Parsed the full Arch stream, links and metadata in a dry run. Arch payload writes were skipped for disk space. The included ImagesCheck test performs full writes if run locally.
- Ran minimal Debian and Ubuntu account setup and Bash in AArch64 QEMU under a Linux host PRoot. Tested file creation and reading. The distro host PRoot 5.1.0 had a statx translation issue. Rebuilding host PRoot from the matching Termux tag 5.1.107.106 fixed ls and stat in both images. Tested Dropbear key authentication with a temporary test key inside the emulated Debian guest.
- Checked the package names against Debian Bookworm main, Ubuntu Noble main and universe, and Arch Linux ARM core and extra ARM64 indexes. This does not exercise package installation scripts.
- Launched the Luma shell and Activity on Xvfb and Openbox, tested maximize and dock reveal. Launched the companion with ADB and no devices. Used the real TigerVNC Unix socket with tests/DisplayCheck.java to receive 655360 pixels and submit pointer and keyboard events. Connected the GTK viewer through the Python bridge locally. Tested a stereo PCM stream through a PulseAudio null sink and its monitor on Linux.
- Validated shell syntax, Python parsing and desktop entry files. Built the Debian package with root ownership.

## Still needs device testing

No physical Android device or Android emulator was available. The complete first install, GTK launches inside Android PRoot, ARM64 Arch boot, audio output, touch, Android PTY, background survival, wired and wireless ADB, external VNC client, Android 17 and vendor browser behavior remain unverified as a complete system. No measured phone FPS or native performance claim.

## Reproducible checks

Use the same images listed in java/io/luma/android/Spec.java, named debian.gz, ubuntu.gz and arch.gz in a separate downloads directory. Allocate at least 4 GiB for extraction. Run the following after setup with a new output directory. The display test expects a disposable 1024x640 RFB 3.8 server over a private Unix socket. It sends test input.

```sh
export PATH="$PWD/.tools/jre/bin:$PATH"
cp=libs/xz.jar:.tools/android-35/android.jar
out=$(mktemp -d)
java -jar .tools/ecj.jar -1.8 -warn:none -cp "$cp" -d "$out" java/io/luma/android/{Bootstrap,Unpack,Spec}.java tests/{Check,ImagesCheck,ImportCheck}.java
java -jar .tools/ecj.jar -17 -warn:none -d "$out" java/io/luma/android/Rfb.java tests/DisplayCheck.java
java -cp "$out:$cp" io.luma.android.ImagesCheck /path/to/downloads "$out/roots"
java -cp "$out" io.luma.android.DisplayCheck /path/to/test-rfb
```
