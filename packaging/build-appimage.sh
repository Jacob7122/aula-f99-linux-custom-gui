#!/bin/bash
# Builds dist/F99_Control-<version>-x86_64.AppImage. Needs: curl, uv, and podman or docker.
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION=$(sed -n 's/__version__ = "\(.*\)"/\1/p' aulaf99/__init__.py)
B=$PWD/build; A=$B/AppDir; DL=$B/downloads; mkdir -p "$DL" dist; rm -rf "$A" "$B/debs"; mkdir -p "$A" "$B/debs"
get() {  # sha256 url
    local f="$DL/${2##*/}"; f=${f//%2B/+}
    [ -f "$f" ] || curl -fsSL --retry 3 -o "$f" "$2"
    echo "$1  $f" | sha256sum -c --quiet
}
PY=cpython-3.13.18+20261215-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz
get ff74eb4cbfedf13968cb04545b4626bbcd1c05bf976f7dbaa625cb5143ef44b7 "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/${PY//+/%2B}"
get e8c1169c4af66c3184d7ee110713d4be04befe671fa358e2c1591ee840553b03 https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
get 617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46 https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64

tar -xzf "$DL/$PY" -C "$A"; mv "$A/python" "$A/usr"
SP=$A/usr/lib/python3.13/site-packages
uv pip install --quiet --python "$A/usr/bin/python3" --only-binary :all: --target "$SP" \
    PySide6-Essentials==6.12.1 shiboken6==6.12.1 numpy==2.6.0

# X11 helper libraries that many desktops lack, from Ubuntu 22.04
BOX=$(command -v podman || command -v docker)
"$BOX" run --rm --network=host -v "$B/debs:/out:z" docker.io/library/ubuntu:22.04 bash -c 'cd /out && apt-get -qq update &&
    apt-get -qq download libxcb-render0 libxcb-shape0 libxcb-xkb1 libxcb-cursor0 libxcb-util1 libxcb-image0 libxcb-render-util0 libxcb-icccm4 libxcb-keysyms1 \
        libxkbcommon0 libxkbcommon-x11-0 2>/dev/null && for d in *.deb; do dpkg -x $d x; done; chmod -R a+rwX .'
mkdir -p "$A/usr/lib/xcb" "$A/usr/share/licenses"
cp -L "$B"/debs/x/usr/lib/x86_64-linux-gnu/lib*.so.* "$A/usr/lib/xcb/"
for d in "$B"/debs/x/usr/share/doc/*/; do cp -L "$d/copyright" "$A/usr/share/licenses/$(basename "$d").txt" 2>/dev/null || true; done

# leave out what the app never loads
rm -rf "$A"/usr/{include,share/man,share/terminfo,lib/pkgconfig,lib/tcl*,lib/tk*,lib/itcl*,lib/thread*} \
    "$A"/usr/lib/python3.13/{test,idlelib,tkinter,turtledemo,ensurepip,config-*} "$SP"/{bin,numpy/tests,numpy/*/tests} \
    "$A"/usr/lib/python3.13/site-packages/pip*
Q=$SP/PySide6
rm -rf "$Q"/{examples,scripts,include,typesystems,glue,doc,support,assistant,linguist,designer,lupdate,lrelease,qmllint,qmlls,qmlformat,balsam,balsamui,svgtoqml} "$Q"/Qt/{qml,libexec,metatypes,translations}
find "$Q" -maxdepth 1 \( -name 'Qt*.abi3.so' -o -name 'Qt*.pyi' \) ! -name 'QtCore.*' ! -name 'QtGui.*' ! -name 'QtWidgets.*' \
    ! -name 'QtNetwork.*' ! -name 'QtDBus.*' ! -name 'QtSvg.*' -delete
find "$Q/Qt/lib" -maxdepth 1 -regextype posix-extended -regex '.*/libQt6(Qml|Quick|Designer|Help|Sql|ShaderTools|UiTools|Labs|Concurrent|PrintSupport|Test|Xml)[^/]*' -delete
rm -rf "$Q"/Qt/plugins/{qmltooling,qmllint,qmlls,designer,sqldrivers,printsupport,help,assetimporters}

cp -r aulaf99 "$SP/"; cp packaging/launch.py "$A/"; cp LICENSE THIRD_PARTY.md packaging/licenses/*.txt "$A/usr/share/licenses/"
find "$A" -name __pycache__ -type d -prune -exec rm -rf {} +
"$A/usr/bin/python3" -m compileall -q -j 0 --invalidation-mode unchecked-hash -s "$A" -p / "$A/usr/lib/python3.13" >/dev/null || true
sed 's|@BIN@|aula-f99|' packaging/aula-f99.desktop > "$A/aula-f99.desktop"
cp packaging/aula-f99.svg "$A/"; ln -s aula-f99.svg "$A/.DirIcon"
printf '#!/bin/sh\nHERE=$(dirname "$(readlink -f "$0")")\nexec "$HERE/usr/bin/python3" -I "$HERE/launch.py" "$@"\n' > "$A/AppRun"
chmod 755 "$A/AppRun" "$DL/appimagetool-x86_64.AppImage"
OUT=dist/F99_Control-$VERSION-x86_64.AppImage; rm -f "$OUT"
ARCH=x86_64 VERSION=$VERSION "$DL/appimagetool-x86_64.AppImage" --appimage-extract-and-run --no-appstream --runtime-file "$DL/runtime-x86_64" "$A" "$OUT"
(cd dist && sha256sum "${OUT#dist/}" > SHA256SUMS); ls -la dist
