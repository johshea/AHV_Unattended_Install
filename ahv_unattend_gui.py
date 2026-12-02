#!/usr/bin/env python3
"""
ahv_unattend_gui.py - Point-and-click builder for AHV Sysprep unattend.xml.

Options on the left (dropdowns, checkboxes, fields), live XML preview on the
right, and one button that copies the XML to the clipboard so you can paste it
into Prism: Create VM > Guest Customization > Sysprep (Windows) > Custom Script.
Nothing is written to disk.

Needs ahv_unattend.py in the same folder. Run:  python3 ahv_unattend_gui.py
"""
import os
import shutil
import subprocess
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


# --------------------------------------------------------------------------
# Dependency bootstrap. tkinter ships with Python but some installs (Homebrew
# on macOS, minimal Linux) leave it out and it can't come from pip.
# --------------------------------------------------------------------------
def ensure_tk():
    try:
        import tkinter  # noqa: F401
        return
    except ImportError:
        pass
    ver = "%d.%d" % sys.version_info[:2]
    tries = []
    if sys.platform == "darwin" and shutil.which("brew"):
        tries.append(["brew", "install", "python-tk@" + ver])
    elif sys.platform.startswith("linux"):
        if shutil.which("apt-get"):
            tries.append(["sudo", "apt-get", "install", "-y", "python3-tk"])
        elif shutil.which("dnf"):
            tries.append(["sudo", "dnf", "install", "-y", "python3-tkinter"])
    for cmd in tries:
        print("tkinter missing, running: %s" % " ".join(cmd), file=sys.stderr)
        if subprocess.call(cmd) == 0:
            os.execv(sys.executable, [sys.executable] + sys.argv)  # restart with Tk
    sys.exit("tkinter is not available. On macOS install Python from python.org "
             "(includes Tk) or run 'brew install python-tk@%s'; on Linux install "
             "python3-tk." % ver)


ensure_tk()

if not os.path.exists(os.path.join(HERE, "ahv_unattend.py")):
    sys.exit("ahv_unattend.py must be in the same folder as this GUI.")

import tkinter as tk                              # noqa: E402
from tkinter import ttk, messagebox   # noqa: E402
import ahv_unattend                               # noqa: E402  (runs its own dependency check)

TIMEZONES = [
    "Eastern Standard Time", "Central Standard Time", "Mountain Standard Time",
    "US Mountain Standard Time", "Pacific Standard Time", "Alaskan Standard Time",
    "Hawaiian Standard Time", "Atlantic Standard Time", "UTC", "GMT Standard Time",
    "W. Europe Standard Time", "Central Europe Standard Time", "Romance Standard Time",
    "E. Europe Standard Time", "India Standard Time", "China Standard Time",
    "Singapore Standard Time", "Tokyo Standard Time", "Korea Standard Time",
    "AUS Eastern Standard Time", "E. South America Standard Time",
    "Mexico Standard Time", "Canada Central Standard Time",
]
LOCALES = ["en-US", "en-GB", "en-CA", "en-AU", "en-IN", "fr-FR", "fr-CA", "de-DE",
           "es-ES", "es-MX", "it-IT", "pt-BR", "ja-JP", "zh-CN", "ko-KR", "nl-NL"]
