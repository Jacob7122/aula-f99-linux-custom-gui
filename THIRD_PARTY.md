# Third-party notices

The key positions in `aulaf99/keys.json` are derived from measurements in [marcoslor/aula-keyboard-software](https://github.com/marcoslor/aula-keyboard-software):

> MIT License
> 
> Copyright (c) 2026 Marcos Rios
> 
> Permission is hereby granted, free of charge, to any person obtaining a copy
> of this software and associated documentation files (the "Software"), to deal
> in the Software without restriction, including without limitation the rights
> to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
> 
> The above copyright notice and this permission notice shall be included in all
> copies or substantial portions of the Software.
> 
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
> FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
> SOFTWARE.

Small parts of `aulaf99/device.py`, `core.py` and `music.py` follow [ChesterFritz/AULA-F75-DRIVER-LINUX](https://github.com/ChesterFritz/AULA-F75-DRIVER-LINUX):

> MIT License
>
> Copyright (c) 2026 Chester Fritz Morcoso
>
> Permission is hereby granted, free of charge, to any person obtaining a copy
> of this software and associated documentation files (the "Software"), to deal
> in the Software without restriction, including without limitation the rights
> to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all
> copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
> FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
> SOFTWARE.

The AppImage bundles these components, unmodified but with unused files left out. Licence texts are inside it, in `usr/share/licenses` and beside each component:

- CPython 3.13.18, from [python-build-standalone](https://github.com/astral-sh/python-build-standalone) (PSF licence; the libraries built into it, such as OpenSSL and SQLite, are listed there with their licences)
- PySide6 Essentials and Shiboken6 6.12.1 (LGPL-3.0; source: <https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.12.1>) and Qt 6.12.1 (LGPL-3.0; source: <https://download.qt.io/official_releases/qt/6.12/6.12.1/single/>)
- NumPy 2.6.0 (BSD-3-Clause, with parts under 0BSD, MIT, Zlib and CC0)
- libxcb, xcb-util libraries and libxkbcommon from Ubuntu 22.04 (MIT/X11)
- the [AppImage type 2 runtime](https://github.com/AppImage/type2-runtime) (MIT)

The Qt libraries are separate files: run the AppImage with `--appimage-extract` to inspect or replace them.
