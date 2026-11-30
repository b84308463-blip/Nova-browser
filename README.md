# Nova

A lightweight desktop web browser built with Python, PyQt6, and Qt WebEngine (Chromium). It has tabs, ad and tracker blocking, persistent cookies, dark mode, and developer tools.

## Features

- Tabbed browsing with a Chrome-style interface
- Address bar that searches when you type something that isn't a URL
- Ad and tracker blocking, with a count of blocked requests
- Cookie policy (allow all, block third-party, block all), a cookie manager, and persistent cookies that survive restarts
- Per-site permission prompts for camera, microphone, location, notifications, and more
- Dark mode, saved between sessions
- Developer tools (F12)
- Full screen (F11)
- Frozen background tabs to reduce CPU use
- Hardware compositing option, for machines where it works

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| Ctrl+T | New tab |
| Ctrl+W | Close tab |
| Ctrl+L | Focus address bar |
| Ctrl+Tab | Next tab |
| F5 / Ctrl+R | Reload |
| Alt+← / Alt+→ | Back / forward |
| F11 | Toggle full screen |
| Esc | Leave full screen |
| F12 | Developer tools |

## Requirements

- Windows 10 or 11
- Python 3.10 or newer

## Installation

```bash
pip install PyQt6 PyQt6-WebEngine
```

Optional, for creating the icon file:

```bash
pip install pillow
```

## Usage

Run the browser:

```bash
python browser.py
```

Settings (theme, compositing option) are saved to `settings.json`, and browsing data (cookies, logins, cache) is saved to the `profile` folder, both next to the script or executable.

## Building a Windows executable

```bash
pip install pyinstaller
python -m PyInstaller --noconsole --onefile --name Nova --icon nova.ico --add-data "nova.ico;." browser.py
```

The result is `dist/Nova.exe`.

## Notes

- Heavy WebGL pages (such as TurboWarp) run on software rendering, so they can be slow.
- Hardware compositing is off by default because it fails on some graphics drivers. It can be enabled from the menu and takes effect after a restart.
- The ad blocker uses a built-in domain list. It doesn't block ads inside a site's own video or content.

## Project files

| File | Purpose |
| --- | --- |
| `browser.py` | The browser |
| `make_icon.py` | Creates `nova.ico` and `nova.png` from the source image |
| `nova.ico` | Application icon |

Generated at runtime: `settings.json`, `profile/`.

## License

Add a license here, for example MIT.
