#!/usr/bin/env python3
"""Black-box Azahar acceptance test using a runner-local Gemini TLS fixture.

No guest hooks, direct browser commands, certificate bypasses or personal
accounts. All interactions go through the emulator's actual input path.
The fixture and screenshots are synthetic CI data, not user browsing data.
"""
import json
import os
from pathlib import Path
import socketserver
import ssl
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
from PIL import Image, ImageChops

OUT = Path(os.environ["OUT"])
DATA = Path(os.environ["XDG_DATA_HOME"]) / "azahar-emu" / "sdmc" / "3ds" / "lagrange"
PID = int(sys.argv[1])
BASE = ("gemini://localhost:19650" if os.environ.get("ACCEPTANCE_CASE") == "scroll"
        else "gemini://127.0.0.1:19650")
RESULT = OUT / "session-results.json"
REQUESTS = OUT / "gemini-requests.jsonl"
stages = {}
lock = threading.Lock()
requests = []
connections = []


def run(*args, timeout=10):
    return subprocess.check_output(args, stderr=subprocess.STDOUT, timeout=timeout, text=True).strip()


def record(stage, status, detail=""):
    stages[stage] = {"status": status, "detail": detail}
    RESULT.write_text(json.dumps(stages, indent=2) + "\n")
    print(f"{stage}: {status}: {detail}", flush=True)


def alive():
    os.kill(PID, 0)


def wait_for(predicate, description, seconds=20):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        alive()
        result = predicate()
        if result:
            return result
        time.sleep(0.3)
    raise AssertionError(description)


class Capsule(socketserver.BaseRequestHandler):
    def handle(self):
        with lock:
            connections.append(time.monotonic())
        try:
            with self.server.context.wrap_socket(self.request, server_side=True) as conn:
                conn.settimeout(8)
                request = b""
                while not request.endswith(b"\r\n") and len(request) <= 1024:
                    block = conn.recv(1024)
                    if not block:
                        return
                    request += block
                url = request.decode("utf-8").strip()
                path = urlsplit(url).path
                if path == "/start" or path.startswith("/start/"):
                    body = "# PORT ACCEPTANCE ALPHA\n\n=> /second Open the second page\n\n"
                    body += "\n".join(f"Paragraph {i:02d}: Circle Pad scrolling fixture." for i in range(1, 80))
                elif path == "/second":
                    body = "# PORT ACCEPTANCE BRAVO\n\nSecond page reached via controller navigation.\n"
                else:
                    body = None
                # Record unsuccessful requests too, including cancelled URLs.
                with lock:
                    event = {"url": url, "tls": conn.version(), "cipher": conn.cipher()[0],
                             "status": 20 if body is not None else 51}
                    requests.append(event)
                    with REQUESTS.open("a") as f:
                        f.write(json.dumps(event) + "\n")
                if body is None:
                    conn.sendall(b"51 Not found\r\n")
                else:
                    conn.sendall(("20 text/gemini; charset=utf-8\r\n" + body + "\n").encode())
        except (OSError, ssl.SSLError, UnicodeError) as exc:
            with lock, (OUT / "gemini-server-errors.log").open("a") as f:
                f.write(repr(exc) + "\n")


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def requested(path, after=0):
    with lock:
        return any(item["url"] == BASE + path and item["status"] == 20 for item in requests[after:])


def screenshot(name):
    target = OUT / f"{name}.png"
    run("import", "-window", "root", str(target))
    with Image.open(target) as img:
        return img.convert("RGB")


