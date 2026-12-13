MatrixPlanet 0.1.0 — macOS
==========================

This build is UNSIGNED (no Apple Developer ID yet), so Gatekeeper will warn.

First launch
------------
1. Unzip and move MatrixPlanet.app to /Applications (optional).
2. Right-click the app -> Open, or run:
     xattr -dr com.apple.quarantine /Applications/MatrixPlanet.app
3. The app lives in the menu bar (no Dock icon). Click the icon -> 设置…
4. Plug in the 3.5" panel; it is detected automatically.

Requirements
------------
- macOS 12 or newer
- libusb is bundled inside the app
- Music/Spotify control needs the Automation permission on first use

Troubleshooting
---------------
- "未找到设备": try another USB port/cable; the panel must not be charge-only.
- Panel blank: the app sends heartbeats every second; make sure it is running.
- Weather needs network access; stock crypto needs a proxy (set it in the scene settings).
