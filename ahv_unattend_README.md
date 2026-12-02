# ahv_unattend.py

Generates a Windows Sysprep **`unattend.xml`** for Nutanix AHV VM guest customization
(Prism: **Create VM → Guest Customization → Sysprep (Windows) → Custom Script**).

## Requirements

- Python 3.7 or newer (macOS, Linux, or Windows).
- No third-party packages today. The script checks its dependencies every time it runs and
  installs anything missing with `pip` (it tries a normal install, then `--user`, then
  `--user --break-system-packages`). If `pip` itself is missing it runs `ensurepip` first.
  To add a package later, put it in the `REQUIRED` dictionary at the top of the script,
  for example `REQUIRED = {"yaml": "PyYAML"}`.

## GUI version (`ahv_unattend_gui.py`)

A point-and-click builder for one job: build the XML and copy it into Prism. Options are on
the left, the XML preview on the right updates as you change them, and one button copies it.

> Keep the `ahv_unattend_screenshots` folder next to this README so the images below show.

### 1. Start the GUI

```bash
python3 ahv_unattend_gui.py
```

Keep `ahv_unattend.py` in the same folder; the GUI uses it to build the XML. Until the required
fields are filled in, a red warning shows under the preview.

![GUI at start, with a warning that the Administrator password is required](ahv_unattend_screenshots/01_start_warnings.png)

### 2. Fill in General

Enter the computer name (15 characters max) and Administrator password, then pick the time
zone, locale and architecture from the dropdowns. Organization, owner and product key are
optional. With nothing else set, the VM uses DHCP and stays in a workgroup.

![General section filled in, DHCP and no domain](ahv_unattend_screenshots/02_basic_dhcp.png)

### 3. Network (optional)

Pick the adapter name (`Ethernet` is the usual name with VirtIO drivers). Tick
**Use a static IPv4 address** to enable the IP, prefix and gateway fields, and **Set DNS
servers** to enable the DNS fields. The `Microsoft-Windows-TCPIP` and `DNS-Client` sections
appear in the preview.

![Static IP and DNS filled in, TCPIP and DNS-Client sections in the preview](ahv_unattend_screenshots/03_static_ip_dns.png)

### 4. Domain or workgroup

Choose **Domain** in the **Join** dropdown to show the domain fields: FQDN, optional NetBIOS
name, join account and password, and an optional OU. Choose **Workgroup (named)** to set a
workgroup name instead.

![Domain join fields filled in](ahv_unattend_screenshots/04_domain_join.png)

### 5. Access and first logon

**Enable Remote Desktop** turns on RDP and its firewall rule. Set an auto-logon count if you
want Windows to log on as Administrator automatically, and add first-logon commands, one per
line; they run in order. Scroll the preview to see the `AutoLogon` and `FirstLogonCommands`
sections.

![First-logon commands and the end of the XML preview](ahv_unattend_screenshots/05_first_logon_xml.png)

### 6. Copy the XML into Prism

Click **Copy to clipboard for Prism**. If anything required is missing, it tells you what to
fix instead of copying. Otherwise the XML goes to the clipboard and a green message confirms it.
Paste it into Prism: **Create VM → Guest Customization → Sysprep (Windows) → Custom Script**.
Nothing is saved to disk. To keep a file instead, use the command-line script with `-o`.

![Copy confirmation under the preview](ahv_unattend_screenshots/06_copied.png)

### Tkinter

The GUI needs Tk, which can't come from pip. At startup it checks for it and, if it's missing,
tries `brew install python-tk@<version>` on macOS or `apt-get`/`dnf` on Linux, then restarts.
The Python installer from python.org already includes Tk.

## Quick start (command line)

```bash
# DHCP, workgroup
python3 ahv_unattend.py --name WEB01 --admin-password 'P@ssw0rd!' -o unattend.xml

# Static IP + domain join + RDP + a first-logon command
python3 ahv_unattend.py --name SQL01 --admin-password 'P@ssw0rd!' \
  --ip 10.10.20.50/24 --gateway 10.10.20.1 --dns 10.10.20.10 10.10.20.11 \
  --dns-suffix corp.local \
  --domain corp.local --domain-user svc_join --domain-password 'Joinpass!' \
  --ou "OU=Servers,DC=corp,DC=local" --enable-rdp \
  --first-logon "powershell -Command Set-ExecutionPolicy RemoteSigned -Force" \
  -o SQL01.xml

# Print to the screen instead of a file
python3 ahv_unattend.py --name APP01 --admin-password 'P@ssw0rd!'
```

