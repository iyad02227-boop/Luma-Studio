This is a local test project. Review distribution obligations before publishing builds.
Root filesystem images are downloaded separately. Debian copyright information
is distributed with packages under /usr/share/doc. Luma uses the original artwork
and Lucide keyboard symbol provided with the project.

tfiles records Termux package URLs and hashes. libproot.so is the Termux PRoot
executable (GPL-2.0), libloader.so its ARM64 loader, libtalloc.so is the unmodified
versioned talloc library (LGPL), and libandroid-shmem.so is from Termux.
Recipes and upstream source:
https://github.com/termux/termux-packages/tree/master/packages/proot
https://github.com/termux/proot
https://github.com/termux/termux-packages/tree/master/packages/libtalloc
https://www.samba.org/ftp/talloc/talloc-2.6.0.tar.gz
https://github.com/termux/libandroid-shmem

TigerVNC is installed from distro packages in this branch. afiles and the earlier
TigerVNC documents are retained only for historical reference.

Termux terminal-emulator, terminal-view and termux.c are from termux-app v0.118.3,
https://github.com/termux/termux-app/tree/v0.118.3
See termux/LICENSE.md and notices/GPL-3. Local changes include the Android
descriptor wrapper and view integration. The previously built ARM64 PTY library is
included. The Termux PRoot source archive from tag v5.1.107.106 is in upstream/.
The Android PRoot executable itself is the packaged Termux binary.

Distribution and application icon rasters use Papirus icons.
https://github.com/PapirusDevelopmentTeam/papirus-icon-theme
Action glyphs are derived from Lucide. See Papirus-LICENSE and Lucide-LICENSE.
See ui/usr/share/doc/luma-session for the mobile desktop artwork and font credits.

XZ for Java 1.10, Lasse Collin, public domain/0BSD. Java 9 multi-release
entries excluded for Android. https://tukaani.org/xz/java.html

USB sessions optionally load Dropbear and libtomcrypt/libtommath from Debian
bookworm. See ssh-files for the exact binary packages and hashes. Copyright
notices are packed with them inside assets/ssh.tar.xz in usr/share/doc.
