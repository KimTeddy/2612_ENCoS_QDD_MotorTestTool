# Third-party notices

The source code of the ENCoS QDD Motor Test Tool is licensed under the MIT License (see `LICENSE`).

The Windows release (`ENCoSMotor-v<version>-win64.zip`) also contains the third-party software below.
Each component stays under its own license; the full license texts are in this folder.
The exact versions bundled in a release are listed in that release's notes.

| Component | License | License text | Source |
|---|---|---|---|
| Python runtime | PSF License Agreement | `Python.txt` | https://www.python.org/ |
| Qt 6 (Core, Gui, Widgets, Svg, OpenGL, OpenGLWidgets, Network, Test and plugins) | LGPL-3.0-only | `LGPL-3.0.txt`, `GPL-3.0.txt` | https://download.qt.io/official_releases/qt/ |
| Qt for Python (PySide6, Shiboken6) | LGPL-3.0-only | `LGPL-3.0.txt`, `GPL-3.0.txt` | https://download.qt.io/official_releases/QtForPython/ |
| NumPy | BSD-3-Clause, plus the licenses of its bundled libraries | `NumPy.txt` | https://numpy.org/ |
| pyqtgraph | MIT | `pyqtgraph.txt` | https://github.com/pyqtgraph/pyqtgraph |
| pySerial | BSD-3-Clause | `pyserial.txt` | https://github.com/pyserial/pyserial |
| colorama | BSD-3-Clause | `colorama.txt` | https://github.com/tartley/colorama |
| PyInstaller bootloader | GPL-2.0 with the bootloader exception, which allows distributing the bundled program under any license | - | https://pyinstaller.org/ |
| Microsoft Visual C++ runtime (`VCRUNTIME140*.dll`, `MSVCP140*.dll`) | Microsoft Visual C++ Redistributable license | - | https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist |

## Qt and Qt for Python (LGPL-3.0)

- This program uses Qt and Qt for Python under the GNU Lesser General Public License version 3 (`LGPL-3.0.txt`, which builds on `GPL-3.0.txt`).
- They are used unmodified and linked dynamically: the Qt and PySide6 libraries are separate files in the `_internal\PySide6` folder of the release, and you may replace them with your own builds of the same version.
- Their corresponding source code is available from the Qt Project download server linked in the table above.
- Qt itself contains third-party components (for example FreeType, HarfBuzz, libpng, libjpeg, zlib, PCRE2, and Mesa llvmpipe in `opengl32sw.dll`). Their licenses are listed at https://doc.qt.io/qt-6/licenses-used-in-qt.html.
- Qt modules that are available only under the GPL (such as Qt Virtual Keyboard) are not included in the release.