Then open the file, copy its contents, and paste them into the **Custom Script** box in Prism.

## Using a JSON config

Every option can come from a JSON file. Keys are the option names with `_` instead of `-`.
Anything you also pass on the command line overrides the file.

```json
{
  "name": "SQL01",
  "admin_password": "P@ssw0rd!",
  "timezone": "Eastern Standard Time",
  "ip": "10.10.20.50/24",
  "gateway": "10.10.20.1",
  "dns": ["10.10.20.10", "10.10.20.11"],
  "domain": "corp.local",
  "domain_user": "svc_join",
  "domain_password": "Joinpass!",
  "ou": "OU=Servers,DC=corp,DC=local",
  "enable_rdp": true,
  "first_logon": ["powershell -Command hostname"]
}
```

```bash
python3 ahv_unattend.py --config SQL01.json -o SQL01.xml
python3 ahv_unattend.py --config SQL01.json --name SQL02 --ip 10.10.20.51/24 -o SQL02.xml
```

## Options

| Option | Default | What it does |
|---|---|---|
| `--name` | *(required)* | Computer name, 15 characters max. `*` lets Windows pick a random name. |
| `--admin-password` | *(required)* | Local Administrator password. |
| `--org`, `--owner` | empty | Registered organization and owner. |
| `--timezone` | `Eastern Standard Time` | Windows time zone ID (list them with `tzutil /l`). |
| `--locale` | `en-US` | System, UI and user locale. |
| `--input-locale` | same as `--locale` | Keyboard, e.g. `0409:00000409`. |
| `--product-key` | none | Windows product key (leave out for KMS or eval). |
| `--arch` | `amd64` | `amd64`, `x86` or `arm64`. |
| `--nic` | `Ethernet` | Adapter name (or MAC) for static IP and DNS. |
| `--ip` | DHCP | Static IPv4 with prefix, e.g. `10.0.0.10/24`. Needs `--gateway`. |
| `--gateway` | none | Default gateway. |
| `--dns` | none | One or more DNS servers, in order. |
| `--dns-suffix` | none | Primary DNS suffix. |
| `--domain` | none | Domain FQDN to join. Needs `--domain-user` and `--domain-password`. |
| `--domain-netbios` | same as `--domain` | Domain for the join credentials, if different (e.g. `CORP`). |
| `--ou` | default Computers | Distinguished name of the OU for the computer object. |
| `--workgroup` | none | Workgroup to join instead of a domain. |
| `--enable-rdp` | off | Turns on Remote Desktop and its firewall rule. |
| `--autologon-count` | `0` | Log on automatically as Administrator this many times. |
| `--first-logon` | none | Commands run in order at first logon (turns on one auto-logon). |
| `--config` | none | JSON file with any of the options above. |
| `-o`, `--output` | screen | File to write. |

## What it generates

| Sysprep pass | Component | Settings |
|---|---|---|
| specialize | Microsoft-Windows-Shell-Setup | Computer name, org, owner, time zone, product key |
| specialize | Microsoft-Windows-TCPIP | Static IPv4 and default route (only with `--ip`) |
| specialize | Microsoft-Windows-DNS-Client | DNS servers and suffix (only with `--dns`) |
| specialize | Microsoft-Windows-UnattendedJoin | Domain join with OU, or workgroup |
| specialize | TerminalServices-LocalSessionManager, Networking-MPSSVC-Svc | RDP on and firewall group (only with `--enable-rdp`) |
| oobeSystem | Microsoft-Windows-International-Core | Locales |
| oobeSystem | Microsoft-Windows-Shell-Setup | Skips OOBE screens, sets the Administrator password, auto-logon, first-logon commands |

## Notes and tips

- **Passwords are in plain text** in the XML (`PlainText=true`), which is normal for unattend files.
  Treat each generated file as a secret and don't commit it to a repo.
- **The template image must be sysprepped.** Guest customization only applies to a VM cloned from
  a disk image that was generalized with `sysprep /generalize /oobe /shutdown`.
- **Adapter name:** with VirtIO drivers the first NIC is normally called `Ethernet`. If your image
  names it differently, check with `Get-NetAdapter` and pass `--nic`.
- **Domain join account:** use a least-privilege account that can only create computer objects
  in the target OU.
- **Computer name:** the computer name and the AHV VM name are separate. Keep them the same to
  avoid confusion.
- **Troubleshooting:** if a setting doesn't apply, check `C:\Windows\Panther\setupact.log` and
  `C:\Windows\Debug\NetSetup.log` (domain join) on the new VM.
