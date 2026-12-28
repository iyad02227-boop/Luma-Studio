#!/bin/bash
set -euo pipefail
export HOME=/root LANG=C.UTF-8 DEBIAN_FRONTEND=noninteractive
cd /
os=$1 gui=$2 mask=$3 audio=$4 user=$5
has(){ (( mask & (1 << $1) )); }
echo "Preparing $user"
mkdir -p /root /home /run /var/lib/xkb /tmp/.X11-unix /etc/luma
chmod 1777 /tmp /tmp/.X11-unix
if [[ ! -f /etc/luma/account ]]; then
    read -r password
    # shadow tools cannot replace /etc/passwd under PRoot, so write the account directly.
    if id "$user" &>/dev/null; then
        [[ $(id -u "$user") == 1101 ]] || { echo 'Choose another account name.';exit 3; }
    fi
    if command -v perl >/dev/null; then
        hash=$(printf '%s' "$password" | perl -e '$p=<STDIN>; @c=("a".."z","A".."Z",0..9); print crypt($p,q($6$).join("",map{$c[rand@c]}1..16).q($))')
    else
        hash=$(printf '%s' "$password" | openssl passwd -6 -stdin)
    fi
    [[ $hash == '$6$'* ]] || { echo 'Could not hash the password.';exit 4; }
    rm -f /etc/passwd+ /etc/shadow+ /etc/group+ /etc/gshadow+
    grep -q "^$user:" /etc/group || echo "$user:x:1101:" >>/etc/group
    grep -q "^$user:" /etc/passwd || echo "$user:x:1101:1101::/home/$user:/bin/bash" >>/etc/passwd
    if grep -q "^$user:" /etc/shadow; then sed -i "/^$user:/d" /etc/shadow; fi
    echo "$user:$hash:$(( $(date +%s)/86400 )):0:99999:7:::" >>/etc/shadow
    mkdir -p "/home/$user"
    cp -a /etc/skel/. "/home/$user/"
    chown -R 1101:1101 "/home/$user" || :
    unset hash
    unset password
    echo "$user" >/etc/luma/account
fi
export TMPDIR=/tmp
mkdir -p "/home/$user"/{Desktop,Downloads,Documents}
if [[ $os == 2 ]]; then
    echo 'Refreshing Arch Linux ARM'
    sed -i -E 's/^CheckSpace/#CheckSpace/;s/^DownloadUser.*/# &/' /etc/pacman.conf
    echo 'Server = https://mi.us.mirror.archlinuxarm.org/$arch/$repo' >/etc/pacman.d/mirrorlist
    passwd -l alarm || :
    passwd -l root || :
    pacman-key --init
    pacman-key --populate archlinuxarm
    pacman -Syu --noconfirm libxcrypt-compat
    add(){ pacman -S --noconfirm --needed "$@"; }
else
    printf '#!/bin/sh\nexit 101\n' >/usr/sbin/policy-rc.d
    chmod 755 /usr/sbin/policy-rc.d
    # fewer fsync calls: unpacking thousands of files is much faster
    mkdir -p /etc/dpkg/dpkg.cfg.d; echo force-unsafe-io >/etc/dpkg/dpkg.cfg.d/luma
    echo 'APT::Sandbox::User "root"; Acquire::Retries "3";' >/etc/apt/apt.conf.d/90luma
    add(){ apt-get -y --no-install-recommends install "$@"; }
    if (( gui || mask )) || [[ -f /etc/luma/ssh || -f /etc/luma/gpu ]];then
        { grep -lF '$(dpkg' /etc/apt/sources.list.d/luma-*.list 2>/dev/null || :; } | xargs -r rm -f
        dpkg --configure -a
        apt-get -y -f install || echo 'Luma: some broken packages could not be repaired'
        echo 'Checking signed package indexes'
        apt-get update --error-on=any
        add ca-certificates
    fi
