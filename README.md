<h1 align="center">Mawja (موجة)</h1>

<p align="center">
  <b>Band and cell locking for 4G/5G home routers.</b><br>
  A standalone portable Windows app for Huawei, Brovi, TP-Link and ZTE routers: lock bands and towers, watch live CA/EN-DC RF telemetry, run speed tests and keep your ping stable. In English, Arabic and Spanish.
</p>

<p align="center">
  <a href="https://github.com/ds1s1s1/ds1-router-lock/releases/latest">Download</a> ·
  <a href="#installation">Install</a> ·
  <a href="#features">Features</a> ·
  <a href="#supported-routers">Supported routers</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#faq">FAQ</a> ·
  <a href="#building-from-source">Build</a>
</p>

<p align="center">
  <a href="https://github.com/ds1s1s1/ds1-router-lock/actions/workflows/ci.yml"><img alt="ci" src="https://img.shields.io/github/actions/workflow/status/ds1s1s1/ds1-router-lock/ci.yml?branch=main&label=ci&logo=github"></a>
  <a href="https://github.com/ds1s1s1/ds1-router-lock/releases/latest"><img alt="release" src="https://img.shields.io/github/v/release/ds1s1s1/ds1-router-lock?label=release&color=orange"></a>
  <a href="https://github.com/ds1s1s1/ds1-router-lock/releases"><img alt="downloads" src="https://img.shields.io/github/downloads/ds1s1s1/ds1-router-lock/total?label=downloads&color=brightgreen"></a>
  <a href="LICENSE"><img alt="license" src="https://img.shields.io/github/license/ds1s1s1/ds1-router-lock?color=green"></a>
  <img alt="platform" src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D4">
  <img alt="python" src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="languages" src="https://img.shields.io/badge/languages-English%20%7C%20العربية%20%7C%20Español-8b5cf6">
</p>

> [!IMPORTANT]
> Mawja (formerly DS1 Router Lock) has **only been tested on Saudi networks**. The band presets are built around the bands Saudi carriers use, so on other networks they may not help or may not connect at all. The manual band lock and the tower scan work with any band your router supports.

## Features

- **Band locking**: lock any mix of 4G (B1 to B41) and 5G (n1 to n78) bands, or pick a ready-made combination
- **Pro CA / EN-DC RF telemetry**: live per-carrier bandwidth, MIMO RI, CQI, modulation, EN-DC badge, and human-readable Rx/Tx throughput
- **Native router band scan**: trigger on-router 4G/5G band discovery on TP-Link Archer NX600
- **Cell lock**: pin the router to one cell (PCI + EARFCN) so it stops hopping to a busy one (where firmware allows)
- **Tower scan**: tries each band where you are and ranks them by signal and congestion
- **Real CA test**: checks whether your line actually gets carrier aggregation and locks the best 4G + 5G bands (TP-Link)
- **Speed tests**: 12-stream download test and a bufferbloat test (ping while downloading)
- **Auto optimizer**: finds and locks the most stable band for gaming or the fastest one for downloads
- **Guards**: put the band lock back if the router drops it, wake 5G up when it falls back, reconnect when ping gets too high
- **Antenna alignment**: live animated RSRP/SINR meter with a beep that gets higher as the signal improves
- **SIM and SMS**: PIN/PUK unlock, auto unlock on connect, read and send SMS
- **Gaming**: DMZ/UPnP on the router, DNS presets and TCP tweaks on Windows
- **Profiles**: save several routers; passwords and PINs are encrypted with Windows DPAPI (seamlessly migrates existing DS1 Router Lock profiles)
- **Three languages**: English, Arabic and Spanish, picked from your Windows language and switchable in the top bar

## Supported routers

| Brand | Models | Default IP |
| --- | --- | --- |
| TP-Link | Archer NX600, NX200 / NX210, NX510v, Deco X50-5G, MR600 / MR400 | `192.168.1.1` |
| Brovi | H155-383, H153-381, H155-381, H155-382, H158-381 | `192.168.8.1` |
| Huawei | H122-373 (CPE Pro 2), H112-370 / H112-372 (CPE Pro), H312-371, B818-263, B628 / B535 / B715 | `192.168.8.1` |
| ZTE | MC801A, MC888 / MC888 Pro, MC889, MU5001 / MU5120 | `192.168.0.1` |

Not every feature is available on every model. Cell lock depends on what the carrier's firmware allows, and the native band scan / CA test currently work with TP-Link only.

## Installation

### Download (Standalone Portable `.exe`)

1. Get `Mawja.exe` from the [latest release](https://github.com/ds1s1s1/ds1-router-lock/releases/latest).
2. Run it directly — **standalone portable executable, nothing to install**.

> [!NOTE]
> The exe isn't code-signed, so Windows SmartScreen may warn you the first time. Click **More info** and then **Run anyway**. Some antivirus tools also flag PyInstaller apps by mistake; you can always [build it yourself](#building-from-source).

### From source

Requires Python 3.10 or newer.

```sh
git clone https://github.com/ds1s1s1/ds1-router-lock
cd ds1-router-lock
py -m pip install -r requirements.txt
py run.py
```

## Usage

1. Pick your router in **Model**. The IP is filled in for you.
2. Type the router's admin password (the one for its web page) and press **Connect**.
3. Lock bands in **Bands & CA**, or let **Tower scan** and the **Auto optimizer** find good ones for you.
4. Press **Save** to keep the router as a profile for next time.

The **Help** tab has an assistant that reads your signal, explains what's going on and can apply a suggested fix in one click.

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
In <code>%APPDATA%\Mawja</code>. Existing profiles and settings from <code>%APPDATA%\DS1 Router Lock</code> are read automatically with zero credential loss. Router passwords and SIM PINs are encrypted with Windows DPAPI, so only your Windows account on that PC can read them.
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

This builds the lean standalone portable executable at `dist\Mawja.exe` using the project virtualenv (`A:\DevStack\venvs\ds1-router-lock`) with heavy unused packages excluded.

To run the offline test suite:

```sh
py -m unittest discover -s tests -t . -v
```

## Contributing

- **Translations** live in [`ds1_router_lock/locales`](ds1_router_lock/locales). The English text in the code is the key, and a test checks that every string is translated.
- **New TP-Link models**: run `py tools/tplink_probe.py <router IP> <password>` and open an issue with the output. IMEI, IMSI, ICCID and PIN fields are hidden.
- **Bug reports**: use **Copy diagnostics and report a problem** or the opt-in **Send diagnostic report** option in the Help tab. Cell IDs, passwords, tokens, and hardware identifiers are stripped automatically.

## Disclaimer

Changing band and cell settings affects how your router connects, and a wrong lock can leave it without service until you set it back to automatic. Use it at your own risk. This project isn't affiliated with Huawei, Brovi, TP-Link, ZTE or any carrier.

## License

[MIT](LICENSE)
