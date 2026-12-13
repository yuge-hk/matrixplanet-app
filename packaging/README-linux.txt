MatrixPlanet 0.1.0 — Linux
==========================

1. Install runtime deps:
     sudo apt install libusb-1.0-0 libxcb-cursor0 libxkbcommon-x11-0   # Debian/Ubuntu
2. Allow non-root USB access:
     sudo cp 99-matrixplanet.rules /etc/udev/rules.d/
     sudo udevadm control --reload-rules && sudo udevadm trigger
3. Run ./MatrixPlanet. It stays in the tray (StatusNotifier/AppIndicator).

Notes
-----
- Wayland: tray support depends on the desktop; the settings window still works.
- "Now Playing" is macOS-only in 0.1.0.
- A .desktop file is included; adjust Exec/Icon paths if you move the folder.
