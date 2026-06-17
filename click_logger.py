"""Logs mouse click positions to the console and to out.txt.

Left-click anywhere to record the position. Press Esc to stop.

The console also shows the pixel color at each click, which you can use
for "wait" lines in out.txt (e.g. to wait for the Return Home button).
"""

import ctypes
from pathlib import Path

# Make the process DPI-aware so coordinates match physical pixels
ctypes.windll.shcore.SetProcessDpiAwareness(2)

from PIL import ImageGrab
from pynput import keyboard, mouse

OUT_FILE = Path(__file__).parent / "out.txt"


def get_pixel(x, y):
    img = ImageGrab.grab(bbox=(x, y, x + 1, y + 1))
    return img.getpixel((0, 0))[:3]


def on_click(x, y, button, pressed):
    if pressed:
        r, g, b = get_pixel(x, y)
        line = f"{x}, {y}"
        print(f"{line}   color: {r}, {g}, {b}   (wait line: wait {x}, {y}, {r}, {g}, {b})")
        with OUT_FILE.open("a") as f:
            f.write(line + "\n")


def main():
    print(f"Click anywhere to log positions to {OUT_FILE.name}. Press Esc to stop.")
    mouse_listener = mouse.Listener(on_click=on_click)
    mouse_listener.start()

    # Block until Esc is pressed
    with keyboard.Listener(on_press=lambda key: key != keyboard.Key.esc) as kl:
        kl.join()

    mouse_listener.stop()
    print("Stopped.")


if __name__ == "__main__":
    main()