fi
if (( gui )); then
    echo 'Setting up X11'
    if [[ $os == 2 ]];then
        add python tigervnc xorg-xkbcomp xkeyboard-config dbus xorg-xset xorg-setxkbmap ttf-dejavu noto-fonts
    else
        add python3 dbus-x11 tigervnc-standalone-server x11-xkb-utils x11-xserver-utils xkb-data fonts-dejavu-core fonts-noto-core adwaita-icon-theme
    fi
    if [[ $gui == 1 ]];then
        echo 'Installing Luma'
        if [[ $os == 2 ]];then
            add openbox python-gobject python-cairo python-pillow python-xlib python-psutil gtk3 libwnck3 vte3 gtksourceview4 libnm thunar gvfs xorg-xinput playerctl zenity librsvg xz xdg-utils ristretto libpulse
        else
            add openbox python3-gi-cairo python3-pil python3-xlib python3-psutil gir1.2-gtk-3.0 gir1.2-wnck-3.0 gir1.2-pango-1.0 gir1.2-nm-1.0 gir1.2-gtksource-4 gir1.2-vte-2.91 librsvg2-common libglib2.0-bin thunar gvfs ristretto xinput playerctl zenity xz-utils xdg-utils pulseaudio-utils procps
        fi
        tar -xJf /tmp/luma.tar.xz -C / --no-same-owner
    elif [[ $gui == 2 ]];then
        add xfce4 xfce4-terminal
    elif [[ $gui == 5 ]];then
        add kde-plasma-desktop konsole dolphin
    else
        if [[ $os == 2 ]];then add lxde-common lxsession lxpanel pcmanfm openbox lxterminal;else add lxde-core lxterminal;fi
    fi
    if [[ $audio == 1 ]];then
        if [[ $os == 2 ]];then add pulseaudio;else add pulseaudio pulseaudio-utils;fi
    fi
fi
if [[ -f /etc/luma/ssh ]];then
    echo 'Installing the SSH server'
    if [[ $os == 2 ]];then add openssh;else add openssh-server;fi
fi
if [[ -f /etc/luma/gpu ]];then
    echo 'Installing GPU support'
    if [[ $os == 2 ]];then add mesa mesa-utils;else add libgl1-mesa-dri libglx-mesa0 mesa-utils;fi
fi
if (( mask ));then
    echo 'Installing your apps'
    failed=()
    if [[ $os != 2 ]] && ((mask & 3));then
        mkdir -p /etc/apt/keyrings; add curl
        if has 0;then
            if curl -fLsS --retry 5 --retry-all-errors https://packages.microsoft.com/keys/microsoft.asc -o /etc/apt/keyrings/luma-ms.asc &&
               echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/luma-ms.asc] https://packages.microsoft.com/repos/code stable main" >/etc/apt/sources.list.d/luma-code.list &&
               apt-get update --error-on=any && add code; then :; else
                failed+=("VS Code"); rm -f /etc/apt/sources.list.d/luma-code.list
            fi
        fi
        if has 1 && [[ $(dpkg --print-architecture) == *64 ]];then
            if ! { curl -fLsS --retry 5 --retry-all-errors https://dl.google.com/linux/direct/google-chrome-stable_current_$(dpkg --print-architecture).deb -o /tmp/chrome.deb && add /tmp/chrome.deb; };then failed+=("Google Chrome");fi
        fi
    fi
    if [[ $os == 2 ]];then packages=(code chromium vlc gimp git python libreoffice-fresh firefox)
    else packages=(code google-chrome-stable vlc gimp git python3 libreoffice-writer firefox-esr);fi
    for i in {2..7};do if has "$i";then add "${packages[$i]}" || failed+=("${packages[$i]}");fi; done
    if (( ${#failed[@]} ));then echo "Luma: these apps failed and can be retried from the App Store: ${failed[*]}"; dpkg --configure -a || :; fi
fi
if [[ $os == 2 ]];then pacman -Scc --noconfirm || :;else apt-get clean;fi
echo 'Environment ready'
