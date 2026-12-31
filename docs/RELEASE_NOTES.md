# F99 Control 1.1.0

An unofficial Linux app for the AULA F99 keyboard, connected by its USB cable.

## New in 1.1.0

- **Live effects:** a new page with aurora, fire, plasma, rain, starfield, lava lamp, comet and gradient sweep. You can change their colours, speed and brightness, and preview them before you press Start. They run while the app is open, also in the tray, and nothing is stored in the keyboard.
- **Light bar:** colour buttons that work in every mode. Choosing a colour switches the bar to Steady if it was off or cycling, and raises its brightness if that was 0.
- **Light bar stuck on green?** That is the battery display. Press Fn + right Shift to leave it. The Lighting page now says so.

Your settings, profiles and backups from 1.0.0 are kept.

## Install

Download `F99_Control-1.1.0-x86_64.AppImage`, then:

```sh
chmod +x F99_Control-1.1.0-x86_64.AppImage
./F99_Control-1.1.0-x86_64.AppImage
```

The first time, the app shows a command that gives you permission to configure the keyboard. Copy it and run it once in a terminal.

Needs x86_64 and glibc 2.34 or newer. Music mode also needs `parec` and `pactl`.

## Tested

On one real F99 (USB ID `258a:010c`): saving and reading back effects, colours, per-key colours, light bar, sleep, debounce, Windows key lock, system mode, the four key layers and macros up to 512 bytes; remapped keys in the Base layer; macro playback, including repeat by count and while held; music mode streaming; and, new in this version, changing the light bar colour. The live effects were tested with a simulated keyboard.

## Not confirmed yet

- Mouse actions
- How the Tap layer behaves
- What stops a macro set to "Repeat until another key is pressed"
- How the key lighting and the live effects look on the keyboard compared with the preview
- Recording macros with real key presses

## Limits

- No 2.4 GHz or Bluetooth
- The app does not write to the F99 Pro or other models
- No firmware update, battery level or polling rate
- 512 bytes for all macros together

See the [README](https://github.com/Jacob7122/aula-f99-linux-custom-gui#readme) for details, including how to go back to the original settings.
