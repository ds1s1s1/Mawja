<div align="center">

**English** &middot; [العربية](README.ar.md)

</div>

<h1 align="center">Mawja </h1>

<p align="center">
  <b>Band and cell locking for 4G/5G home routers.</b><br>
  A Windows app and an Android app for Huawei, Brovi, TP-Link and ZTE routers: lock bands and towers, watch live CA/EN-DC RF telemetry, run speed tests and keep your ping stable. In English, Arabic and Spanish.
</p>

<p align="center">
  <a href="https://github.com/ds1s1s1/Mawja/releases/latest">Download</a> ·
  <a href="#installation">Install</a> ·
  <a href="#features">Features</a> ·
  <a href="#supported-routers">Supported routers</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#faq">FAQ</a> ·
  <a href="#building-from-source">Build</a>
</p>

<p align="center">
  <a href="https://github.com/ds1s1s1/Mawja/actions/workflows/ci.yml"><img alt="ci" src="https://img.shields.io/github/actions/workflow/status/ds1s1s1/Mawja/ci.yml?branch=main&label=ci&logo=github"></a>
  <a href="https://github.com/ds1s1s1/Mawja/releases/latest"><img alt="release" src="https://img.shields.io/github/v/release/ds1s1s1/Mawja?label=release&color=orange"></a>
  <a href="https://github.com/ds1s1s1/Mawja/releases"><img alt="downloads" src="https://img.shields.io/github/downloads/ds1s1s1/Mawja/total?label=downloads&color=brightgreen"></a>
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/github/license/ds1s1s1/Mawja?color=green"></a>
  <img alt="platform" src="https://img.shields.io/badge/platform-Windows%20%7C%20Android-0078D4">
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="languages" src="https://img.shields.io/badge/languages-English%20%7C%20العربية%20%7C%20Español-8b5cf6">
</p>

<p align="center">
  <a href="https://ds1s1s1.github.io/Mawja/"><b>Website &amp; guides</b></a> ·
  <a href="https://ds1s1s1.github.io/Mawja/band-lock.html">Band lock guide</a> ·
  <a href="https://ds1s1s1.github.io/Mawja/high-ping.html">High ping checks</a> ·
  <a href="https://ds1s1s1.github.io/Mawja/supported-routers.html">Router matrix</a>
</p>

<p align="center">
  <img src="docs/img/en-bands.png" width="800" alt="Band lock screen, demo data">
</p>

> [!NOTE]
> Manual band lock, cell lock (where supported), and tower scan work with **any 4G/5G band your router firmware supports worldwide**. Built-in presets cover common **EU/UK, Asia, North America, and Middle East** combinations. Field testing of carrier-specific presets was done on Saudi networks (STC, Mobily, Zain); if you test on another carrier, please open an issue with your results.

## Features

**Bands and towers**

- **Band locking**: lock any mix of 4G and 5G bands your router supports, or pick a ready-made combination. You can save your own.
- **Safe-Lock**: if the router gets no connection after a lock, the bands it had before are put back.
- **Tower scan**: tries each band where you are and ranks them by signal and congestion. You can stop it at any time and your bands come back.
- **Cell lock**: pin the router to one cell (PCI + EARFCN) so it stops hopping to a busy one, where the firmware allows it
- **CA test and native band scan** on TP-Link: checks whether your line really gets carrier aggregation and locks the best 4G + 5G bands
- **Auto optimizer**: finds the most stable band for gaming or the fastest one for downloads

**Watching the connection**

- **Live signal**: RSRP, SINR, RSRQ, carriers, modulation, tower number and current throughput, refreshed on its own. If the router drops off, the app reconnects by itself.
- **Monitor tab**: charts of signal, ping and data rate for the last hour, day, week or month, the best hours for ping, the cells you were on and a list of outages. Exports to Excel.
- **Data usage**: today and this month, with a warning when you get close to your plan
- **Mini window**: the main numbers in a small window that stays on top of your game
- **Antenna alignment**: a live meter with a beep that gets higher as the signal improves

**Guards and automation**

