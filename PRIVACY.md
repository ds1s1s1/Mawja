# Privacy Policy

**Last updated:** December 31, 2026

Mawja is an open-source (MIT) utility for managing 4G/5G home routers on your local network. It does not require user accounts, does not use a cloud relay, and does not include advertising or tracking analytics.

## Data Stored Locally

- **Router credentials and SIM PINs:** Stored only on your device and encrypted using Windows DPAPI (desktop) or OS secure storage (Android). Exported backups exclude passwords and PINs.
- **Settings and history:** Router profiles, signal history, ping logs, and schedules are stored locally in `%APPDATA%\Mawja` on Windows or app-private storage on Android.

## Network Communications

Mawja does not transfer personal data to developer-controlled servers by default. Its network traffic consists only of:

1. **Local router (LAN):** Direct communication with the router IP you configure in order to read signal telemetry, lock bands/cells, manage SMS/SIM settings, and run router actions.
2. **Speed tests and ping checks (user-initiated or monitor-enabled):** Requests to public endpoints such as Cloudflare, Google, Quad9, OpenDNS, and Valve to measure throughput, latency, and bufferbloat.
3. **Optional CA keepalive:** Sends small periodic packets to Cloudflare `1.1.1.1` while connected to keep carrier aggregation active. You can disable this in **Guards & antenna**.
4. **Update check (startup, optional):** Queries the GitHub Releases API (`api.github.com`) once on startup to check whether a newer release is available. You can disable this in **Settings**.
5. **Opt-in diagnostic / crash reports:** Disabled by default. Reports are sent only if you explicitly enable or submit them. Diagnostic payloads use an allowlist and strip passwords, session tokens, cell IDs, IMEIs, and local user paths before copying or sending.

## Third-Party Services

When you trigger network tests, update checks, or download releases, those third-party services handle standard network metadata (such as your IP address) under their own privacy policies:

- **GitHub** (releases, update checks, repository, issue tracker): [GitHub Privacy Statement](https://docs.github.com/site-policy/privacy-policies/github-privacy-statement)
- **Cloudflare** (speed test / ping / optional CA keepalive): [Cloudflare Privacy Policy](https://www.cloudflare.com/privacypolicy/)
- **Google** (ping checks, when selected): [Google Privacy Policy](https://policies.google.com/privacy)
- **SignPath Foundation / SignPath.io** (release code signing build metadata only, such as commit SHAs and artifact hashes; not contacted by the Mawja app at runtime): [SignPath Privacy Policy](https://signpath.org/privacy/)

## Code Signing & Security

See the [Code Signing Policy](README.md#code-signing-policy) and [SECURITY.md](SECURITY.md) for verification details and how to report a vulnerability privately.

## Contact

For privacy questions or concerns, open an issue on [GitHub Issues](https://github.com/ds1s1s1/Mawja/issues) or submit a private advisory via [GitHub Security Advisories](https://github.com/ds1s1s1/Mawja/security/advisories/new).
