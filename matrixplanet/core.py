"""USB transport and frame helpers for the 320x480 CH552 panel."""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import random
import sys
import threading
import time
from typing import Optional, Tuple

from PIL import Image, ImageChops

WIDTH, HEIGHT = 320, 480            # panel buffer
LAND_W, LAND_H = 480, 320           # how the screen is normally viewed

VID = 0x1209
PIDS = (0x0001, 0x0002)
EP_OUT, EP_IN = 0x02, 0x83

STATUS_READY = 0xA0
STATUS_DONE = 0xAF
STATUS_DIM = 0xB0
STATUS_HBT = 0xB1

_to565_table = {}


def _lib():
    global _LIB
    try:
        return _LIB
    except NameError:
        pass
    names = []
    try:
        import libusb_package
        names.append(str(libusb_package.get_library_path()))
    except Exception:
        pass
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        names += [os.path.join(base, n) for n in
                  ("libusb-1.0.dylib", "libusb-1.0.0.dylib", "libusb-1.0.dll",
                   "libusb-1.0.so.0", "libusb-1.0.so")]
    names += [ctypes.util.find_library("usb-1.0"),
              "/opt/homebrew/lib/libusb-1.0.dylib",
              "/usr/local/lib/libusb-1.0.dylib",
              "libusb-1.0.dylib", "libusb-1.0.dll",
              "libusb-1.0.so.0", "libusb-1.0.so"]
    lib = None
    for n in names:
        if not n:
            continue
        try:
            lib = ctypes.CDLL(n)
            break
        except OSError:
            continue
    if lib is None:
        raise OSError("libusb-1.0 not found")
    lib.libusb_init.argtypes = [ctypes.c_void_p]
    lib.libusb_open_device_with_vid_pid.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16]
    lib.libusb_open_device_with_vid_pid.restype = ctypes.c_void_p
    lib.libusb_claim_interface.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.libusb_release_interface.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.libusb_close.argtypes = [ctypes.c_void_p]
    lib.libusb_bulk_transfer.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_void_p,
                                         ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.c_uint]
    lib.libusb_bulk_transfer.restype = ctypes.c_int
    lib.libusb_set_auto_detach_kernel_driver.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.libusb_init(None)
    _LIB = lib
    return lib


class Device:
    """Thread-safe wrapper around the two bulk endpoints."""

    def __init__(self) -> None:
        self._lib = _lib()
        self.handle = None
        self.pid = None
        self._lock = threading.RLock()
        self._closed = False

    # -- lifecycle -----------------------------------------------------
    def open(self) -> bool:
        with self._lock:
            if self.handle:
                return True
            for pid in PIDS:
                h = self._lib.libusb_open_device_with_vid_pid(None, VID, pid)
                if h:
                    self.handle = h
                    self.pid = pid
                    self._lib.libusb_set_auto_detach_kernel_driver(ctypes.c_void_p(h), 1)
                    if self._lib.libusb_claim_interface(ctypes.c_void_p(h), 0) == 0:
                        return True
                    self._lib.libusb_close(ctypes.c_void_p(h))
                    self.handle = None
            return False

    def close(self) -> None:
        with self._lock:
            if self.handle:
                self._lib.libusb_release_interface(ctypes.c_void_p(self.handle), 0)
                self._lib.libusb_close(ctypes.c_void_p(self.handle))
                self.handle = None

    @property
    def connected(self) -> bool:
        return self.handle is not None

    # -- raw io --------------------------------------------------------
    def _write(self, data: bytes) -> None:
        buf = ctypes.create_string_buffer(data, len(data))
        off = 0
        while off < len(data):
            n = min(16384, len(data) - off)
            sent = ctypes.c_int(0)
            rc = self._lib.libusb_bulk_transfer(
                ctypes.c_void_p(self.handle), EP_OUT, ctypes.byref(buf, off), n,
                ctypes.byref(sent), 3000)
            if rc or sent.value <= 0:
                raise IOError(f"write failed rc={rc}")
            off += sent.value

    def _status(self, timeout_ms: int) -> int:
        buf = ctypes.create_string_buffer(64)
        got = ctypes.c_int(0)
        rc = self._lib.libusb_bulk_transfer(
            ctypes.c_void_p(self.handle), EP_IN, buf, 64,
            ctypes.byref(got), timeout_ms)
        if rc:
            raise IOError(f"status read failed rc={rc}")
        return buf.raw[0]

    def _expect(self, want: int, timeout_ms: int = 2000) -> None:
        got = self._status(timeout_ms)
        if got != want:
            raise IOError(f"status 0x{got:02x}, want 0x{want:02x}")

    # -- commands ------------------------------------------------------
    def heartbeat(self) -> None:
        with self._lock:
            self._write(b"HBT0")
            self._expect(STATUS_HBT, 1000)

    def brightness(self, percent: int) -> None:
        duty = max(0, min(255, round(percent * 255 / 100)))
        with self._lock:
            self._write(b"DIM0" + bytes([duty]))
            self._expect(STATUS_DIM, 1000)

    def send_full(self, rgb565: bytes) -> None:
        with self._lock:
            self._write(b"IMF0")
            self._expect(STATUS_READY, 2000)
            self._write(rgb565)
            self._expect(STATUS_DONE, 8000)

    def send_region(self, rgb565: bytes, x: int, y: int, w: int, h: int) -> None:
        header = b"RCF0" + bytes([x & 255, x >> 8, y & 255, y >> 8,
                                  w & 255, w >> 8, h & 255, h >> 8])
        with self._lock:
            self._write(header)
            self._expect(STATUS_READY, 2000)
            self._write(rgb565)
            self._expect(STATUS_DONE, 8000)


