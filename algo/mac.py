"""macOS screen capture and mouse output for the bot.

Finds the game's window (iPhone Mirroring by default, or any window by app name, or the window
under the mouse pointer), grabs its pixels with Quartz, and presses / drags / releases the real
mouse with CGEvents. Coordinates: window bounds and mouse events are in points (top-left of the
main display is 0,0); captured frames are in pixels, so a Retina capture is twice as big.

Needs two permissions for the app that runs Python (Terminal, iTerm, ...):
  Privacy & Security > Screen Recording   (to see the window)
  Privacy & Security > Accessibility      (to move and click the mouse)
"""
import time

import numpy as np
import Quartz

try:
    import AppKit
except ImportError:                                  # pragma: no cover
    AppKit = None

MIRRORING_BUNDLE = 'com.apple.ScreenContinuity'
MIRRORING_NAMES = ('iPhone Mirroring', 'iPhone 鏡像輸出', 'iPhone镜像', 'iPhone-Synchronisation')


# ------------------------------------------------------------------------------ permissions
def permissions():
    """(can capture the screen, can post mouse events)"""
    cap = bool(Quartz.CGPreflightScreenCaptureAccess())
    post = bool(Quartz.CGPreflightPostEventAccess())
    return cap, post


def request_permissions():
    """Ask macOS to show its permission prompts (it only adds the app to the lists in
    System Settings; the person still has to switch them on there)."""
    cap, post = permissions()
    if not cap:
        Quartz.CGRequestScreenCaptureAccess()
    if not post:
        Quartz.CGRequestPostEventAccess()
    return permissions()


# ---------------------------------------------------------------------------------- windows
def _bundle_of(pid):
    if AppKit is None:
        return ''
    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    return str(app.bundleIdentifier() or '') if app is not None else ''


def list_windows():
    """Visible normal windows: dicts with id, pid, owner, bundle, title, x, y, w, h (points)."""
    opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    out = []
    for w in Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []:
        if w.get('kCGWindowLayer', 0) != 0:
            continue
        b = w.get('kCGWindowBounds') or {}
        ww, hh = float(b.get('Width', 0)), float(b.get('Height', 0))
        if ww < 120 or hh < 120:
            continue
        pid = int(w.get('kCGWindowOwnerPID', 0))
        out.append({'id': int(w['kCGWindowNumber']), 'pid': pid, 'owner': str(w.get('kCGWindowOwnerName') or ''),
                    'bundle': _bundle_of(pid), 'title': str(w.get('kCGWindowName') or ''),
                    'x': float(b.get('X', 0)), 'y': float(b.get('Y', 0)), 'w': ww, 'h': hh})
    return out


def find_window(app=None):
    """The iPhone Mirroring window, or the biggest window of an app whose name contains `app`."""
    wins = list_windows()
    if app:
        key = app.lower()
        cand = [w for w in wins if key in w['owner'].lower() or key in w['bundle'].lower()
                or key in w['title'].lower()]
    else:
        cand = [w for w in wins if w['bundle'] == MIRRORING_BUNDLE or w['owner'] in MIRRORING_NAMES
                or 'iphone' in w['owner'].lower()]
    if not cand:
        return None
    return max(cand, key=lambda w: w['w'] * w['h'])


def window_under_mouse():
    x, y = mouse_pos()
    for w in list_windows():                          # front to back
        if w['x'] <= x < w['x'] + w['w'] and w['y'] <= y < w['y'] + w['h']:
            return w
    return None


def window_bounds(wid):
    """Current bounds of a window (it may have been moved or resized), or None if it is gone."""
    info = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, wid) or []
    for w in info:
        if int(w.get('kCGWindowNumber', -1)) == wid:
            b = w.get('kCGWindowBounds') or {}
            return float(b.get('X', 0)), float(b.get('Y', 0)), float(b.get('Width', 0)), float(b.get('Height', 0))
    return None


def activate(pid):
    """Bring the game's app to the front, so that its first click is not spent on focusing."""
    if AppKit is None:
        return
    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app is not None:
        app.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)


