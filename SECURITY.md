# Security Policy

## Supported Versions

Security fixes are provided for the latest release on the `7.x` line.

| Version | Supported |
| --- | :---: |
| `7.x` (latest) | Yes |
| `< 7.0` | No |

## Reporting a Vulnerability

Please **do not** report security vulnerabilities in public GitHub issues or discussions.

Use GitHub's private vulnerability reporting instead:
- Open a private advisory at [github.com/ds1s1s1/Mawja/security/advisories/new](https://github.com/ds1s1s1/Mawja/security/advisories/new).

Include as much detail as possible so the issue can be reproduced and verified quickly:
- Affected version and platform (Windows desktop or Android)
- Affected component (router backend, local storage, WebView bridge, CLI, or Android app)
- Steps to reproduce or proof of concept
- Potential impact

You can expect an acknowledgment within 5 business days and updates as a fix is prepared and released.

## Security Model Notes

- **Local credentials:** Router admin passwords and SIM PINs are encrypted locally using Windows DPAPI on desktop and OS secure storage on Android. Exported backups exclude credentials.
- **Direct LAN access:** Mawja talks directly to your router on your local network with no cloud relay or user accounts.
- **Verification:** Official Windows and Android binaries are built on GitHub-hosted runners via [`.github/workflows/release.yml`](.github/workflows/release.yml) and published alongside `SHA256SUMS.txt`. Always verify checksums before running unsigned binaries.
- **Diagnostics:** Diagnostic reports use an allowlist and strip passwords, tokens, cell IDs, IMEIs, and local user paths before copying or sending.