def locate_screens(img):
    # The pinned default Azahar layout renders native-sized 400x240 and
    # 320x240 surfaces stacked centrally. Check the actual white edges in
    # the first-frame image rather than blindly clicking desktop positions.
    center = img.width // 2
    for y in range(20, img.height - 480):
        def light(x, yy):
            return min(img.getpixel((x, yy))) > 200
        def dark(x, yy):
            return max(img.getpixel((x, yy))) < 50
        if (light(center - 199, y + 5) and light(center + 199, y + 5)
                and dark(center - 201, y + 5) and dark(center + 201, y + 5)
                and light(center - 199, y + 230) and light(center + 199, y + 230)
                and dark(center - 199, y + 250) and light(center - 159, y + 290)
                and light(center + 159, y + 290)
                and dark(center - 161, y + 290)):
            # Find the first row of the actual top screen.
            top = y + 5
            while top > 0 and light(center - 199, top - 1) and dark(center - 201, top - 1):
                top -= 1
            return (center - 200, top, center + 200, top + 240), (center - 160, top + 240)
    raise AssertionError("Could not locate native-size dual screens; inspect 01-startup.png")


def guest_count(marker):
    try:
        return sum(marker in line for line in (DATA / "debug.log").read_text().splitlines())
    except OSError:
        return 0


def focus():
    return run("xdotool", "getwindowfocus")


def click(x, y):
    run("xdotool", "mousemove", str(x), str(y), "mousedown", "1")
    time.sleep(0.15)
    run("xdotool", "mouseup", "1")


def press(key, duration=0.15):
    run("xdotool", "keydown", key)
    time.sleep(duration)
    run("xdotool", "keyup", key)


def hold_axis(key, marker, main_window):
    """Leave a delivered axis held; caller must release in a finally block.

    Re-focus the actual emulator window and retry only if no guest event was
    observed. Do not turn a missed input or missing scroll into a pass.
    """
    previous = guest_count(marker)
    for attempt in range(3):
        run("xdotool", "keyup", key)
        run("xdotool", "windowfocus", main_window)
        time.sleep(0.35)
        if guest_count(marker) > previous:
            # The preceding attempt arrived late; do not double-scroll.
            return False
        run("xdotool", "keydown", key)
        try:
            wait_for(lambda: guest_count(marker) > previous,
                     f"Circle Pad {key} axis not received by guest", 4)
            return True
        except AssertionError:
            run("xdotool", "keyup", key)
            print(f"Circle Pad {key} input retry {attempt+1}/3, focus={focus()}", flush=True)
        except BaseException:
            run("xdotool", "keyup", key)
            raise
    if guest_count(marker) > previous:
        return False
    raise AssertionError(f"Circle Pad {key} axis not received by guest after refocus/retries")


def keyboard_box(img, top):
    # The native Qt dialog is a distinct, small focused X11 window.
    # Do not assume black pixels surround it: saved failure screenshots
    # show a valid dialog over the white Lagrange page. Check geometry
    # and the dialog's own light-gray border instead.
    try:
        geom = dict(line.split("=", 1) for line in
                    run("xdotool", "getwindowgeometry", "--shell", focus()).splitlines()
                    if "=" in line)
        x, y, w, h = (int(geom[k]) for k in ("X", "Y", "WIDTH", "HEIGHT"))
        if not (180 <= w <= 350 and 75 <= h <= 150):
            return None
        if not (0 <= x < x+w <= img.width and 0 <= y < y+h <= img.height):
            return None
        # Ignore the underlying app's color; validate the dialog itself.
        r, g, b = img.getpixel((x + 3, y + 3))
        if 220 <= r <= 249 and abs(r-g) <= 3 and abs(r-b) <= 3:
            return x, y, x+w, y+h
    except (KeyError, ValueError, subprocess.SubprocessError):
        pass
    return None

def open_keyboard(top, bottom, name):
    before = guest_count("LAGRANGE_3DS_SWKBD_OPEN")
    click(bottom[0] + 100, bottom[1] + 23)
    wait_for(lambda: guest_count("LAGRANGE_3DS_SWKBD_OPEN") > before,
             "Guest did not request native keyboard (check host modal dialogs)", 15)
    box = wait_for(lambda: keyboard_box(screenshot(name), top),
                   "Guest requested keyboard but Qt dialog not found", 15)
    print(f"Keyboard bounds: {box}; focused window: {focus()}", flush=True)
    return box


