# Third-Party Notices and Independence Statement

## Independence Statement

**MarkFunnel** is an independent open-source desktop application. It is **not**
affiliated with, endorsed by, sponsored by, or connected to Microsoft Corporation.
MarkFunnel does not use Microsoft logos or branding assets. References to
"Microsoft" and "MarkItDown" are used solely to identify the external upstream
open-source command-line tool that MarkFunnel interacts with as a separate process.

---

## Bundled Components (Included in the Release Archive)

### 1. PySide6 / Qt for Python (in `_internal/`)
- **Project:** https://www.qt.io/
- **License:** GNU Lesser General Public License v3.0 (LGPLv3)
- **Usage:** MarkFunnel uses only LGPLv3-licensed Qt modules (`QtCore`, `QtGui`,
  `QtWidgets`, `QtSvg`). No GPL-only or commercial-only Qt modules are used.
- **Compliance Note:** MarkFunnel is packaged in PyInstaller *one-folder* mode so
  that Qt/PySide6 libraries remain dynamically linked inside `_internal/` and can
  be inspected or replaced by the end user. License files extracted from the
  installed PySide6 distribution are copied into the `licenses/` folder by the
  build script.

### 2. uv (`uv.exe` next to `MarkFunnel.exe`)
- **Project:** https://github.com/astral-sh/uv
- **License:** Dual-licensed under Apache License 2.0 and MIT License (at the
  recipient's option).
- **Usage:** Included verbatim to download a managed CPython 3.12 runtime and
  install/update MarkItDown inside the local `runtime/` directory.
- **License Files:** Included in `licenses/` as `LICENSE-APACHE-uv.txt` and
  `LICENSE-MIT-uv.txt`.

---

## Build Tool (Not Distributed as Runtime Source)

### 3. PyInstaller
- **Project:** https://github.com/pyinstaller/pyinstaller
- **License:** GPLv2-or-later with a special bootloader exception allowing the
  resulting executable package to be distributed under any license, including MIT.
- **Usage:** Used strictly at build time to produce `MarkFunnel.exe` and the
  `_internal/` folder.

---

## Downloaded at Runtime (Not Bundled in the Release Archive)

### 4. MarkItDown and Optional Extras
- **Project:** https://github.com/microsoft/markitdown
- **License:** MIT License (upstream repository).
- **Usage:** Downloaded from PyPI into `runtime/env/` when requested by the user
  and executed strictly as an external CLI process (`markitdown.exe`). MarkFunnel
  does not import MarkItDown in Python. Optional extras (`pdf`, `docx`, `pptx`,
  `xlsx`, `xls`, `outlook`, `audio-transcription`) install additional third-party
  packages from PyPI into `runtime/env/`, each governed by its respective license.

### 5. CPython 3.12 (Managed by `uv`)
- **Project:** https://docs.python.org/3/license.html
- **License:** Python Software Foundation License Version 2.
- **Usage:** Downloaded into `runtime/python/` on first setup via `uv` managed
  Python builds (`python-build-standalone` upstream distributions).

---

## Optional External System Dependencies

### 6. FFmpeg (Not Bundled)
- MarkFunnel does not bundle or redistribute FFmpeg. Certain audio/media workflows
  executed by MarkItDown may require FFmpeg to be installed separately by the user.
  FFmpeg is licensed under LGPLv2.1+ or GPLv2+ depending on the specific build
  chosen by the user.