#!/bin/bash
set -eu
umask 077
gui=$1; mode=$2; geometry=$3; audio=$4; mem=$5
cd "$HOME"
export DISPLAY=:41 LANG=C.UTF-8 SHELL=/bin/bash TERM=xterm-256color
export XAUTHORITY=/tmp/authority XDG_RUNTIME_DIR=/tmp/runtime NO_AT_BRIDGE=1
export GDK_BACKEND=x11 GSETTINGS_BACKEND=memory GTK_USE_PORTAL=0
mkdir -p /tmp/.X11-unix /tmp/runtime
chmod 700 /tmp/runtime
if (( mem ));then ulimit -Sv "$((mem*1024))" || echo 'Limit unavailable' >&2;fi
if [[ -f /etc/luma/ssh ]];then
    if [[ -x /usr/sbin/sshd || -x /usr/bin/sshd ]];then
        sshd=$(command -v sshd || echo /usr/sbin/sshd); keys="$HOME/.luma-ssh"; mkdir -p "$keys"
        [[ -f $keys/host_ed25519 ]] || ssh-keygen -q -t ed25519 -N '' -f "$keys/host_ed25519"
        "$sshd" -f /dev/null -p 8022 -h "$keys/host_ed25519" -o PidFile=none -o UsePAM=no -o PermitRootLogin=no \
            -o PasswordAuthentication=yes -o StrictModes=no -o 'Subsystem sftp internal-sftp' -E "$keys/sshd.log" \
            || echo "Luma: SSH server did not start, see $keys/sshd.log" >&2
    else
        echo 'Luma: SSH is on but not installed. Press Repair container.' >&2
    fi
fi
if [[ $mode == bash ]];then
    unset DISPLAY
    export PS1='\[\033[38;5;79m\]\u\[\033[0m\]  \w \$ '
    exec /bin/bash --noprofile --norc -i
fi
exec 3>&1
exec 1>&2
dbus-uuidgen --ensure=/etc/machine-id || echo "Luma: machine-id unavailable"
# clear what an interrupted session left behind, or the new X server refuses to start
for p in /proc/[0-9]*; do
    c=$(tr '\0' ' ' 2>/dev/null <"$p/cmdline") || continue
    case $c in *Xtigervnc\ :41\ *|*Xvnc\ :41\ *|*unix\ socket=/tmp/luma-pulse*) echo "Luma: stopping leftover process ${p#/proc/}"; kill "${p#/proc/}" 2>/dev/null || true;; esac
done
sleep 0.5
rm -f /tmp/.X41-lock /tmp/.X11-unix/X41 /tmp/rfb /tmp/luma-pulse
export PULSE_SERVER=unix:/tmp/luma-pulse
if [[ $audio != 0 ]];then
    # system-bus warnings from PulseAudio are harmless here; keep them out of the app log
    pulseaudio 2>/tmp/luma-pulse.log --daemonize=no --exit-idle-time=-1 --disable-shm=yes --use-pid-file=no -n \
        -L 'module-native-protocol-unix socket=/tmp/luma-pulse auth-anonymous=1' \
        -L 'module-null-sink sink_name=luma rate=44100 channels=2' &
    for i in {1..40};do [[ -S /tmp/luma-pulse ]] && break;sleep .1;done
    if [[ $audio == 1 ]];then
        parec --raw --device=luma.monitor --format=s16le --rate=44100 --channels=2 --latency-msec=90 >&3 &
    fi
fi
glx=-extension; [[ -f /etc/luma/gpu && -S /tmp/.virgl ]] && glx=+extension
serverbin=$(command -v Xtigervnc || command -v Xvnc)
"$serverbin" "$DISPLAY" -geometry "$geometry" -depth 24 -dpi 104 -desktop Luma \
 -AlwaysShared -rfbport -1 -rfbunixpath /tmp/rfb -SecurityTypes None -auth "$XAUTHORITY" \
 -nolisten tcp -nolisten local -extension MIT-SHM "$glx" GLX -noreset &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
for i in {1..200}; do
 kill -0 "$server"
 if [[ -S /tmp/rfb && -S /tmp/.X11-unix/X41 ]]; then break; fi
 sleep 0.15
done
test -S /tmp/rfb
start_desktop(){
    if [[ $gui == 1 ]];then /usr/local/bin/start-luma
    elif [[ $gui == 2 ]];then dbus-run-session -- startxfce4
    elif [[ $gui == 5 ]];then KWIN_COMPOSE=N QT_QUICK_BACKEND=software LIBGL_ALWAYS_SOFTWARE=$([[ -n ${GALLIUM_DRIVER:-} ]] && echo 0 || echo 1) XDG_CURRENT_DESKTOP=KDE dbus-run-session -- startplasma-x11
    else dbus-run-session -- startlxde
    fi
}
if [[ -s /etc/luma/open ]];then
    app=$(cat /etc/luma/open); rm -f /etc/luma/open
    (sleep 6; $app) &
fi
if [[ $glx == +extension ]];then
    export GALLIUM_DRIVER=virpipe VTEST_SOCKET_NAME=/tmp/.virgl
    info=$(timeout 20 glxinfo -B 2>&1 || true)
    if grep -qi 'renderer string.*virgl' <<<"$info";then
        grep -i 'renderer string' <<<"$info"; echo 'Luma: GPU acceleration is on'
    else
        unset GALLIUM_DRIVER VTEST_SOCKET_NAME
        echo 'Luma: GPU test failed, using the CPU instead:'; tail -5 <<<"$info"
    fi
fi
rc=0
for try in 1 2 3; do
    rc=0; began=$SECONDS
    start_desktop || rc=$?
    ran=$((SECONDS-began))
    echo "Luma: desktop run $try ended, code $rc after ${ran}s"
    # a normal log out is a clean exit after the desktop has been up for a while
    if (( rc == 0 && ran >= 20 )); then break; fi
    (( rc )) || rc=1
    kill -0 "$server" 2>/dev/null || { echo 'Luma: X server stopped'; break; }
    sleep 1
done
echo "Luma: desktop exited with code $rc"
if (( rc ));then
    # Keep the X server alive so the viewer stays connected and errors stay readable.
    echo 'Luma: desktop failed, starting safe mode (see messages above)'
    if command -v openbox >/dev/null;then dbus-run-session -- openbox & sleep 1; fi
    for t in lxterminal xfce4-terminal luma-terminal xterm;do
        if command -v "$t" >/dev/null;then "$t" & break; fi
    done
    wait "$server"
fi
