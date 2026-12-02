#!/usr/bin/env python3
"""
ahv_unattend.py - Generate a Windows Sysprep unattend.xml for Nutanix AHV
VM guest customization ("Guest Customization > Sysprep > Custom Script").

Covers: computer name, local Administrator password, org/owner, time zone,
locale, optional product key, optional static IPv4 + DNS, optional domain
join (with OU), RDP enable, auto-logon, and first-logon commands.

Usage examples
--------------
  # DHCP, workgroup
  python3 ahv_unattend.py --name WEB01 --admin-password 'P@ssw0rd!' -o unattend.xml

  # Static IP + domain join
  python3 ahv_unattend.py --name SQL01 --admin-password 'P@ssw0rd!' \
      --ip 10.10.20.50/24 --gateway 10.10.20.1 --dns 10.10.20.10 10.10.20.11 \
      --domain corp.local --domain-user svc_join --domain-password 'Joinpass!' \
      --ou "OU=Servers,DC=corp,DC=local" --enable-rdp \
      --first-logon "powershell -Command Set-ExecutionPolicy RemoteSigned -Force" \
      -o SQL01.xml

  # All settings from a JSON file (keys = long option names with _ instead of -)
  python3 ahv_unattend.py --config vm.json -o unattend.xml

Tip: In Prism, AHV can substitute the VM name for the computer name if you
leave --name as "*" (Windows then generates a random name). Passwords are
written in plain text (PlainText=true); treat the XML as a secret.
"""
import importlib
import subprocess
import sys

# ---------------------------------------------------------------------------
# Dependency bootstrap: runs before anything else. Add third-party packages to
# REQUIRED as {"import_name": "pip_name"}; missing ones are pip-installed
# automatically (falls back to --user, then --break-system-packages).
# ---------------------------------------------------------------------------
MIN_PYTHON = (3, 7)
REQUIRED = {}  # stdlib only today, e.g. {"yaml": "PyYAML"} if added later
STDLIB = ["argparse", "json", "xml.etree.ElementTree", "xml.dom.minidom"]


def ensure_dependencies():
    if sys.version_info < MIN_PYTHON:
        sys.exit("Python %d.%d+ is required (found %s)"
                 % (MIN_PYTHON + (sys.version.split()[0],)))
    for mod in STDLIB:
        try:
            importlib.import_module(mod)
        except ImportError:
            sys.exit("Standard library module '%s' is missing; reinstall Python." % mod)
    missing = []
    for mod, pkg in REQUIRED.items():
        try:
            importlib.import_module(mod)
        except ImportError:
            missing.append(pkg)
    if not missing:
        return
    print("Installing missing packages: %s" % ", ".join(missing), file=sys.stderr)
    try:
        importlib.import_module("pip")
    except ImportError:
        subprocess.call([sys.executable, "-m", "ensurepip", "--upgrade"])
    base = [sys.executable, "-m", "pip", "install", "--quiet"]
    for extra in ([], ["--user"], ["--user", "--break-system-packages"]):
        if subprocess.call(base + extra + missing) == 0:
            break
    else:
        sys.exit("Could not install: %s. Install them manually with pip." % ", ".join(missing))
    importlib.invalidate_caches()
    for mod in REQUIRED:
        importlib.import_module(mod)


ensure_dependencies()

import argparse
import json
import xml.dom.minidom as minidom
import xml.etree.ElementTree as ET

NS_UNATTEND = "urn:schemas-microsoft-com:unattend"
NS_WCM = "http://schemas.microsoft.com/WMIConfig/2002/State"
NS_XSI = "http://www.w3.org/2001/XMLSchema-instance"
WCM = "{%s}" % NS_WCM

ET.register_namespace("", NS_UNATTEND)
ET.register_namespace("wcm", NS_WCM)
ET.register_namespace("xsi", NS_XSI)


def q(tag):
    return "{%s}%s" % (NS_UNATTEND, tag)


def sub(parent, tag, text=None, **attrs):
    el = ET.SubElement(parent, q(tag))
    for k, v in attrs.items():
        el.set(k, v)
    if text is not None:
        el.text = str(text)
    return el


