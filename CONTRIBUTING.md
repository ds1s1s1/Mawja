# Contributing to Mawja

Thanks for taking the time to contribute. Bug reports, router compatibility tests, translations, documentation fixes, and pull requests are all welcome.

## Reporting Bugs & Router Compatibility

- Before opening a new issue, check existing [Issues](https://github.com/ds1s1s1/Mawja/issues) and [Discussions](https://github.com/ds1s1s1/Mawja/discussions) to see if it has already been reported.
- Use the **Help** tab's **Copy diagnostics** button when filing a bug report. It strips passwords, tokens, cell IDs, IMEIs, and hardware identifiers automatically.
- **Never post** your router admin password, SIM PIN, IMEI, IMSI, ICCID, or public IP address in an issue.
- Testing a new TP-Link model? Run:
  ```sh
  py tools/tplink_probe.py <router IP> <password>
  ```
  and attach the sanitized output using the **Router Support / Compatibility** issue template.

## Local Development Setup

### Desktop backend & Web UI (Windows)

Requires Python 3.10+ and Node.js 20+.

```sh
git clone https://github.com/ds1s1s1/Mawja.git
cd Mawja
py -m pip install -r requirements.txt customtkinter
cd ui
npm ci
npm run build
cd ..
py run.py
```

For fast UI iteration with mock router data (no physical router required):

```sh
cd ui
npm run dev
```

### Android app (Flutter)

```sh
cd mobile
flutter pub get
flutter test
```

## Running Tests

Always run the relevant test suite before opening a pull request. The tests use fake routers and temporary folders and will never touch your real router or settings.

```sh
# Python backend, routers, i18n, storage, history, telemetry
py -m unittest discover -s tests -t . -v

# Web UI typecheck & production build
cd ui && npm run build

# Flutter mobile app
cd mobile && flutter analyze && flutter test
```

## Translations

- Desktop Python strings live in [`ds1_router_lock/locales/`](ds1_router_lock/locales/). The English string in the code is the key.
- Web UI extra strings live in [`ui/src/i18nExtra.ts`](ui/src/i18nExtra.ts).
- Mobile strings live in [`mobile/lib/core/i18n.dart`](mobile/lib/core/i18n.dart).
- `tests/test_i18n.py` verifies that every `tr()`, `tr_noop()`, and `t()` string has matching translations and `{placeholders}` across supported languages, with no unused keys left behind.

## Pull Request Guidelines

1. Keep pull requests focused on one change or fix.
2. Add or update unit tests when changing router logic, presets, or storage behavior.
3. Make sure CI passes (`Tests`, `Web UI`, `Windows app`, and `Mobile app`).
4. Follow the [Code of Conduct](CODE_OF_CONDUCT.md).
