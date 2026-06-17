"""Runs the actions listed in out.txt, in order.

Supported line formats:
  "199, 915 attack button"  -> click at (199, 915); text after the numbers
                               is an optional label
  "press Q"                 -> press the Q key
  "zoom out"                -> scroll-wheel down at screen center to fully
                               zoom out (normalizes the camera)
  "wait 860, 960, 255, 204, 68"
                            -> wait until the pixel at (860, 960) becomes
                               roughly the color RGB(255, 204, 68); use
                               click_logger.py to find these values
  "end battle"              -> wait up to BATTLE_TIMEOUT for the Return Home
                               button; if it doesn't appear, surrender, then
                               return home either way
Blank lines are ignored.

Set LOOPS below to run the whole list multiple times (0 = forever).
Press Esc at any time to cancel.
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

START_DELAY = 3  # seconds before the first action, so you can switch windows
ACTION_DELAY = 1  # seconds between actions

LOOPS = 40  # how many times to run the whole action list; 0 = repeat forever
LOOP_DELAY = 5  # seconds to wait after the last action before the next run

COLOR_TOLERANCE = 20  # max per-channel difference for a "wait" pixel match
WAIT_TIMEOUT = 240  # give up on a "wait" after this many seconds
WAIT_POLL_INTERVAL = 1  # seconds between pixel checks

# "end battle" settings
BATTLE_TIMEOUT = 60  # max seconds (counted from the 'R' press) to wait for the battle to end
TIMER_KEY = "r"  # pressing this key starts the battle timer
RETURN_HOME_POS = (1000, 914)
RETURN_HOME_COLOR = (98, 164, 25)
SURRENDER_POS = (235, 812)  # the End Battle / surrender button
SURRENDER_CONFIRM_POS = (1158, 657)  # the Okay confirmation button

mouse = MouseController()
keyboard = KeyboardController()

ZOOM_OUT_TICKS = 15  # scroll-down ticks; the game clamps at max zoom-out

cancelled = threading.Event()


def screen_center():
    user32 = ctypes.windll.user32
    return user32.GetSystemMetrics(0) // 2, user32.GetSystemMetrics(1) // 2


def zoom_out():
    mouse.position = screen_center()
    time.sleep(0.1)
    for _ in range(ZOOM_OUT_TICKS):
        mouse.scroll(0, -1)
        time.sleep(0.05)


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
        sleep_unless_cancelled(WAIT_POLL_INTERVAL)
    return False


def click(x, y):
    mouse.position = (x, y)
    time.sleep(0.1)  # let the cursor settle before clicking
    mouse.click(Button.left)


def end_battle(timer_start):
    """Waits for the battle to end (or surrenders once BATTLE_TIMEOUT seconds
    have passed since timer_start), then clicks Return Home."""
    elapsed = time.time() - timer_start if timer_start is not None else 0
    remaining = max(0, BATTLE_TIMEOUT - elapsed)
    print(f"Waiting up to {remaining:.0f}s for the battle to end...")
    ended = wait_for_pixel(*RETURN_HOME_POS, RETURN_HOME_COLOR, timeout=remaining)
    if cancelled.is_set():
        return
    if not ended:
        print("Time is up, surrendering")
        click(*SURRENDER_POS)
        sleep_unless_cancelled(ACTION_DELAY)
        click(*SURRENDER_CONFIRM_POS)
        # after surrendering the end screen always appears; just give it a second
        sleep_unless_cancelled(1)
    if cancelled.is_set():
        return
    print("Returning home")
    click(*RETURN_HOME_POS)


def on_key_press(key):
    if key == Key.esc:
        cancelled.set()
        return False  # stop the listener


def sleep_unless_cancelled(seconds):
    """Sleeps, but wakes up immediately if Esc is pressed."""
    cancelled.wait(timeout=seconds)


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

    print(f"Loaded {len(actions)} actions. Starting in {START_DELAY}s... (Esc to cancel)")
    sleep_unless_cancelled(START_DELAY)

    run = 0
    while not cancelled.is_set() and (LOOPS == 0 or run < LOOPS):
        run += 1
        print(f"--- Run {run}{'' if LOOPS == 0 else f'/{LOOPS}'} ---")
        timer_start = None

        for kind, data in actions:
            if cancelled.is_set():
                break
            if kind == "zoom":
                print("Zooming out")
                zoom_out()
            elif kind == "end":
                end_battle(timer_start)
            elif kind == "wait":
                x, y, color = data
                print(f"Waiting for pixel ({x}, {y}) to become {color}...")
                if not wait_for_pixel(x, y, color):
                    if not cancelled.is_set():
                        print(f"Pixel never matched after {WAIT_TIMEOUT}s, stopping.")
                        cancelled.set()
                    break
            elif kind == "press":
                print(f"Pressing '{data}'")
                keyboard.tap(data.lower())
                if data.lower() == TIMER_KEY:
                    timer_start = time.time()
                    print("Battle timer started")
            else:
                x, y, label = data
                print(f"Clicking ({x}, {y}) {label}")
                click(x, y)
            sleep_unless_cancelled(ACTION_DELAY)

        if not cancelled.is_set() and (LOOPS == 0 or run < LOOPS):
            print(f"Waiting {LOOP_DELAY}s before the next run...")
            sleep_unless_cancelled(LOOP_DELAY)

    if cancelled.is_set():
        print("Cancelled.")
    else:
        print("Done.")
    listener.stop()


if __name__ == "__main__":
    main()
