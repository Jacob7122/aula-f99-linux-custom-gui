# F99 Control

An unofficial native Linux app for the AULA F99 keyboard, connected by its USB cable. It changes lighting, key assignments, macros and keyboard settings, and stores them in the keyboard. Written in Python with PySide6 (Qt 6).

![The Lighting page, in demo mode](docs/lighting.png)

## Features

- **Lighting:** 14 built-in effects with brightness, speed and colour where the effect has them, plus the light bar.
- **Custom colours:** a colour for each key, with an optional preview on the keyboard while you edit.
- **Keys:** change or disable keys in the Base, Fn, Fn2 and Tap layers. A key can send another key, a combination, a media key, a mouse action, a command or a macro.
- **Macros:** record or build them event by event, edit the delays, sort them into folders.
- **Live effects:** aurora, fire, plasma, rain, starfield, lava lamp, comet and gradient sweep, drawn on the computer with adjustable colours and speed. They run while the app is open, also in the tray. Nothing is stored in the keyboard.
- **Music mode:** 10 effects that follow the sound the computer plays. Nothing is stored in the keyboard.
- **Profiles:** save, import and export complete setups, and switch between them from the tray.
- **Settings:** sleep time, debounce, system mode, Windows key lock, start at login.

Your edits are saved to the keyboard only when you press **Apply**. Putting a profile on the keyboard, restoring the original settings and restoring factory defaults write straight away.

More screenshots: [Keys](docs/keys.png), [Macros](docs/macros.png), [Live effects](docs/live.png), [Music](docs/music.png).

## What has been tested

Tested on one real F99 (USB ID `258a:010c`, identity `03 00 00 00 00 a4`).

Confirmed:

- Saving and reading back effects, colours, per-key colours, light bar, sleep, debounce, Windows key lock, system mode, all four key layers, and macros up to 512 bytes in total
- Remapped keys in the Base layer, including F1 and media keys
- Macro playback, including repeat by count and repeat while held
- Streaming music mode to the keyboard
- Changing the light bar colour, seen on the keyboard

Not confirmed:

- Mouse actions
- How the Tap layer behaves
- What stops a macro set to "Repeat until another key is pressed"
- How the key lighting and the live effects look on the keyboard compared with the preview
- Recording macros with real key presses

## Limits

- USB cable only. The 2.4 GHz receiver and Bluetooth are not supported.
- AULA F99 only. The app refuses to write to the F99 Pro and other models.
- No firmware update, battery level or polling rate.
- The light bar has seven colours. If it stays green, it is showing the battery level: press Fn + right Shift to leave that display.
- All macros together must fit in 512 bytes.
- Music mode needs `parec` and `pactl` (the PulseAudio tools, which also work with PipeWire) on the system.
- The AppImage is for x86_64 with glibc 2.34 or newer.

This app writes to the keyboard's memory using a protocol that AULA has not published. Use it at your own risk.

## Install: AppImage

1. Download `F99_Control-1.1.0-x86_64.AppImage` from the [Releases page](https://github.com/Jacob7122/aula-f99-linux-custom-gui/releases).
2. Make it executable and run it:

   ```sh
   chmod +x F99_Control-1.1.0-x86_64.AppImage
   ./F99_Control-1.1.0-x86_64.AppImage
   ```

3. Give yourself permission to configure the keyboard, as described below.

To look around without a keyboard, add `--demo`.

## Permission (once)

Linux does not let normal users configure the keyboard by default. When that is the case, the app says so and offers this command with a **Copy command** button. Run it once in a terminal:

```sh
echo 'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="258a", ATTRS{idProduct}=="010c", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/70-aula-f99.rules && sudo udevadm control --reload && sudo udevadm trigger --subsystem-match=hidraw --action=add
```

This lets programs you run read from and configure keyboards with this USB ID, which some other models share. That includes reading key presses. To undo it, delete `/etc/udev/rules.d/70-aula-f99.rules`. The app itself only writes to models it recognises as an F99.

It adds one udev rule, for this USB ID only. The app then connects by itself. To undo it, delete `/etc/udev/rules.d/70-aula-f99.rules`.

## Install from source

You need Python 3 with PySide6 and NumPy (on Arch: `sudo pacman -S pyside6 python-numpy`).

```sh
git clone https://github.com/Jacob7122/aula-f99-linux-custom-gui.git
cd aula-f99-linux-custom-gui
./install.sh
```

This installs for the current user only and adds "F99 Control" to the menu. The permission step above is still needed. `./install.sh --remove` uninstalls it and keeps your profiles and backups.

To run without installing: `python3 -m aulaf99`, or `python3 -m aulaf99 --demo` for a pretend keyboard.

## Going back to the original settings

The first time a keyboard connects, the app saves a backup of its settings under `~/.local/share/aula-f99`. To put it back, open **Profiles** and press **Restore my original settings**.

The keyboard also has its own reset, which works without the app: hold **Fn+Esc** for about 3 seconds.

## Tests

Run these from the project folder. They use a pretend keyboard and need no real one:

```sh
python3 tests/test_core.py
python3 tests/test_live.py
python3 tests/test_music.py
python3 tests/test_ui.py
```


## Building the AppImage

```sh
packaging/build-appimage.sh
```

It needs `curl`, `uv`, and `podman` or `docker`, and downloads the parts it bundles. The result goes to `dist/`.

## Credits

The key positions come from measurements in [marcoslor/aula-keyboard-software](https://github.com/marcoslor/aula-keyboard-software) (MIT). Its licence and the components bundled in the AppImage are listed in [THIRD_PARTY.md](THIRD_PARTY.md).

Thanks to the people who worked out the F99 protocol and published what they found:

- [ErenHarmandal/taktil](https://github.com/ErenHarmandal/taktil)
- [papihaj/aula-f99-mood](https://github.com/papihaj/aula-f99-mood)
- [PrinceAlii/keyboard-rgb](https://github.com/PrinceAlii/keyboard-rgb)
- [yhuikzdtguioaert/AulaSofwareLinux](https://github.com/yhuikzdtguioaert/AulaSofwareLinux)

## Licence

[MIT](LICENSE). This project is not made by, affiliated with or endorsed by AULA.
