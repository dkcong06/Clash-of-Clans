"""Step-through test version of farm.py.

Runs the actions listed in out.txt, but waits for you to press Space
before each action, so you can verify every click/key one at a time.

Supported line formats:
  "199, 915 attack button"  -> click at (199, 915); text after the numbers
                               is an optional label
  "press Q"                 -> press the Q key
  "zoom out"                -> scroll-wheel down at screen center to fully
                               zoom out (normalizes the camera)
Blank lines are ignored.

Space = do the next action, Esc = cancel.
"""

import ctypes
import threading
import time
from pathlib import Path

# Make the process DPI-aware so coordinates match physical pixels
ctypes.windll.shcore.SetProcessDpiAwareness(2)

from PIL import ImageGrab
from pynput.keyboard import Controller as KeyboardController, Key, Listener
from pynput.mouse import Button, Controller as MouseController

OUT_FILE = Path(__file__).parent / "out.txt"

mouse = MouseController()
keyboard = KeyboardController()

ZOOM_OUT_TICKS = 15  # scroll-down ticks; the game clamps at max zoom-out

cancelled = threading.Event()
step = threading.Event()


def screen_center():
    user32 = ctypes.windll.user32
    return user32.GetSystemMetrics(0) // 2, user32.GetSystemMetrics(1) // 2


def zoom_out():
    mouse.position = screen_center()
    time.sleep(0.1)
    for _ in range(ZOOM_OUT_TICKS):
        mouse.scroll(0, -1)
        time.sleep(0.05)


COLOR_TOLERANCE = 20
WAIT_TIMEOUT = 240
WAIT_POLL_INTERVAL = 1

# "end battle" settings (keep in sync with farm.py)
BATTLE_TIMEOUT = 60
RETURN_HOME_POS = (1000, 914)
RETURN_HOME_COLOR = (98, 164, 25)
SURRENDER_POS = (235, 812)
SURRENDER_CONFIRM_POS = (1158, 657)


def get_pixel(x, y):
    img = ImageGrab.grab(bbox=(x, y, x + 1, y + 1))
    return img.getpixel((0, 0))[:3]


def wait_for_pixel(x, y, color, timeout=WAIT_TIMEOUT):
    """Polls until the pixel at (x, y) is close to color. Returns True on match."""
    deadline = time.time() + timeout
    while not cancelled.is_set() and time.time() < deadline:
        actual = get_pixel(x, y)
        if all(abs(a - b) <= COLOR_TOLERANCE for a, b in zip(actual, color)):
            return True
        time.sleep(WAIT_POLL_INTERVAL)
    return False


def click(x, y):
    mouse.position = (x, y)
    time.sleep(0.1)  # let the cursor settle before clicking
    mouse.click(Button.left)


def end_battle():
    print(f"Waiting up to {BATTLE_TIMEOUT}s for the battle to end...")
    ended = wait_for_pixel(*RETURN_HOME_POS, RETURN_HOME_COLOR, timeout=BATTLE_TIMEOUT)
    if cancelled.is_set():
        return
    if not ended:
        print("Battle still going, surrendering")
        click(*SURRENDER_POS)
        time.sleep(1)
        click(*SURRENDER_CONFIRM_POS)
        # after surrendering the end screen always appears; just give it a second
        time.sleep(1)
    print("Returning home")
    click(*RETURN_HOME_POS)


def on_key_press(key):
    if key == Key.esc:
        cancelled.set()
        step.set()  # wake up the main loop so it can exit
        return False  # stop the listener
    if key == Key.space:
        step.set()


def wait_for_space():
    step.clear()
    step.wait()
    return not cancelled.is_set()


def load_actions():
    actions = []
    for line in OUT_FILE.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        if line.lower().startswith("zoom"):
            actions.append(("zoom", None))
        elif line.lower().startswith("end"):
            actions.append(("end", None))
        elif line.lower().startswith("wait"):
            nums = [int(n) for n in line[4:].replace(",", " ").split()]
            x, y, r, g, b = nums
            actions.append(("wait", (x, y, (r, g, b))))
        elif line.lower().startswith("press"):
            key = line.split(maxsplit=1)[1].strip()
            actions.append(("press", key))
        else:
            x_part, rest = line.split(",", 1)
            parts = rest.strip().split(maxsplit=1)
            x = int(x_part)
            y = int(parts[0])
            label = parts[1] if len(parts) > 1 else ""
            actions.append(("click", (x, y, label)))
    return actions


def main():
    actions = load_actions()
    listener = Listener(on_press=on_key_press)
    listener.start()

    print(f"Loaded {len(actions)} actions. Space = next action, Esc = cancel.")

    for i, (kind, data) in enumerate(actions, 1):
        if kind == "zoom":
            print(f"[{i}/{len(actions)}] Next: zoom out  (Space to do it)")
        elif kind == "end":
            print(f"[{i}/{len(actions)}] Next: end battle  (Space to do it)")
        elif kind == "wait":
            x, y, color = data
            print(f"[{i}/{len(actions)}] Next: wait for pixel ({x}, {y}) = {color}  (Space to do it)")
        elif kind == "press":
            print(f"[{i}/{len(actions)}] Next: press '{data}'  (Space to do it)")
        else:
            x, y, label = data
            print(f"[{i}/{len(actions)}] Next: click ({x}, {y}) {label}  (Space to do it)")

        if not wait_for_space():
            print("Cancelled.")
            return

        if kind == "zoom":
            zoom_out()
        elif kind == "end":
            end_battle()
        elif kind == "wait":
            x, y, color = data
            print("Waiting...")
            if wait_for_pixel(x, y, color):
                print("Pixel matched.")
            else:
                print(f"Pixel never matched after {WAIT_TIMEOUT}s.")
        elif kind == "press":
            keyboard.tap(data.lower())
        else:
            x, y, label = data
            mouse.position = (x, y)
            time.sleep(0.1)  # let the cursor settle before clicking
            mouse.click(Button.left)

    print("Done.")
    listener.stop()


if __name__ == "__main__":
    main()
