# SkyHand desktop

Voice assistant that controls your Windows computer, using the Gemini Live API.
A small floating pointer lives on your screen; what you say and what it does appear beside it.

## Use

Run `SkyHand-Computer.exe`. On first start paste your Gemini key (saved in your home folder as
`.skyhand-desktop.json`, in plain text).

| To | Do |
|---|---|
| Start / stop | Click the pointer |
| Move it | Drag it |
| Menu (type, mute, follow mouse, settings, hide, exit) | Right-click the pointer |
| Type a command | Ctrl+Alt+T, or click the bubble |
| Mute the microphone | Ctrl+Alt+Space |
| Stop | Ctrl+Alt+X, or say "وقف" |
| Hide / show | Ctrl+Alt+S |
| Exit | Ctrl+Alt+Q |

Saying "وقف" drops the actions that have not run yet. Moving the mouse into a screen corner
only blocks the next mouse or keyboard action.

## From source (Windows)

    pip install -r requirements.txt
    python main.py