# ---------------------------------------------------------------------------
# image helpers
# ---------------------------------------------------------------------------
def to565(img: Image.Image) -> bytes:
    """RGB image -> big-endian RGB565 bytes."""
    img = img.convert("RGB")
    px = img.tobytes()
    out = bytearray(len(px) // 3 * 2)
    j = 0
    for i in range(0, len(px), 3):
        r, g, b = px[i], px[i + 1], px[i + 2]
        v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
        out[j] = v >> 8
        out[j + 1] = v & 0xFF
        j += 2
    return bytes(out)


def to_buffer(img: Image.Image) -> Image.Image:
    """480x320 design -> 320x480 panel buffer."""
    if img.size != (LAND_W, LAND_H):
        img = img.resize((LAND_W, LAND_H))
    return img.convert("RGB").rotate(-90, expand=True)


def land_box_to_buffer(box: Tuple[int, int, int, int]) -> Tuple[int, int, int, int]:
    x, y, w, h = box
    return (WIDTH - y - h, x, h, w)


def diff_box(a: Image.Image, b: Image.Image, pad: int = 2) -> Optional[Tuple[int, int, int, int]]:
    """Smallest changed rectangle between two same-size images, or None."""
    box = ImageChops.difference(a, b).getbbox()
    if not box:
        return None
    x0, y0, x1, y1 = box
    x0 = max(0, x0 - pad)
    y0 = max(0, y0 - pad)
    x1 = min(a.width, x1 + pad)
    y1 = min(a.height, y1 + pad)
    return (x0, y0, x1 - x0, y1 - y0)


CELL = 16
THRESHOLD = 6


def dirty_rects(a: Image.Image, b: Image.Image, cell: int = CELL,
                threshold: int = THRESHOLD, gap: int = 0, pad: int = 0) -> list:
    """Grid-diff two frames; return merged rectangles (x, y, w, h) in pixels."""
    diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    r, g, bl = diff.split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), bl)
    mask = mask.point(lambda v: 255 if v >= threshold else 0)
    cols, rows = a.width // cell, a.height // cell
    small = mask.resize((cols, rows), Image.Resampling.BOX)
    px = small.load()

    def runs(row: int):
        on_cells = [px[c, row] > 0 for c in range(cols)]
        if gap:
            closed = list(on_cells)
            for c in range(cols):
                if not on_cells[c]:
                    for k in range(1, gap + 1):
                        if c + k < cols and on_cells[c + k]:
                            for j in range(c, c + k):
                                closed[j] = True
                            break
            on_cells = closed
        out, start = [], None
        for c, on in enumerate(on_cells):
            if on and start is None:
                start = c
            elif not on and start is not None:
                out.append((start, c))
                start = None
        if start is not None:
            out.append((start, cols))
        return out

    rects, active = [], {}
    for row in range(rows):
        current = set(runs(row))
        for run in list(active):
            if run not in current:
                top = active.pop(run)
                rects.append((run[0] * cell, top * cell,
                              (run[1] - run[0]) * cell, (row - top) * cell))
        for run in current:
            active.setdefault(run, row)
    for run, top in active.items():
        rects.append((run[0] * cell, top * cell,
                      (run[1] - run[0]) * cell, (rows - top) * cell))
    if pad:
        padded = []
        for x, y, w, h in rects:
            x0, y0 = max(0, x - pad), max(0, y - pad)
            x1 = min(a.width, x + w + pad)
            y1 = min(a.height, y + h + pad)
            padded.append((x0, y0, x1 - x0, y1 - y0))
        rects = padded
    return rects


MODE_GRID = "grid"
MODE_FINE = "fine"
MODE_REPLACE = "replace"
MODE_FADE = "fade"
MODE_DISSOLVE = "dissolve"
MODE_DIM = "dim"