# ---------------------------------------------------------------------------------- capture
class Capture:
    """Grabs one window's pixels as an RGB numpy array (even when other windows cover it)."""

    def __init__(self, wid, retina=False):
        self.wid = wid
        self.opts = Quartz.kCGWindowImageBoundsIgnoreFraming
        if not retina:
            self.opts |= Quartz.kCGWindowImageNominalResolution   # one pixel per point: 4x fewer
        self.fails = 0

    def grab(self):
        img = Quartz.CGWindowListCreateImage(Quartz.CGRectNull, Quartz.kCGWindowListOptionIncludingWindow,
                                             self.wid, self.opts)
        if img is None:
            self.fails += 1
            return None
        w, h = Quartz.CGImageGetWidth(img), Quartz.CGImageGetHeight(img)
        bpr = Quartz.CGImageGetBytesPerRow(img)
        if w < 8 or h < 8 or Quartz.CGImageGetBitsPerPixel(img) != 32:
            self.fails += 1
            return None
        data = Quartz.CGDataProviderCopyData(Quartz.CGImageGetDataProvider(img))
        if data is None:
            self.fails += 1
            return None
        a = np.frombuffer(data, np.uint8).reshape(h, bpr // 4, 4)[:, :w]
        self.fails = 0
        info = Quartz.CGImageGetBitmapInfo(img)
        order = info & Quartz.kCGBitmapByteOrderMask
        alpha = info & Quartz.kCGBitmapAlphaInfoMask
        if order == Quartz.kCGBitmapByteOrder32Little:            # BGRA in memory (the usual case)
            return a[..., 2::-1].copy()
        if alpha in (Quartz.kCGImageAlphaPremultipliedFirst, Quartz.kCGImageAlphaFirst,
                     Quartz.kCGImageAlphaNoneSkipFirst):            # ARGB
            return a[..., 1:4].copy()
        return a[..., :3].copy()                                   # RGBA


def looks_blank(rgb):
    """Without the Screen Recording permission macOS hands back an empty or uniform picture."""
    if rgb is None:
        return True
    s = rgb[::8, ::8].astype(np.int16)
    return float(s.std()) < 2.0


# ------------------------------------------------------------------------------------ mouse
def mouse_pos():
    ev = Quartz.CGEventCreate(None)
    p = Quartz.CGEventGetLocation(ev)
    return float(p.x), float(p.y)


def _near_segment(x, y, a, b, tol):
    """Is (x, y) within tol of the straight line from a to b?"""
    ax, ay = a; bx, by = b
    vx, vy = bx - ax, by - ay
    L = vx * vx + vy * vy
    u = 0.0 if L == 0 else max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / L))
    return max(abs(x - (ax + u * vx)), abs(y - (ay + u * vy))) <= tol


class Mouse:
    """Left button press / drag / release at screen points, keeping track of the button."""

    def __init__(self):
        self.down = False
        self.pos = None
        self.t_post = 0.0
        self.odd = 0
        self.prev = None

    def _post(self, kind, x, y):
        ev = Quartz.CGEventCreateMouseEvent(None, kind, (x, y), Quartz.kCGMouseButtonLeft)
        if kind in (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
            Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGMouseEventClickState, 1)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
        if self.pos != (x, y):
            self.prev = self.pos
        self.pos = (x, y)
        self.t_post = time.perf_counter()

    def press(self, x, y):
        if self.down:
            self.release()
        self._post(Quartz.kCGEventMouseMoved, x, y)
        time.sleep(0.01)
        self._post(Quartz.kCGEventLeftMouseDown, x, y)
        self.down = True

    def move(self, x, y):
        self._post(Quartz.kCGEventLeftMouseDragged if self.down else Quartz.kCGEventMouseMoved, x, y)

    def release(self):
        if not self.down:
            return
        x, y = self.pos if self.pos else mouse_pos()
        self._post(Quartz.kCGEventLeftMouseUp, x, y)
        self.down = False

    def release_at(self, x, y):
        """Let go where the pointer is now (the person is moving it: do not pull it back)."""
        if self.down:
            self._post(Quartz.kCGEventLeftMouseUp, x, y)
            self.down = False

    def moved_by_user(self, tol=24.0):
        """True when the pointer is, twice in a row, somewhere we did not put it: the person
        has taken the mouse."""
        if self.pos is None:
            return False
        x, y = mouse_pos()
        d = max(abs(x - self.pos[0]), abs(y - self.pos[1]))
        if self.prev is not None and time.perf_counter() - self.t_post < 0.25:
            # right after a jump of our own the system may still report where we were before
            # (or somewhere on the way): that is not the person's hand
            dp = max(abs(x - self.prev[0]), abs(y - self.prev[1]))
            on_way = _near_segment(x, y, self.prev, self.pos, tol)
            if dp <= tol or on_way:
                return False
        if d > 3 * tol:
            self.odd += 2                  # a big jump: that was a hand, not timing
        elif d > tol:
            self.odd += 1
        else:
            self.odd = 0
        return self.odd >= 2

    def forget(self):
        """The person has the mouse now: stop comparing against our last position."""
        self.pos = None
        self.prev = None
        self.odd = 0
