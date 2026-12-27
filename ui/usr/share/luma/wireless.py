"""Native libnm Wi-Fi picker. No shell, CLI parameters or logs for credentials."""

import gi, uuid

gi.require_version("Gtk", "3.0")
gi.require_version("NM", "1.0")
from gi.repository import NM, GLib, Gtk
from visuals import row, btn, label, glyph

SEC = getattr(NM, "80211ApSecurityFlags")


def security(ap):
    flags = ap.get_rsn_flags() | ap.get_wpa_flags()
    if flags & SEC.KEY_MGMT_PSK:
        return "wpa-psk"
    if flags & SEC.KEY_MGMT_SAE:
        return "sae"
    if flags & SEC.KEY_MGMT_OWE:
        return "owe"
    if flags or int(ap.get_flags()) & 1:
        return "advanced"
    return "open"


def name(ap):
    return NM.utils_ssid_to_utf8(ap.get_ssid().get_data()) if ap.get_ssid() else ""


def profile(ap, mode, password):
    c = NM.SimpleConnection.new()
    spec = NM.SettingConnection.new()
    spec.props.id = name(ap)
    spec.props.uuid = str(uuid.uuid4())
    spec.props.type = "802-11-wireless"
    spec.add_permission("user", GLib.get_user_name(), None)
    c.add_setting(spec)
    radio = NM.SettingWireless.new()
    radio.props.ssid = ap.get_ssid()
    radio.props.mode = "infrastructure"
    c.add_setting(radio)
    if mode != "open":
        sec = NM.SettingWirelessSecurity.new()
        sec.props.key_mgmt = mode
        if mode != "owe":
            sec.props.psk = password
        c.add_setting(sec)
    return c


def strongest(aps, active):
    chosen = {}
    for ap in aps:
        if not ap.get_ssid() or not name(ap):
            continue
        key = (bytes(ap.get_ssid().get_data()), security(ap))
        old = chosen.get(key)
        if (
            old is None
            or ap == active
            or (old != active and ap.get_strength() > old.get_strength())
        ):
            chosen[key] = ap
    return sorted(
        chosen.values(), key=lambda ap: (ap != active, -ap.get_strength(), name(ap))
    )