def component(settings, name, arch):
    return sub(settings, "component", name=name, processorArchitecture=arch,
               publicKeyToken="31bf3856ad364e35", language="neutral",
               versionScope="nonSxS")


def password(parent, tag, value):
    p = sub(parent, tag)
    sub(p, "Value", value)
    sub(p, "PlainText", "true")
    return p


def build(a):
    root = ET.Element(q("unattend"))

    # ---------------- specialize pass ----------------
    spec = sub(root, "settings", **{"pass": "specialize"})

    shell = component(spec, "Microsoft-Windows-Shell-Setup", a.arch)
    sub(shell, "ComputerName", a.name)
    if a.org:
        sub(shell, "RegisteredOrganization", a.org)
    if a.owner:
        sub(shell, "RegisteredOwner", a.owner)
    sub(shell, "TimeZone", a.timezone)
    if a.product_key:
        sub(shell, "ProductKey", a.product_key)

    if a.ip:
        if not a.gateway:
            sys.exit("--gateway is required with --ip")
        tcp = component(spec, "Microsoft-Windows-TCPIP", a.arch)
        ifs = sub(tcp, "Interfaces")
        iface = sub(ifs, "Interface", **{WCM + "action": "add"})
        v4 = sub(iface, "Ipv4Settings")
        sub(v4, "DhcpEnabled", "false")
        sub(iface, "Identifier", a.nic)
        ips = sub(iface, "UnicastIpAddresses")
        sub(ips, "IpAddress", a.ip, **{WCM + "action": "add", WCM + "keyValue": "1"})
        routes = sub(iface, "Routes")
        r = sub(routes, "Route", **{WCM + "action": "add"})
        sub(r, "Identifier", "0")
        sub(r, "Prefix", "0.0.0.0/0")
        sub(r, "NextHopAddress", a.gateway)

    if a.dns:
        dnsc = component(spec, "Microsoft-Windows-DNS-Client", a.arch)
        if a.dns_suffix:
            sub(dnsc, "DNSDomain", a.dns_suffix)
        ifs = sub(dnsc, "Interfaces")
        iface = sub(ifs, "Interface", **{WCM + "action": "add"})
        sub(iface, "Identifier", a.nic)
        order = sub(iface, "DNSServerSearchOrder")
        for i, d in enumerate(a.dns, 1):
            sub(order, "IpAddress", d, **{WCM + "action": "add", WCM + "keyValue": str(i)})

    if a.domain:
        if not (a.domain_user and a.domain_password):
            sys.exit("--domain-user and --domain-password are required with --domain")
        join = component(spec, "Microsoft-Windows-UnattendedJoin", a.arch)
        ident = sub(join, "Identification")
        cred = sub(ident, "Credentials")
        sub(cred, "Domain", a.domain_netbios or a.domain)
        sub(cred, "Username", a.domain_user)
        sub(cred, "Password", a.domain_password)
        sub(ident, "JoinDomain", a.domain)
        if a.ou:
            sub(ident, "MachineObjectOU", a.ou)
    elif a.workgroup:
        join = component(spec, "Microsoft-Windows-UnattendedJoin", a.arch)
        ident = sub(join, "Identification")
        sub(ident, "JoinWorkgroup", a.workgroup)

    if a.enable_rdp:
        ts = component(spec, "Microsoft-Windows-TerminalServices-LocalSessionManager", a.arch)
        sub(ts, "fDenyTSConnections", "false")
        fw = component(spec, "Networking-MPSSVC-Svc", a.arch)
        groups = sub(fw, "FirewallGroups")
        g = sub(groups, "FirewallGroup", **{WCM + "action": "add", WCM + "keyValue": "RemoteDesktop"})
        sub(g, "Active", "true")
        sub(g, "Group", "Remote Desktop")
        sub(g, "Profile", "all")

    # ---------------- oobeSystem pass ----------------
    oobe = sub(root, "settings", **{"pass": "oobeSystem"})

    intl = component(oobe, "Microsoft-Windows-International-Core", a.arch)
    sub(intl, "InputLocale", a.input_locale or a.locale)
    sub(intl, "SystemLocale", a.locale)
    sub(intl, "UILanguage", a.locale)
    sub(intl, "UserLocale", a.locale)

    shell2 = component(oobe, "Microsoft-Windows-Shell-Setup", a.arch)
    o = sub(shell2, "OOBE")
    sub(o, "HideEULAPage", "true")
    sub(o, "HideLocalAccountScreen", "true")
    sub(o, "HideOEMRegistrationScreen", "true")
    sub(o, "HideOnlineAccountScreens", "true")
    sub(o, "HideWirelessSetupInOOBE", "true")
    sub(o, "NetworkLocation", "Work")
    sub(o, "ProtectYourPC", "3")
    ua = sub(shell2, "UserAccounts")
    password(ua, "AdministratorPassword", a.admin_password)

    if a.autologon_count > 0 or a.first_logon:
        al = sub(shell2, "AutoLogon")
        password(al, "Password", a.admin_password)
        sub(al, "Enabled", "true")
        sub(al, "LogonCount", max(a.autologon_count, 1))
        sub(al, "Username", "Administrator")

    if a.first_logon:
        flc = sub(shell2, "FirstLogonCommands")
        for i, cmd in enumerate(a.first_logon, 1):
            sc = sub(flc, "SynchronousCommand", **{WCM + "action": "add"})
            sub(sc, "Order", str(i))
            sub(sc, "CommandLine", cmd)
            sub(sc, "Description", "FirstLogon %d" % i)

    sub(shell2, "TimeZone", a.timezone)

    raw = ET.tostring(root, encoding="utf-8")
    return minidom.parseString(raw).toprettyxml(indent="  ", encoding="utf-8").decode()


