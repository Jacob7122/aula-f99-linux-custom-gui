"""Entry point inside the AppImage. Uses no LD_LIBRARY_PATH, so host programs (parec) keep their own libraries."""
import ctypes, os, pathlib, sys

os.environ.pop("QT_PLUGIN_PATH", None)      # a host Qt's plugins do not fit the bundled Qt
xcb = pathlib.Path(__file__).resolve().parent / "usr/lib/xcb"
for name in ("libxcb-render.so.0", "libxcb-shape.so.0", "libxcb-xkb.so.1", "libxcb-util.so.1", "libxcb-image.so.0",
             "libxcb-render-util.so.0", "libxcb-cursor.so.0", "libxcb-icccm.so.4", "libxcb-keysyms.so.1",
             "libxkbcommon.so.0", "libxkbcommon-x11.so.0"):
    for lib in (name, str(xcb / name)):     # the system's own copy if there is one, else the bundled one
        try:                                # in dependency order; Qt then finds them already loaded
            ctypes.CDLL(lib)
            break
        except OSError:
            pass
from aulaf99.ui.app import main

sys.exit(main())