class Wifi:
    def __init__(self, s):
        self.s = s
        self.t = t = s.tr
        self.client = self.device = None
        self.pending = None
        self.busy = False
        self.message = label(
            t("Looking for Wi-Fi…", "جارٍ البحث عن الشبكات…"), "sub", 40
        )
        self.button = btn(
            glyph("refresh-cw", 17, s.accent), self.scan, "tile", t("Refresh", "تحديث")
        )
        self.switch = Gtk.Switch()
        self.switch.set_sensitive(False)
        self.switch.set_valign(Gtk.Align.CENTER)
        self.switch.connect("state-set", self.toggle)
        bar = row(self.button, self.message)
        bar.pack_end(self.switch, False, False, 0)
        self.items = row(vertical=True, gap=6)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_height(min(300, max(130, s.H - 360)))
        sc.add(self.items)
        body = row(
            s.top(t("Wi-Fi networks", "شبكات Wi-Fi")),
            bar,
            sc,
            Gtk.Separator(),
            s.choice(
                "network",
                t("Saved & advanced connections", "الشبكات المحفوظة والمتقدمة"),
                lambda: s.external("nm-connection-editor"),
            ),
            s.choice(
                "settings",
                t("Connections & devices", "الاتصالات والأجهزة"),
                lambda: s.settings("devices"),
            ),
            vertical=True,
            gap=8,
        )
        s.sheet("wifi", body, 430, persistent=True)
        self.win = s.popup
        self.win.connect("focus-out-event", self.lost_focus)
        if getattr(s, "nm_client", None):
            self.client = s.nm_client
            self.start()
        else:
            NM.Client.new_async(None, self.ready, None)

    def lost_focus(self, *_):
        def check():
            if not self.busy and self.s.popup == self.win and not self.win.is_active():
                self.s.close()
            return False

        GLib.timeout_add(120, check)

    def ready(self, source, result, *_):
        if self.s.popup != self.win:
            return
        try:
            self.client = NM.Client.new_finish(result)
            self.s.nm_client = self.client
            self.start()
        except GLib.Error:
            self.message.set_text(
                self.t("NetworkManager unavailable", "خدمة الشبكة غير متاحة")
            )

    def start(self):
        self.scan()
        self.timer = GLib.timeout_add_seconds(3, self.refresh)
        self.win.connect("destroy", lambda *_: GLib.source_remove(self.timer))

    def toggle(self, widget, value):
        if self.client and self.client.wireless_get_enabled() != value:
            self.client.wireless_set_enabled(value)
            GLib.timeout_add(750, self.scan)
        return False

    def scan(self):
        if self.s.popup != self.win:
            return False
        if not self.client:
            NM.Client.new_async(None, self.ready, None)
            return False
        self.refresh()
        if self.device and self.client.wireless_get_enabled():
            self.device.request_scan_async(None, self.scanned, None)
        return False

    def scanned(self, device, result, *_):
        try:
            device.request_scan_finish(result)
        except GLib.Error:
            pass
        if self.win == self.s.popup:
            self.refresh()

    def refresh(self):
        if self.win != self.s.popup:
            return False
        if self.busy:
            return True
        c = self.client
        t = self.t
        devs = [
            d
            for d in c.get_devices()
            if isinstance(d, NM.DeviceWifi) and d.get_managed()
        ]
        self.device = dev = next(
            (d for d in devs if d.get_active_access_point()), devs[0] if devs else None
        )
        enabled = c.wireless_get_enabled()
        self.switch.set_sensitive(bool(dev and c.wireless_hardware_get_enabled()))
        self.switch.set_active(enabled)
        active = dev.get_active_access_point() if dev else None
        aps = strongest(dev.get_access_points(), active) if dev and enabled else []
        if not c.get_nm_running():
            message = t("NetworkManager unavailable", "خدمة الشبكة غير متاحة")
        elif not dev:
            message = t("No managed Wi-Fi adapter", "لا يوجد محوّل Wi-Fi مُدار")
        elif not c.wireless_hardware_get_enabled():
            message = t("Hardware switch is off", "مفتاح الجهاز مغلق")
        elif not enabled:
            message = t("Wi-Fi is off", "الشبكة اللاسلكية متوقفة")
        elif not aps:
            message = t("No nearby networks yet", "لا توجد شبكات قريبة حاليًا")
        elif active and dev.get_state() == NM.DeviceState.ACTIVATED:
            message = t("Connected · ", "متصل · ") + name(active)
        else:
            message = t("Available networks", "الشبكات المتاحة")
        if self.pending:
            state = self.pending.get_state()
            if state == NM.ActiveConnectionState.DEACTIVATED:
                self.pending = None
                self.failed()
            elif state == NM.ActiveConnectionState.ACTIVATED:
                self.pending = None
            else:
                message = t("Connecting…", "جارٍ الاتصال…")
        self.message.set_text(message)
        signature = [
            (a.get_path(), a.get_strength() // 10, a == active, security(a))
            for a in aps
        ]
        if signature == getattr(self, "last", None):
            return True
        self.last = signature
        for child in self.items.get_children():
            child.destroy()
        if not aps:
            box = row(
                glyph("wifi-off", 42, self.s.accent),
                label(
                    (
                        t("Wi-Fi unavailable", "لا تتوفر شبكات")
                        if not enabled or not dev
                        else t("No networks found", "لم يُعثر على شبكات")
                    ),
                    "strong",
                ),
                vertical=True,
                gap=14,
            )
            box.set_halign(Gtk.Align.CENTER)
            box.set_margin_top(55)
            self.items.add(box)
        for ap in aps:
            mode = security(ap)
            strength = int(ap.get_strength())
            symbol = (
                "wifi"
                if strength > 65
                else "wifi-high" if strength > 35 else "wifi-low"
            )
            title = row(glyph(symbol, 20, self.s.accent), label(name(ap), "strong", 23))
            title.pack_end(
                row(
                    label(f"{strength}%", "sub"),
                    glyph(
                        (
                            "check"
                            if active == ap
                            else "lock-keyhole" if mode != "open" else "globe"
                        ),
                        15,
                        self.s.fg,
                    ),
                ),
                False,
                False,
                0,
            )
            self.items.add(btn(title, lambda a=ap: self.join(a), "tile"))
        self.items.show_all()
        return True

    def join(self, ap):
        if self.busy:
            return
        c = self.client
        d = self.device
        t = self.t
        active = d.get_active_access_point() == ap
        saved = next(
            (p for p in d.get_available_connections() if ap.connection_valid(p)), None
        )
        mode = security(ap)
        if not active and not saved and mode == "advanced":
            return self.s.external("nm-connection-editor")
        dialog = Gtk.Dialog(title=name(ap), transient_for=self.win, modal=True)
        dialog.set_default_size(345, -1)
        dialog.add_buttons(
            t("Cancel", "إلغاء"),
            Gtk.ResponseType.CANCEL,
            t("Disconnect", "قطع الاتصال") if active else t("Connect", "اتصال"),
            Gtk.ResponseType.OK,
        )
        box = dialog.get_content_area()
        box.set_border_width(18)
        box.set_spacing(10)
        box.add(label(name(ap), "strong", 34))
        password = Gtk.Entry(
            visibility=False,
            activates_default=True,
            placeholder_text=t("Wi-Fi password", "كلمة مرور الشبكة"),
            input_purpose=Gtk.InputPurpose.PASSWORD,
        )
        remember = Gtk.CheckButton(label=t("Remember this network", "حفظ هذه الشبكة"))
        if not active and not saved:
            if mode in ("wpa-psk", "sae"):
                box.add(password)
            if mode == "open":
                box.add(
                    label(t("This network is unencrypted.", "هذه الشبكة غير مشفرة."))
                )
            box.add(remember)
        elif not active:
            box.add(label(t("Saved connection", "شبكة محفوظة")))
        dialog.set_default_response(
            Gtk.ResponseType.OK if not active else Gtk.ResponseType.CANCEL
        )
        dialog.show_all()
        self.busy = True
        try:
            if dialog.run() != Gtk.ResponseType.OK:
                self.busy = False
                return
            self.message.set_text(t("Updating connection…", "جارٍ تحديث الاتصال…"))
            if active:
                d.disconnect_async(None, self.done, "disconnect")
            elif saved:
                c.activate_connection_async(
                    saved, d, ap.get_path(), None, self.done, "activate_connection"
                )
            else:
                connection = profile(ap, mode, password.get_text())
                options = GLib.Variant(
                    "a{sv}",
                    {
                        "persist": GLib.Variant(
                            "s", "disk" if remember.get_active() else "memory"
                        )
                    },
                )
                c.add_and_activate_connection2(
                    connection,
                    d,
                    ap.get_path(),
                    options,
                    None,
                    self.done,
                    "add_and_activate_connection2",
                )
        except (TypeError, GLib.Error, ValueError):
            self.failed()
        finally:
            password.set_text("")
            dialog.destroy()

    def done(self, obj, result, method):
        try:
            reply = getattr(obj, method + "_finish")(result)
            if method != "disconnect":
                self.pending = (
                    reply[0] if method == "add_and_activate_connection2" else reply
                )
        except GLib.Error:
            return self.failed()
        if self.s.popup != self.win:
            return
        self.busy = False
        self.last = None
        self.s.poll()
        self.refresh()

    def failed(self):
        self.busy = False
        if self.s.popup != self.win:
            return
        dialog = Gtk.MessageDialog(
            transient_for=self.win,
            modal=True,
            buttons=Gtk.ButtonsType.CLOSE,
            message_type=Gtk.MessageType.WARNING,
            text=self.t(
                "Unable to connect. Check the network settings and password.",
                "تعذّر الاتصال. تحقق من الإعدادات وكلمة المرور.",
            ),
        )
        dialog.run()
        dialog.destroy()
