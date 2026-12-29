# SkyHand desktop

Voice assistant that controls your Windows computer, using the Gemini Live API.
A small floating pointer lives on your screen; what you say and what it does appear beside it.

## Use

Right-click the pointer for the chat (Ctrl+Alt+C) and the settings: colours, pointer shapes, voice, dialect.
The developer is Rayan (ريان).

Run `SkyHand-Computer.exe`. On first start paste your Gemini key (saved in your home folder as
`.skyhand-desktop.json`, in plain text).

| To | Do |
|---|---|
| Start / stop | Click the pointer |
| Talk, or open the type box | Ctrl+Space |
| Move it | Drag it |
| Menu (type, mute, follow mouse, history, settings, hide, exit) | Right-click the pointer |
| Type a command | Ctrl+Alt+T, or click the bubble |
| Mute the microphone | Ctrl+Alt+Space |
| Cancel the task it is doing | Esc, or just move the mouse yourself |
| Stop | Ctrl+Alt+X, or say "وقف" |
| Hide / show | Ctrl+Alt+S |
| Exit | Ctrl+Alt+Q |

Ask "وين زر ...؟" and it frames the spot on the screen instead of clicking it.

While it is running, a screenshot is sent to Gemini when you speak or type and after each action.
Mute it or stop it when something private is on the screen.

Saying "وقف" drops the actions that have not run yet. Moving the mouse into a screen corner
only blocks the next mouse or keyboard action.

## From source (Windows)

    pip install -r requirements.txt
    python main.py