MODES = {
    MODE_GRID: {"cell": 16, "gap": 0, "pad": 0},
    MODE_FINE: {"cell": 8, "gap": 0, "pad": 0},
    MODE_REPLACE: {"cell": 24, "gap": 0, "pad": 0},
}

FADE_STEPS = {0: (0.55, 1.0), 1: (0.4, 0.7, 1.0), 2: (0.3, 0.55, 0.8, 1.0)}
def _steps_for(speed: float) -> int:
    if speed <= 0.75:
        return 0
    if speed <= 1.5:
        return 1
    return 2


def _scaled(img: Image.Image, factor: float) -> Image.Image:
    lut = [int(v * factor) for v in range(256)] * 3
    return img.point(lut)


def transition(dev: Device, prev: Optional[Image.Image], cur: Image.Image,
               mode: str = MODE_GRID, speed: float = 1.0,
               full_ratio: float = 0.7) -> Image.Image:
    """Grid diff + an optional transition style."""
    if mode == MODE_FADE:
        if prev is None or prev.size != cur.size:
            dev.send_full(to565(cur))
            return cur
        rects = dirty_rects(prev, cur, 16)
        if not rects:
            return cur
        if sum(w * h for _, _, w, h in rects) > full_ratio * cur.width * cur.height:
            dev.send_full(to565(cur))
            return cur
        alphas = FADE_STEPS[_steps_for(speed)]
        for a in alphas:
            frame = cur if a >= 1.0 else Image.blend(prev, cur, a)
            for x, y, w, h in rects:
                dev.send_region(to565(frame.crop((x, y, x + w, y + h))), x, y, w, h)
            if a < 1.0:
                dev.heartbeat()
                time.sleep(0.05 * speed)
        return cur

    if mode == MODE_DIM:
        if prev is None or prev.size != cur.size:
            dev.send_full(to565(cur))
            return cur
        cfg = MODES[MODE_REPLACE]
        rects = dirty_rects(prev, cur, cfg["cell"], THRESHOLD, cfg["gap"], cfg["pad"])
        if not rects:
            return cur
        if sum(w * h for _, _, w, h in rects) > full_ratio * cur.width * cur.height:
            dev.send_full(to565(cur))
            return cur
        idx = _steps_for(speed)
        plan = [("old", 0.45), ("old", 0.2), ("new", 0.65), ("new", 1.0)] if idx == 2 else \
               ([("old", 0.35), ("new", 1.0)] if idx == 0 else
                [("old", 0.35), ("new", 0.6), ("new", 1.0)])
        for source, factor in plan:
            base = prev if source == "old" else cur
            frame = base if factor >= 1.0 else _scaled(base, factor)
            for x, y, w, h in rects:
                dev.send_region(to565(frame.crop((x, y, x + w, y + h))), x, y, w, h)
            if factor < 1.0:
                dev.heartbeat()
                time.sleep(0.06 * speed)
        return cur
    cfg = MODES.get(mode, MODES[MODE_GRID])
    rects = dirty_rects(prev, cur, cfg["cell"], THRESHOLD, cfg["gap"], cfg["pad"]) \
        if prev is not None and prev.size == cur.size else None
    if rects is None:
        dev.send_full(to565(cur))
        return cur
    if not rects:
        return cur
    area = sum(w * h for _, _, w, h in rects)
    if area > full_ratio * cur.width * cur.height:
        dev.send_full(to565(cur))
        return cur
    if mode == MODE_DISSOLVE:
        delay = 0.0015 if speed <= 0.75 else (0.003 if speed <= 1.5 else 0.006)
        random.shuffle(rects)
        for x, y, w, h in rects:
            dev.send_region(to565(cur.crop((x, y, x + w, y + h))), x, y, w, h)
            time.sleep(delay)
    else:
        for x, y, w, h in rects:
            dev.send_region(to565(cur.crop((x, y, x + w, y + h))), x, y, w, h)
    return cur


def present(dev: Device, prev: Optional[Image.Image], cur: Image.Image,
            full_ratio: float = 0.7, fade: bool = False) -> Image.Image:
    """Send only changed grid cells (falls back to a full frame for big changes)."""
    if prev is None or prev.size != cur.size:
        dev.send_full(to565(cur))
        return cur
    rects = dirty_rects(prev, cur)
    if not rects:
        return cur
    area = sum(w * h for _, _, w, h in rects)
    if area > full_ratio * cur.width * cur.height:
        dev.send_full(to565(cur))
        return cur
    if fade:
        mid = Image.blend(prev, cur, 0.55)
        for x, y, w, h in rects:
            dev.send_region(to565(mid.crop((x, y, x + w, y + h))), x, y, w, h)
        time.sleep(0.04)
    for x, y, w, h in rects:
        dev.send_region(to565(cur.crop((x, y, x + w, y + h))), x, y, w, h)
    return cur
