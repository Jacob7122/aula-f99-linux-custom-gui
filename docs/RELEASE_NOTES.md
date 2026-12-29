# F99 Control 1.0.0

First release of an unofficial Linux app for the AULA F99 keyboard, connected by its USB cable.

## What it does

- Lighting effects, light bar and per-key colours
- Key assignments in four layers, and macros
- Music mode that follows the sound the computer plays
- Profiles, a backup of your original settings, and keyboard settings such as sleep and debounce

## Install

Download `F99_Control-1.0.0-x86_64.AppImage`, then:

```sh
chmod +x F99_Control-1.0.0-x86_64.AppImage
./F99_Control-1.0.0-x86_64.AppImage
```

The first time, the app shows a command that gives you permission to configure the keyboard. Copy it and run it once in a terminal.

Needs x86_64 and glibc 2.34 or newer. Music mode also needs `parec` and `pactl`.

## Tested

On one real F99 (USB ID `258a:010c`): saving and reading back effects, colours, per-key colours, light bar, sleep, debounce, Windows key lock, system mode, the four key layers and macros up to 512 bytes; remapped keys in the Base layer; macro playback, including repeat by count and while held; and music mode streaming.

## Not confirmed yet

- Mouse actions
- How the Tap layer behaves
- What stops a macro set to "Repeat until another key is pressed"
- How the lighting looks on the keyboard compared with the preview
- Recording macros with real key presses

## Limits

- No 2.4 GHz or Bluetooth
- The app does not write to the F99 Pro or other models
- No firmware update, battery level or polling rate
- 512 bytes for all macros together

See the [README](https://github.com/Jacob7122/aula-f99-linux-custom-gui#readme) for details, including how to go back to the original settings.