def parse(argv=None):
    p = argparse.ArgumentParser(description="Generate AHV Sysprep unattend.xml")
    p.add_argument("--config", help="JSON file with any of the options below")
    p.add_argument("--name", help="Computer name (max 15 chars, '*' = random)")
    p.add_argument("--admin-password", help="Local Administrator password")
    p.add_argument("--org", default="")
    p.add_argument("--owner", default="")
    p.add_argument("--timezone", default="Eastern Standard Time",
                   help="Windows time zone ID (tzutil /l), default Eastern Standard Time")
    p.add_argument("--locale", default="en-US")
    p.add_argument("--input-locale", default=None, help="e.g. 0409:00000409; default = --locale")
    p.add_argument("--product-key", default=None)
    p.add_argument("--arch", default="amd64", choices=["amd64", "x86", "arm64"])
    p.add_argument("--nic", default="Ethernet", help="NIC name/MAC for static IP (default 'Ethernet')")
    p.add_argument("--ip", help="Static IPv4 with prefix, e.g. 10.0.0.10/24 (omit for DHCP)")
    p.add_argument("--gateway")
    p.add_argument("--dns", nargs="*", default=[])
    p.add_argument("--dns-suffix")
    p.add_argument("--domain", help="FQDN to join, e.g. corp.local")
    p.add_argument("--domain-netbios", help="Credential domain if different (e.g. CORP)")
    p.add_argument("--domain-user")
    p.add_argument("--domain-password")
    p.add_argument("--ou", help="Distinguished name of target OU")
    p.add_argument("--workgroup", default=None)
    p.add_argument("--enable-rdp", action="store_true")
    p.add_argument("--autologon-count", type=int, default=0)
    p.add_argument("--first-logon", nargs="*", default=[], help="Commands run at first logon, in order")
    p.add_argument("-o", "--output", help="Output file (default stdout)")
    a = p.parse_args(argv)

    if a.config:
        with open(a.config) as f:
            cfg = json.load(f)
        for k, v in cfg.items():
            k = k.replace("-", "_")
            if not hasattr(a, k):
                sys.exit("Unknown config key: %s" % k)
            # CLI values win; config fills anything left at its default
            if getattr(a, k) == p.get_default(k):
                setattr(a, k, v)

    if not a.name or not a.admin_password:
        p.error("--name and --admin-password are required (CLI or --config)")
    if a.name != "*" and len(a.name) > 15:
        p.error("Computer name must be 15 characters or fewer")
    return a


def main():
    a = parse()
    xml = build(a)
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(xml)
        print("Wrote %s" % a.output, file=sys.stderr)
    else:
        sys.stdout.write(xml)


if __name__ == "__main__":
    main()