ARCHES = ["amd64", "arm64", "x86"]
PREFIXES = [str(i) for i in range(8, 33)]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("AHV Sysprep unattend.xml Builder")
        self.geometry("1280x800")
        self.minsize(1000, 600)
        self.v = {}
        self._build_ui()
        self.refresh()

    # ---------- variables ----------
    def var(self, key, default="", kind=tk.StringVar):
        v = kind(value=default)
        v.trace_add("write", lambda *_: self.refresh())
        self.v[key] = v
        return v

    # ---------- layout ----------
    def _build_ui(self):
        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True)

        # Left: scrollable options
        left = ttk.Frame(pw)
        canvas = tk.Canvas(left, highlightthickness=0, width=470)
        sb = ttk.Scrollbar(left, orient="vertical", command=canvas.yview)
        self.form = ttk.Frame(canvas, padding=8)
        self.form.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.form, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-e.delta / (1 if sys.platform == "darwin" else 120)), "units"))
        pw.add(left, weight=1)

        # Right: XML preview
        right = ttk.Frame(pw, padding=(4, 8, 8, 8))
        ttk.Label(right, text="unattend.xml preview", font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
        txtf = ttk.Frame(right)
        txtf.pack(fill="both", expand=True, pady=4)
        self.xml = tk.Text(txtf, wrap="none", font=("Menlo" if sys.platform == "darwin" else "Courier", 11))
        ys = ttk.Scrollbar(txtf, orient="vertical", command=self.xml.yview)
        xs = ttk.Scrollbar(txtf, orient="horizontal", command=self.xml.xview)
        self.xml.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.xml.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        txtf.rowconfigure(0, weight=1)
        txtf.columnconfigure(0, weight=1)
        style = ttk.Style(self)
        style.configure("Big.TButton", font=("TkDefaultFont", 13, "bold"), padding=(10, 8))
        ttk.Button(right, text="Copy to clipboard for Prism", style="Big.TButton",
                   command=self.copy_xml).pack(fill="x")
        self.status = ttk.Label(right, text="", foreground="#b00020")
        self.status.pack(anchor="w", pady=(4, 0))
        pw.add(right, weight=2)

        self._build_options()

    def section(self, title):
        f = ttk.LabelFrame(self.form, text=title, padding=8)
        f.pack(fill="x", pady=5)
        f.columnconfigure(1, weight=1)
        return f

    def row(self, f, label, widget_fn, r):
        ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", padx=(0, 8), pady=2)
        lab = f.grid_slaves(row=r, column=0)[0]
        w = widget_fn(f)
        w.grid(row=r, column=1, sticky="ew", pady=2)
        lab._row = w._row = r
        return w

    def entry(self, key, default="", show=None):
        return lambda f: ttk.Entry(f, textvariable=self.var(key, default), show=show or "")

    def combo(self, key, values, default, editable=True):
        return lambda f: ttk.Combobox(f, textvariable=self.var(key, default), values=values,
                                      state="normal" if editable else "readonly")

    def check(self, f, key, text, r, default=False, toggles=None):
        v = self.var(key, default, tk.BooleanVar)
        if toggles is not None:
            v.trace_add("write", lambda *_: self.toggle(v, toggles))
        cb = ttk.Checkbutton(f, text=text, variable=v)
        cb.grid(row=r, column=0, columnspan=2, sticky="w", pady=2)
        return v

    def toggle(self, v, frame):
        for child in frame.winfo_children():
            try:
                child.state(["!disabled"] if v.get() else ["disabled"])
            except (tk.TclError, AttributeError):
                pass

    def _build_options(self):
        g = self.section("General")
        self.row(g, "Computer name", self.entry("name", "WIN-VM01"), 0)
        self.row(g, "Administrator password", self.entry("admin_password", "", "*"), 1)
        self.row(g, "Organization", self.entry("org"), 2)
        self.row(g, "Owner", self.entry("owner"), 3)
        self.row(g, "Time zone", self.combo("timezone", TIMEZONES, "Eastern Standard Time"), 4)
        self.row(g, "Locale", self.combo("locale", LOCALES, "en-US"), 5)
        self.row(g, "Architecture", self.combo("arch", ARCHES, "amd64", editable=False), 6)
        self.row(g, "Product key (optional)", self.entry("product_key"), 7)

        n = self.section("Network")
        self.row(n, "Adapter name", self.combo("nic", ["Ethernet", "Ethernet 2", "Ethernet0"], "Ethernet"), 0)
        sf = ttk.Frame(n)
        self.check(n, "static", "Use a static IPv4 address (otherwise DHCP)", 1, toggles=sf)
        sf.grid(row=2, column=0, columnspan=2, sticky="ew")
        sf.columnconfigure(1, weight=1)
        self.row(sf, "IP address", self.entry("ip_addr", "10.0.0.10"), 0)
        self.row(sf, "Prefix length", self.combo("prefix", PREFIXES, "24", editable=False), 1)
        self.row(sf, "Gateway", self.entry("gateway", "10.0.0.1"), 2)
        df = ttk.Frame(n)
        self.check(n, "use_dns", "Set DNS servers", 3, toggles=df)
        df.grid(row=4, column=0, columnspan=2, sticky="ew")
        df.columnconfigure(1, weight=1)
        self.row(df, "Primary DNS", self.entry("dns1", "10.0.0.2"), 0)
        self.row(df, "Secondary DNS", self.entry("dns2"), 1)
        self.row(df, "DNS suffix", self.entry("dns_suffix"), 2)

        d = self.section("Domain / Workgroup")
        self.row(d, "Join", self.combo("join", ["Workgroup (none)", "Workgroup (named)", "Domain"],
                                         "Workgroup (none)", editable=False), 0)
        self.join_frame = ttk.Frame(d)
        self.join_frame.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.join_frame.columnconfigure(1, weight=1)
        self.row(self.join_frame, "Workgroup name", self.entry("workgroup", "WORKGROUP"), 0)
        self.row(self.join_frame, "Domain FQDN", self.entry("domain", "corp.local"), 1)
        self.row(self.join_frame, "NetBIOS domain (opt.)", self.entry("domain_netbios"), 2)
        self.row(self.join_frame, "Join account", self.entry("domain_user"), 3)
        self.row(self.join_frame, "Join password", self.entry("domain_password", "", "*"), 4)
        self.row(self.join_frame, "OU (optional)", self.entry("ou"), 5)

        a = self.section("Access and first logon")
        self.check(a, "enable_rdp", "Enable Remote Desktop (and firewall rule)", 0, default=True)
        self.row(a, "Auto-logon count", lambda f: ttk.Spinbox(f, from_=0, to=10, width=5,
                 textvariable=self.var("autologon_count", "0")), 1)
        ttk.Label(a, text="First-logon commands (one per line)").grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 2))
        self.cmds = tk.Text(a, height=5, width=50, font=("TkFixedFont", 10))
        self.cmds.grid(row=3, column=0, columnspan=2, sticky="ew")
        self.cmds.bind("<<Modified>>", self._cmds_changed)

        # initial enabled/disabled states
        self.toggle(self.v["static"], sf)
        self.toggle(self.v["use_dns"], df)

    def _cmds_changed(self, _):
        self.cmds.edit_modified(False)
        self.refresh()

    # ---------- options -> namespace ----------
    def gather(self):
        g = lambda k: self.v[k].get().strip() if isinstance(self.v[k].get(), str) else self.v[k].get()
        errors = []
        name = g("name")
        if not name:
            errors.append("Computer name is required.")
        elif name != "*" and len(name) > 15:
            errors.append("Computer name must be 15 characters or fewer.")
        if not g("admin_password"):
            errors.append("Administrator password is required.")
        ip = gw = None
        if g("static"):
            ip = "%s/%s" % (g("ip_addr"), g("prefix"))
            gw = g("gateway")
            if not g("ip_addr") or not gw:
                errors.append("Static IP needs an address and gateway.")
        dns = [x for x in (g("dns1"), g("dns2")) if x] if g("use_dns") else []
        join = g("join")
        domain = workgroup = None
        if join == "Domain":
            domain = g("domain")
            if not (domain and g("domain_user") and g("domain_password")):
                errors.append("Domain join needs the domain, join account and password.")
        elif join == "Workgroup (named)":
            workgroup = g("workgroup") or "WORKGROUP"
        try:
            alc = int(g("autologon_count") or 0)
        except ValueError:
            alc = 0
            errors.append("Auto-logon count must be a number.")
        cmds = [c.strip() for c in self.cmds.get("1.0", "end").splitlines() if c.strip()]
        ns = SimpleNamespace(
            name=name, admin_password=g("admin_password"), org=g("org"), owner=g("owner"),
            timezone=g("timezone"), locale=g("locale"), input_locale=None,
            product_key=g("product_key") or None, arch=g("arch"), nic=g("nic") or "Ethernet",
            ip=ip, gateway=gw, dns=dns, dns_suffix=(g("dns_suffix") or None) if g("use_dns") else None,
            domain=domain, domain_netbios=g("domain_netbios") or None,
            domain_user=g("domain_user"), domain_password=g("domain_password"),
            ou=g("ou") or None, workgroup=workgroup, enable_rdp=g("enable_rdp"),
            autologon_count=alc, first_logon=cmds)
        return ns, errors

    def refresh(self):
        if not hasattr(self, "xml") or not hasattr(self, "cmds"):
            return
        # show only relevant join fields
        join = self.v["join"].get()
        for child in self.join_frame.winfo_children():
            r = getattr(child, "_row", 0)
            show = (join == "Workgroup (named)" and r == 0) or (join == "Domain" and r >= 1)
            if show:
                child.grid()
            else:
                child.grid_remove()
        ns, errors = self.gather()
        try:
            out = ahv_unattend.build(ns)
        except SystemExit as e:
            out, errors = "", errors + [str(e)]
        self.xml.configure(state="normal")
        self.xml.delete("1.0", "end")
        self.xml.insert("1.0", out)
        self.xml.configure(state="disabled")
        self.status.configure(text="  ".join("! " + e for e in errors))
        self._errors = errors

    # ---------- actions ----------
    def current_xml(self):
        return self.xml.get("1.0", "end").strip() + "\n"

    def copy_xml(self):
        if self._errors:
            messagebox.showwarning("Not ready", "Fix these first:\n\n" + "\n".join(self._errors))
            return
        self.update()  # make sure the preview is current
        self.clipboard_clear()
        self.clipboard_append(self.current_xml())
        self.status.configure(text="Copied to clipboard. Paste it into Prism's Custom Script box.",
                              foreground="#1b5e20")
        self.after(3000, lambda: self.status.configure(foreground="#b00020") or self.refresh())


if __name__ == "__main__":
    App().mainloop()
