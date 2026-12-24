# Mawja for phones

Mawja shows the 4G/5G signal of your home router on your phone and lets you choose which bands it uses. It talks to the router directly over your Wi-Fi. There is no account and no server in between.

This is the phone version of the desktop app in this repository. The interface is in Arabic, English and Spanish.

## What it does

- Live RSRP, RSRQ and SINR for 4G and 5G, the bands in use, and the tower (eNB) and sector number.
- Automatic refresh every 3, 5, 10 or 30 seconds, or off.
- A signal history chart, kept on the phone (up to 1440 readings, about six hours with the app open). It can be copied as CSV.
- Band lock for 4G and 5G, network mode, ready presets for Saudi networks, and your own saved presets.
- Safe-Lock: if the router gets no connection after a lock, the bands it had before are put back.
- A live meter for aiming an antenna, with best value hold and vibration.
- Speed test, bufferbloat, ping, DNS, CGNAT and IPv6 checks.
- Reading and deleting the SMS messages on the SIM.
- A diagnostic report without passwords or cell IDs, copied to the clipboard.

## Guards

- **Band Guard** applies your last lock again if the router changes it. After three failed tries in a row it stops until you lock again.
- **5G Gaming Guard** reconnects when 5G was there and disappears, at most once every two minutes.
- **CA Keepalive** sends a few tiny packets every two seconds so the connection does not go idle.

They only run while the app is open on screen. Phones stop apps in the background, so for a guard that runs all day use the desktop version.

## Supported routers

| Router | Notes |
| --- | --- |
| TP-Link Archer NX600, NX200 | Band lock, router band scan, SMS, 5 GHz Wi-Fi check. No cell lock. |
| Huawei and Brovi 4G/5G CPE | Band lock, antenna port, SMS. Cell lock depends on the firmware. |
| ZTE MC801A, MC888, MC889, MU5001 | Band lock, SMS, cell lock (may need a restart). No antenna port. |

The full model list is in `lib/core/constants.dart`.

Mawja was tested on Saudi networks only, so the presets may not suit other carriers. The Huawei and ZTE parts follow the public protocol work of other projects and have not been tried on every model. Newer ZTE firmware encrypts SMS text, and those messages are shown as received.

## Privacy

Router passwords, settings and signal history stay in the encrypted storage of the phone and are not included in Android backups. The network tests contact public servers (speed test, DNS, STUN), and so does CA Keepalive if you turn it on. Nothing else leaves your home network.

## Build

You need Flutter with Dart 3.14.3 or newer.

```
flutter pub get
flutter analyze
flutter test
flutter build apk --release
```

The APK is written to `build/app/outputs/flutter-apk/app-release.apk`. The release build is signed with the debug key, which is fine for installing it yourself but not accepted by app stores. Set your own signing key in `android/app/build.gradle.kts` before you distribute it.

The tests use fake routers and never contact a real one.

## Layout

- `lib/routers`: one file per router family
- `lib/state/mawja_controller.dart`: app state, refresh loop, guards, locking
- `lib/services`: storage, signal history, Safe-Lock, network tests
- `lib/features`: the five tabs
- `lib/core/i18n.dart`: all texts