- Put the band lock back if the router drops it, bring 5G back when it falls to 4G, reconnect when ping gets too high
- **Internet guard**: when the internet stops, reconnect to the tower, and reboot the router if that isn't enough (off by default)
- **Schedule**: lock a set of bands, go back to automatic, reconnect or reboot at the times and days you choose
- Tray icon, start with Windows and Windows notifications
- **Command line** for scripts and the Windows Task Scheduler, see [below](#command-line)

**The rest**

- **Speed tests**: multi-connection download and upload, and a bufferbloat test (ping while the line is busy)
- **Devices**: who is connected to the router
- **SIM, SMS and USSD**: PIN/PUK unlock, read, send and delete messages, run codes such as balance checks
- **Gaming**: DMZ/UPnP on the router, DNS presets and TCP tweaks on Windows
- **Profiles**: save several routers. Passwords and PINs are encrypted with Windows DPAPI.
- **Backup**: save your settings to a file and load them on another PC. Passwords and PINs are left out.
- **Three languages**: English, Arabic and Spanish

There is also a [phone version](mobile) for Android and iOS, built with Flutter. It covers the signal, band lock, Safe-Lock, SMS and network tests, but the guards only run while it is open.

## Supported routers

| Brand | Models | Default IP |
| --- | --- | --- |
| TP-Link | Archer NX600, NX200 / NX210, NX510v, Deco X50-5G, MR600 / MR400 | `192.168.1.1` |
| Brovi | H155-383, H153-381, H155-381, H155-382, H158-381 | `192.168.8.1` |
| Huawei | H138-380 (CPE Pro 3), H122-373 (CPE Pro 2), H112-370 / H112-372 (CPE Pro), H312-371, B818-263, B628 / B535 / B715 | `192.168.8.1` |
| ZTE | MC801A, MC888 / MC888 Pro, MC889, MU5001 / MU5120 | `192.168.0.1` |

Not every feature is available on every model, and the app hides or disables what your router can't do:

| | TP-Link | Huawei / Brovi | ZTE |
| --- | :---: | :---: | :---: |
| Band lock, SMS, connected devices | yes | yes | yes |
| Native band scan, CA test | yes | no | no |
| Cell lock | no | if the firmware allows it | yes |
| USSD | no | yes | no |
| SIM PIN/PUK, DMZ/UPnP | no | yes | yes |

On Huawei and Brovi the app asks the router which kind of lock its firmware has. Newer firmware can lock 4G bands, 5G bands and cells. Older firmware can lock 4G bands only, and the app tells you when 5G bands were left out.

The Huawei and ZTE parts follow the public protocol work of other projects and haven't been tried on every model in the list. If something doesn't work on yours, please open an issue.

## Installation

### Download (Standalone Portable `.exe`)

1. Get `Mawja.exe` from the [latest release](https://github.com/ds1s1s1/Mawja/releases/latest).
2. Run it. It is a single file and there is nothing to install.

The Android app is `Mawja.apk` in the same release. Android asks you to allow installing apps from outside the store the first time. You can also track automatic Android updates in **Obtainium** using [`docs/obtainium.json`](https://ds1s1s1.github.io/Mawja/obtainium.json).

### Scoop (Windows)

```powershell
scoop bucket add ds1s1s1 https://github.com/ds1s1s1/scoop-bucket
scoop install mawja
```

> [!NOTE]
> The exe isn't code-signed yet, so Windows SmartScreen may warn you the first time. Click **More info** and then **Run anyway**. Some antivirus tools also flag PyInstaller apps by mistake; you can always verify `SHA256SUMS.txt` or [build it yourself](#building-from-source).

### From source

Requires Python 3.10 or newer and Node.js 20 or newer (for the interface).

```sh
git clone https://github.com/ds1s1s1/Mawja
cd Mawja
py -m pip install -r requirements.txt
cd ui
npm ci
npm run build
cd ..
py run.py
```

## Usage

1. Pick your router in **Model**. The IP is filled in for you.
2. Type the router's admin password (the one for its web page) and press **Connect**.
3. Lock bands in **Bands & CA**, or let **Tower scan** and the **Auto optimizer** find good ones for you.
4. Press **Save** to keep the router as a profile for next time.

If a lock leaves you without internet, press **Remove the lock** in **Bands & CA** and the router goes back to choosing bands by itself.

The **Help** tab has an assistant that reads your signal, explains what's going on and can apply a suggested fix in one click.

### Command line

The same program runs single commands without opening a window. It uses the router you connected to last, or the profile you name.

```sh
Mawja.exe status
Mawja.exe lock B3 B1 n78
Mawja.exe auto
Mawja.exe speedtest --json
Mawja.exe reboot --profile "Home"
```

The commands are `status`, `lock`, `auto`, `reattach`, `reboot`, `speedtest` and `profiles`. From source, use `py run.py status` and so on.

## FAQ

<details>
<summary><b>The DNS change doesn't work</b></summary>
<br>
Changing the DNS of your network adapter needs administrator rights. Run the app as administrator, or set the DNS in Windows' network adapter settings.
</details>

<details>
<summary><b>Login fails even though the password is right</b></summary>
<br>
Most routers allow only one admin session at a time. Close the router's web page in your browser and try again.
</details>

<details>
<summary><b>The connection drops for a few seconds after locking a band</b></summary>
<br>
That's expected. The router has to reconnect to the tower on the new band. With <b>Reconnect to the tower after locking</b> on, the app does it for you right away.
</details>

<details>
<summary><b>Where are my settings stored?</b></summary>
<br>
In <code>%APPDATA%\Mawja</code>. Profiles and settings from the old <code>%APPDATA%\DS1 Router Lock</code> folder are picked up automatically. Router passwords and SIM PINs are encrypted with Windows DPAPI, so only your Windows account on that PC can read them.
</details>

<details>
<summary><b>What does the app send over the internet?</b></summary>
<br>
It talks to your router on your own network. Speed tests and ping checks contact public servers (Cloudflare and Google, for example). While you are connected, a few bytes go to Cloudflare's 1.1.1.1 every second or two to keep carrier aggregation active. That is about 16 MB a day, and you can turn it off in <b>Guards & antenna</b>. Once at startup it asks GitHub whether there is a newer version, which you can also turn off in <b>Settings</b>. Crash reports are off unless you turn them on.
</details>

<details>
<summary><b>The data usage doesn't match my carrier's number</b></summary>
<br>
It is counted from the router's own counter while the app is running, so anything used while the app was closed can be missing. Treat it as an estimate.
</details>

<details>
<summary><b>Can it remove a carrier (network) lock from my modem?</b></summary>
<br>
No. It shows whether the modem is locked, but removing the lock needs an unlock code from the carrier.
</details>

## Building from source

```sh
build.bat
```

This installs what it needs, builds the interface and leaves the app at `dist\Mawja.exe`. You need Python and Node.js.

To run the tests (they use fake routers and never touch yours):

```sh
py -m pip install customtkinter
py -m unittest discover -s tests -t . -v
```

While working on the interface, `npm run dev` in `ui` opens it in the browser with made-up data.

## Contributing

- **Translations** live in [`ds1_router_lock/locales`](ds1_router_lock/locales). The English text in the code is the key, and a test checks that every string is translated.
- **New TP-Link models**: run `py tools/tplink_probe.py <router IP> <password>` and open an issue with the output. IMEI, IMSI, ICCID and PIN fields are hidden.
- **Bug reports**: use **Copy diagnostics and report a problem** or the opt-in **Send diagnostic report** option in the Help tab. Cell IDs, passwords, tokens, and hardware identifiers are stripped automatically.

## Code Signing Policy

Free code signing provided by [SignPath.io](https://signpath.io/), certificate by [SignPath Foundation](https://signpath.org/) *(enrollment pending; until active, releases are unsigned and should be verified using `SHA256SUMS.txt` on each release page)*.

- **Signed artifacts:** Official Windows release binary (`Mawja.exe`). Third-party bundled components are not independently signed by this project unless noted.
- **Committers and Reviewers:** `@ds1s1s1` (see [`.github/CODEOWNERS`](.github/CODEOWNERS)).
- **Approvers:** `@ds1s1s1`.
- **Build Provenance:** Official release artifacts (`Mawja.exe` and `Mawja.apk`) are built cleanly on GitHub-hosted runners via [`.github/workflows/release.yml`](.github/workflows/release.yml).
- **Privacy Policy:** See [`PRIVACY.md`](PRIVACY.md) for details on local storage, network traffic, and opt-in diagnostics.

## Disclaimer

Changing band and cell settings affects how your router connects, and a wrong lock can leave it without service until you set it back to automatic. Use it at your own risk. This project isn't affiliated with Huawei, Brovi, TP-Link, ZTE or any carrier.

## License

[MIT](LICENSE)
