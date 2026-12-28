# Accessibility Statement

Mawja aims to be usable by everyone across Windows, Android, and the project website.

## What We Support

- **Keyboard navigation & visible focus:** Interactive controls in the web UI and documentation site are keyboard-accessible with visible focus indicators.
- **Screen readers:** Controls and status elements include descriptive labels and `aria-label` / semantic annotations (covered by screen-reader widget tests in the Flutter mobile app).
- **Reduced motion:** The website respects `prefers-reduced-motion: reduce` and disables wave animations and smooth scrolling automatically.
- **High-contrast / outdoor readability:** The mobile app includes an outdoor high-contrast display option for checking signal strength in bright sunlight.
- **Multilingual & RTL support:** Interfaces and documentation support both LTR (English, Spanish) and RTL (Arabic) layouts cleanly.

## Supported Environments

- Windows 10 / Windows 11 (WebView2 desktop app and CLI)
- Android (Flutter mobile app)
- Modern desktop and mobile web browsers for [ds1s1s1.github.io/Mawja](https://ds1s1s1.github.io/Mawja/)

## Reporting Accessibility Barriers

If any part of Mawja or its documentation is difficult to navigate with a keyboard, screen reader, high-contrast theme, or magnification tool, please [open an issue](https://github.com/ds1s1s1/Mawja/issues/new/choose) with:

- The screen, tab, or web page affected
- Your platform and assistive technology (for example NVDA, Narrator, TalkBack, keyboard-only)
- What happened and what you expected to happen

Accessibility bugs are treated as real bugs and prioritized alongside functional fixes.
