MatrixPlanet 0.1.0 — Windows
============================

UNSIGNED build. Windows SmartScreen may warn; choose "More info" -> "Run anyway".

1. Extract the zip (keep the whole folder together).
2. Install the WinUSB driver for the panel (one time):
   - Download Zadig: https://zadig.akeo.ie/
   - Plug in the panel, in Zadig pick "MatrixPlanet WinUSB" (1209:0001)
   - Choose WinUSB and click "Install driver"
3. Run MatrixPlanet.exe. It lives in the notification area.
4. libusb is bundled with the app; no extra DLL needed.

Notes
-----
- Weather / stocks need network access.
- Music/Spotify "Now Playing" is macOS-only for now.
- The app is a tray app; close the window hides it.
