import sys
from unittest.mock import MagicMock

for m in ("mss", "numpy", "pyautogui", "pyperclip", "sounddevice", "websockets", "PIL", "theme"):
    sys.modules[m] = MagicMock()     # only the pure list builder is tested here

from live import element_lines

found = [("إغلاق", "ButtonControl", 0, 0, 40, 20), ("", "ButtonControl", 50, 0, 90, 20),
         ("", "EditControl", 100, 100, 300, 140), ("نص", "TextControl", 0, 0, 9, 9),
         ("برا", "ButtonControl", -500, 0, -400, 20), ("مكرر", "ButtonControl", 0, 0, 40, 20)]
assert element_lines(found, 1000, 1000) == ["إغلاق (زر) 20,10", "- (حقل كتابة) 200,120"]
print("ok")