def type_address(box, address, name):
    x1, y1, x2, y2 = box
    click((x1 + x2) // 2, y2 - 52)
    time.sleep(0.3)
    before = screenshot(name + "-before").crop((x1 + 12, y2 - 64, x2 - 12, y2 - 41))
    run("xdotool", "key", "ctrl+a")
    run("xdotool", "type", "--clearmodifiers", "--delay", "35", address)
    time.sleep(0.3)
    after = screenshot(name).crop((x1 + 12, y2 - 64, x2 - 12, y2 - 41))
    if difference(before, after) < 0.015:
        raise AssertionError("Keyboard input field did not visibly change after typing")


def keyboard_results():
    path = Path(os.environ["XDG_DATA_HOME"]) / "azahar-emu" / "log" / "azahar_log.txt"
    try:
        return [line for line in path.read_text(errors="replace").splitlines()
                if "SWKBD input dialog finished, text=" in line]
    except OSError:
        return []


def finish_keyboard(box, top, main_window, submit, address=""):
    x1, y1, x2, y2 = box
    previous = len(keyboard_results())
    # Use actual OK/Cancel buttons. Escape returned an invalid applet
    # button code (143) in the previous emulator run.
    click(x1 + round((x2-x1) * (0.315 if submit else 0.745)), y2 - 23)
    expected = f"text={address if submit else ''}, button={1 if submit else 0}"
    def result():
        lines = keyboard_results()[previous:]
        return lines[0] if lines else None
    line = wait_for(result, "Azahar did not report a software keyboard result", 12)
    print(line, flush=True)
    if expected not in line:
        raise AssertionError(f"Unexpected software keyboard result: {line}; expected {expected}")
    # Host dialog completion is not proof the guest returned from libctru.
    # Require the corresponding guest result and resume before proceeding.
    path = DATA / "debug.log"
    expected_guest = "LAGRANGE_3DS_SWKBD_CONFIRM" if submit else "LAGRANGE_3DS_SWKBD_CANCEL"
    expected_launches = 1  # independent scenario, fresh browser process
    def guest_resumed():
        try:
            log = path.read_text(errors="replace")
            return (expected_guest in log and
                    log.count("LAGRANGE_3DS_SWKBD_RESUME") >= expected_launches)
        except OSError:
            return False
    wait_for(guest_resumed, "Guest did not complete native keyboard return/resume", 15)
    time.sleep(1)
    if path.read_text(errors="replace").count("LAGRANGE_3DS_SWKBD_OPEN") != expected_launches:
        raise AssertionError("Guest opened an unexpected extra software keyboard")
    wait_for(lambda: keyboard_box(screenshot("keyboard-after-submit" if submit else "keyboard-after-cancel"), top) is None,
             "Software keyboard remained visible or reopened after button click", 12)
    run("xdotool", "windowfocus", main_window)
    time.sleep(0.5)


def difference(a, b):
    # Count visibly changed pixels, ignoring tiny antialiasing differences.
    diff = ImageChops.difference(a, b).convert("L")
    return sum(diff.histogram()[24:]) / (a.width * a.height)


def changed_page(top, previous, name, minimum=0.015):
    def check():
        current = screenshot(name).crop(top)
        return current if difference(previous, current) >= minimum else None
    current = wait_for(check, f"No significant upper-screen change for {name}", 20)
    time.sleep(1.0)
    return screenshot(name).crop(top)


def restored_page(top, reference, name):
    def check():
        img = screenshot(name).crop(top)
        # The small selected-link highlight and pointer can differ.
        return img if difference(reference, img) < 0.025 else None
    return wait_for(check, f"Upper screen did not return to expected page for {name}", 15)


def session(server, rotated):
    scenario = os.environ["ACCEPTANCE_CASE"]
    cases = {
        "menu": ("touch_menu",),
        "settings": ("settings_panel",),
        "keyboard": ("keyboard_cancel", "shoulder_zoom"),
        "scroll": ("keyboard_submit", "gemini_tls", "page_render", "circle_pad"),
        "navigation": ("keyboard_submit", "gemini_tls", "page_render", "dpad_link",
                       "back", "forward", "history_write", "tofu_rotation"),
    }
    if scenario not in cases:
        raise ValueError(f"Unknown acceptance scenario: {scenario}")
    current = "layout"
    for stage in ("layout", *cases[scenario]):
        record(stage, "pending")
    try:
        time.sleep(4)
        initial = screenshot("01-startup")
        top, bottom = locate_screens(initial)
        main_window = focus()
        record(current, "pass", f"top={top}, bottom={bottom}, focus={main_window}")
        bottom_rect = (bottom[0], bottom[1], bottom[0] + 320, bottom[1] + 240)
        if scenario == "menu":
            current = "touch_menu"
            bottom_rect = (bottom[0], bottom[1], bottom[0] + 320, bottom[1] + 240)
            # Menu icon is the last bottom toolbar button. Opening it must
            # alter the touchscreen but not cover or move the upper document.
            menu_before = guest_count("UI_MENU_OPEN")
            click(bottom[0] + 288, bottom[1] + 225)
            def menu_visible():
                shot = screenshot("01-menu")
                return shot if (guest_count("UI_MENU_OPEN") > menu_before and
                                difference(initial.crop(bottom_rect), shot.crop(bottom_rect)) > 0.02) else None
            try:
                menu = wait_for(menu_visible, "Touch did not open bottom menu", 5)
            except AssertionError:
                # Older Qt builds can miss the first click while regaining window focus.
                click(bottom[0] + 288, bottom[1] + 225)
                menu = wait_for(menu_visible, "Touch did not open bottom menu after retry", 10)
            if difference(initial.crop(top), menu.crop(top)) > 0.025:
                raise AssertionError("Menu obscured upper document")
            wait_for(lambda: guest_count("UI_CLICK_ACTIVATED") > 0,
                     "GUI button did not invoke click feedback", 5)
            # Audio availability is platform-dependent (DSP firmware on
            # physical hardware); do not mistake a queued sample for sound.
            if guest_count("UI_CLICK_AUDIO_READY"):
                wait_for(lambda: guest_count("UI_CLICK_QUEUED") > 0,
                         "Ready click stream did not queue the activation sample", 5)
            # Actual touchscreen gesture, not a controller substitute.
            stylus_moved = guest_count("UI_STYLUS_SCROLL")
            closed_before_drag = guest_count("UI_MENU_CLOSED")
            run("xdotool", "mousemove", str(bottom[0]+160), str(bottom[1]+190))
            run("xdotool", "mousedown", "1")
            try:
                for y in range(180, 55, -10):
                    run("xdotool", "mousemove", str(bottom[0]+160), str(bottom[1]+y))
                    time.sleep(0.08)
            finally:
                run("xdotool", "mouseup", "1")
            wait_for(lambda: guest_count("UI_STYLUS_SCROLL") > stylus_moved,
                     "Stylus did not scroll overflow menu", 10)
            stylus_frame = screenshot("01-stylus-scrolled")
            if difference(menu.crop(bottom_rect), stylus_frame.crop(bottom_rect)) < 0.02:
                raise AssertionError("Stylus gesture did not visibly move menu")
            if guest_count("UI_MENU_CLOSED") != closed_before_drag:
                raise AssertionError("Stylus drag unexpectedly activated/dismissed menu")
            if difference(initial.crop(top), stylus_frame.crop(top)) > 0.025:
                raise AssertionError("Stylus scrolling affected upper screen")
            menu = stylus_frame
            faded = guest_count("UI_OVERFLOW_FADE")
            moved = guest_count("UI_OVERFLOW_SCROLL")
            try:
                hold_axis("Up", "PAD_AXIS 1 0 ", main_window)
                wait_for(lambda: guest_count("UI_OVERFLOW_SCROLL") > moved,
                         "Circle Pad did not move an overflow widget", 10)
                scrolled_menu = wait_for(
                    lambda: (shot if difference(menu.crop(bottom_rect), (shot := screenshot("01-menu-scrolled")).crop(bottom_rect)) > 0.02 else None),
                    "No visible lower-screen menu scrolling", 10)
            finally:
                run("xdotool", "keyup", "Up")
            if difference(initial.crop(top), scrolled_menu.crop(top)) > 0.025:
                raise AssertionError("Menu scrolling changed upper document")
            wait_for(lambda: guest_count("UI_OVERFLOW_FADE") > faded,
                     "Scrolled menu did not complete overflow fade", 15)
            screenshot("01-menu-faded")
            closed = guest_count("UI_MENU_CLOSED")
            press("s", 0.35)
            wait_for(lambda: guest_count("UI_MENU_CLOSED") > closed,
                     "Physical B did not close menu", 15)
            def menu_dismissed():
                shot = screenshot("01-menu-closed")
                return shot if difference(initial.crop(bottom_rect), shot.crop(bottom_rect)) < 0.035 else None
            wait_for(menu_dismissed, "Menu close event did not restore the lower screen", 10)
            record(current, "pass", "Touch opened menu; stylus drag and Circle Pad moved it on lower LCD; delayed fade completed; B dismissed it")

        elif scenario == "settings":
            current = "settings_panel"
            # Use the controller to open the actual Settings item; verify that
            # menu focus is independent of mouse position and the upper LCD
            # stays unchanged through the resulting settings sheet.
            focus_before = guest_count("UI_SETTINGS_FOCUS")
            settings_before = guest_count("UI_SETTINGS_READY")
            menu_before = guest_count("UI_MENU_OPEN")
            click(bottom[0] + 288, bottom[1] + 225)
            try:
                wait_for(lambda: guest_count("UI_MENU_OPEN") > menu_before, "Menu did not open", 5)
            except AssertionError:
                click(bottom[0] + 288, bottom[1] + 225)
                wait_for(lambda: guest_count("UI_MENU_OPEN") > menu_before, "Menu did not open after retry", 10)
            for _ in range(16):
                if guest_count("UI_SETTINGS_FOCUS") > focus_before:
                    break
                press("g", 0.2)
                time.sleep(0.25)
            wait_for(lambda: guest_count("UI_SETTINGS_FOCUS") > focus_before,
                     "D-pad did not focus Settings", 5)
            menu_frame = screenshot("01-settings-menu")
            press("a", 0.35)
            # Wait for real Settings, not merely a change from startup.
            wait_for(lambda: guest_count("UI_SETTINGS_READY") > settings_before,
                     "A did not complete Settings initialization", 20)
            def settings_visible():
                shot = screenshot("01-settings")
                return shot if (difference(initial.crop(bottom_rect), shot.crop(bottom_rect)) > 0.02 and
                                difference(menu_frame.crop(bottom_rect), shot.crop(bottom_rect)) > 0.05) else None
            settings = wait_for(settings_visible, "Settings opened without replacing the menu", 20)
            # Give the guest a full input-poll opportunity after presenting the new sheet.
            time.sleep(1.0)
            settings = screenshot("01-settings")
            if difference(initial.crop(top), settings.crop(top)) > 0.025:
                raise AssertionError("Settings obscured upper document")
            closed = guest_count("UI_SETTINGS_CLOSED")
            b_received = guest_count("PAD_BUTTON 0 ")
            # Hold the physical B key until the guest observes it (bounded).
            # No repeated press after delivery: avoid accidental browser Back.
            run("xdotool", "keydown", "s")
            try:
                wait_for(lambda: guest_count("PAD_BUTTON 0 ") > b_received,
                         "Physical B was not delivered to the guest", 8)
            finally:
                run("xdotool", "keyup", "s")
            wait_for(lambda: guest_count("UI_SETTINGS_CLOSED") > closed,
                     "Guest received B but did not dismiss Settings", 20)
            wait_for(lambda: difference(screenshot("01-settings-closed").crop(bottom_rect),
                                        initial.crop(bottom_rect)) < 0.035,
                     "Settings close event did not restore lower screen", 10)
            record(current, "pass", "D-pad and A opened Settings within touchscreen; B dismissed it")

        elif scenario == "keyboard":
            current = "keyboard_cancel"
            box = open_keyboard(top, bottom, "02-keyboard-cancel")
            type_address(box, BASE + "/cancelled", "02-keyboard-cancel-typed")
            finish_keyboard(box, top, main_window, False)
            time.sleep(1)
            if requests:
                raise AssertionError("Cancelled address unexpectedly reached the Gemini fixture")
            record(current, "pass", "Keyboard closed; fixture received no request")
            current = "shoulder_zoom"
            before = screenshot("02-before-zoom")
            # Azahar default Q/W map to physical L/R.
            run("xdotool", "windowfocus", main_window)
            changes = guest_count("UI_DOC_ZOOM")
            press("w", 0.4)
            wait_for(lambda: guest_count("UI_DOC_ZOOM") > changes, "R did not change document zoom", 10)
            zoomed = changed_page(top, before.crop(top), "02-zoomed")
            changes = guest_count("UI_DOC_ZOOM")
            press("q", 0.4)
            wait_for(lambda: guest_count("UI_DOC_ZOOM") > changes, "L did not change document zoom", 10)
            restored_page(top, before.crop(top), "02-zoom-restored")
            if difference(before.crop(bottom_rect), screenshot("02-after-zoom").crop(bottom_rect)) > 0.035:
                raise AssertionError("Shoulder zoom changed the bottom controls")
            record(current, "pass", "R increased and L restored document text size; bottom controls unchanged")

        else:
            current = "keyboard_submit"
            box = open_keyboard(top, bottom, "03-keyboard-open")
            start_path = ("/start/long-address-that-wraps-across-multiple-lines-on-the-nintendo-3ds"
                          if scenario == "scroll" else "/start")
            type_address(box, BASE + start_path, "03-keyboard-address")
            finish_keyboard(box, top, main_window, True, BASE + start_path)
            record(current, "pass", "Address submitted through the native software keyboard")

            current = "gemini_tls"
            wait_for(lambda: requested(start_path), "Fixture received no successful start Gemini request", 25)
            if scenario == "scroll":
                wait_for(lambda: any(guest_count(f"UI_URL_WRAP {n} ") for n in range(2, 6)),
                         "Long address did not expand within the lower viewport", 10)
                record("url_wrap", "pass", "Long Gemini URL submitted intact; address bar expanded to multiple lines")
            record(current, "pass", "Runner-local TLS server received exact URL and sent status 20")

            current = "page_render"
            alpha = changed_page(top, initial.crop(top), "04-alpha")
            record(current, "pass", "Upper framebuffer changed after successful Gemini response; inspect screenshot for text")

            if scenario == "scroll":
                current = "circle_pad"
                # Azahar defaults: Arrow keys = Circle Pad, T/G/F/H = D-pad.
                try:
                    hold_axis("Down", "PAD_AXIS 1 1 ", main_window)
                    scrolled = changed_page(top, alpha, "05-scrolled")
                finally:
                    run("xdotool", "keyup", "Down")
                # The release may already have been observed; allow a short settle.
                time.sleep(0.5)
                try:
                    hold_axis("Up", "PAD_AXIS 1 0 ", main_window)
                    restored_page(top, alpha, "06-scroll-restored")
                finally:
                    run("xdotool", "keyup", "Up")
                record(current, "pass", f"Scroll moved {difference(alpha, scrolled):.1%} of upper-screen pixels and returned")

            else:
                current = "dpad_link"
                # Verify actual guest selection separately from a page request.
                selected = guest_count("PAD_LINK_SELECT 1 ")
                press("g", 0.25)
                wait_for(lambda: guest_count("PAD_LINK_SELECT 1 ") > selected,
                         "D-pad Down did not select a visible link", 10)
                screenshot("07-link-selected")
                opened = guest_count("PAD_LINK_OPEN ")
                press("a", 0.25)
                wait_for(lambda: guest_count("PAD_LINK_OPEN ") > opened,
                         "A did not activate selected link", 10)
                wait_for(lambda: requested("/second"), "Selected link did not request second page", 25)
                bravo = changed_page(top, alpha, "08-bravo")
                record(current, "pass", "Controller selected and opened the fixture's relative link")

                current = "back"
                press("s", 0.25)  # physical B
                restored_page(top, alpha, "09-back")
                record(current, "pass", "Physical B restored first page")

                current = "forward"
                click(bottom[0] + 96, bottom[1] + 218)
                restored_page(top, bravo, "10-forward")
                record(current, "pass", "Touchscreen forward arrow restored second page")

                current = "history_write"
                history = DATA / "visited.lst"
                def history_saved():
                    try:
                        text = history.read_text()
                        return text if BASE + "/start" in text and BASE + "/second" in text else None
                    except (OSError, UnicodeError):
                        return None
                saved = wait_for(history_saved, "Both fixture URLs not found in visited.lst", 45)
                (OUT / "visited-fixture.lst").write_text(saved)
                record(current, "pass", "Both URLs saved by browser to virtual SD; relaunch verification is separate")

                current = "tofu_rotation"
                trusted = DATA / "trusted.lst"
                def pin():
                    try:
                        return next((line.split()[-1] for line in trusted.read_text().splitlines()
                                     if line.startswith("127.0.0.1;19650 ")), None)
                    except OSError:
                        return None
                original = wait_for(pin, "First-use certificate was not pinned", 10)
                if len(original) != 64 or any(ch not in "0123456789abcdef" for ch in original.lower()):
                    raise AssertionError("Stored public-key fingerprint is not SHA-256 hex")
                server.context = rotated
                with lock:
                    attempts = len(connections)
                    request_count = len(requests)
                # Physical touchscreen reload control; do not accept the warning.
                click(bottom[0] + 304, bottom[1] + 20)
                wait_for(lambda: len(connections) > attempts,
                         "Reload did not attempt a connection to rotated certificate", 15)
                changed_page(top, bravo, "11-untrusted-certificate")
                time.sleep(1)
                if len(requests) != request_count:
                    raise AssertionError("Browser sent a Gemini request after untrusted key rotation")
                if pin() != original:
                    raise AssertionError("Browser silently replaced the pinned public key")
                record(current, "pass", "Changed self-signed key rejected; no application request and original pin retained")
    except Exception as exc:
        record(current, "fail", str(exc))
        screenshot("99-failure")
        for stage, result in list(stages.items()):
            if result["status"] == "pending":
                record(stage, "blocked", f"Prerequisite {current} failed")
        raise


def main():
    # Key/cert remain in a temporary directory and are never uploaded.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        cert = Path(tmp) / "cert.pem"
        key = Path(tmp) / "key.pem"
        run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
            "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost",
            "-keyout", str(key), "-out", str(cert), timeout=20)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert, key)
        rotated_cert = Path(tmp) / "rotated.pem"
        rotated_key = Path(tmp) / "rotated-key.pem"
        run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
            "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
            "-keyout", str(rotated_key), "-out", str(rotated_cert), timeout=20)
        rotated = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        rotated.minimum_version = ssl.TLSVersion.TLSv1_2
        rotated.load_cert_chain(rotated_cert, rotated_key)
        with Server(("127.0.0.1", 19650), Capsule) as server:
            server.context = context
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                session(server, rotated)
            finally:
                server.shutdown()
                thread.join(timeout=3)


if __name__ == "__main__":
    main()
