# MarkFunnel

**MarkFunnel** is a modern Windows 10/11 (64-bit) desktop GUI for converting local files to Markdown using [Microsoft MarkItDown](https://github.com/microsoft/markitdown).

> **Independence Notice:** MarkFunnel is an independent open-source project and is **not** affiliated with, endorsed by, sponsored by, or connected to Microsoft Corporation. It does not use Microsoft logos or branding assets.

---

## Features

- **Native desktop app (Windows 10/11 64-bit):** Built with Python and PySide6 (Qt Widgets). No browser, no WebView, and no Python installation required for end users.
- **Portable self-contained folder:** Configuration (`config.json`), licenses (`licenses/`), and the local Python/MarkItDown environment (`runtime/`) stay inside the extracted `MarkFunnel/` folder.
- **Non-blocking workflow:** Setup, updates, repairs, and file conversions run asynchronously via `QProcess` so the window never freezes.
- **Guided first-launch setup:** Choose optional MarkItDown components with a *Select all* toggle, progress bar, expandable log, clear errors, and *Retry* button.
- **Drag-and-drop queue:** Drop files (or click to browse), review/remove items, and start conversion only when clicking **Convert**.
- **Safe output naming:** Saves `.md` files beside each original without ever overwriting existing files (`name.md`, `name (1).md`, `name (2).md`, …). Displays clear errors if a folder is not writable.
- **Fault-isolated queue:** One failed file never stops the remaining files in the queue; use **Retry failed** to rerun failed items.
- **Missing component prompts:** Automatically detects queued files whose optional extra is not installed and offers to install it before converting.
- **Automatic & manual repair:** Detects moved or broken app folders and rebuilds `runtime\env` automatically, reusing cached downloads when available. Also provides a manual **Repair installation** action.
- **Modern Windows 11 appearance:** Rounded geometry, Segoe UI typography, vector SVG icons, DPI scaling support, cobalt/violet translucent styling, and **System / Light / Dark** themes.
- **English-only interface.**

---

## Supported File Formats

### Built-in (no extra components required)
| Format | Extensions |
| --- | --- |
| HTML | `.html`, `.htm` |
| CSV | `.csv` |
| JSON | `.json` |
| XML | `.xml` |
| EPUB | `.epub` |
| ZIP | `.zip` |

### Optional Components (selectable on first launch or in Settings)
| Label | Extra ID | Extensions | Notes |
| --- | --- | --- | --- |
| PDF | `pdf` | `.pdf` | Pre-selected on first launch |
| Word | `docx` | `.docx` | Pre-selected on first launch |
| PowerPoint | `pptx` | `.pptx` | Pre-selected on first launch |
| Excel | `xlsx` | `.xlsx` | Pre-selected on first launch |
| Legacy Excel | `xls` | `.xls` | Optional |
| Outlook | `outlook` | `.msg` | Optional |
| Audio transcription | `audio-transcription` | `.wav`, `.mp3`, `.m4a`, `.flac`, `.ogg`, `.wma`, `.aac` | Requires internet; some formats may require FFmpeg |

> **Audio & FFmpeg notice:** Audio transcription requires an active internet connection. Some audio and media formats (such as MP3, M4A, FLAC, OGG, AAC, and WMA) may require **FFmpeg** to be installed separately on your system. MarkFunnel does not bundle FFmpeg.

---

## Installation (End Users)

1. Download **`MarkFunnel-<version>-windows-x64.zip`** from this repository's **Releases** page.
2. Extract the entire zip into a **writable folder** (for example, `Desktop`, `Documents`, or `C:\Tools\MarkFunnel`).
   - Do **not** extract it into `C:\Program Files`, because MarkFunnel writes `config.json` and `runtime\` next to `MarkFunnel.exe`.
3. Open `MarkFunnel\MarkFunnel.exe`.
   - No Python installation is required.
4. On first launch, choose the optional components you need (or keep the defaults / select **Select all**) and click **Install & Continue**.
   - `uv.exe` downloads a managed Python 3.12 runtime and MarkItDown from PyPI into `runtime\`.

### Updating, Managing Components, and Repairing
Open **Settings**:
- **General → Theme:** Switch between `System` (default, follows Windows Light/Dark live), `Light`, and `Dark`.
- **General → Update MarkItDown:** Shows the installed version and upgrades MarkItDown and your selected extras from PyPI (`--upgrade`).
- **General → Repair installation:** Cleanly recreates `runtime\env` and reinstalls your selected components, reusing cached files in `runtime\` when available.
- **Components:** Add new extras or remove existing ones. Removing any component cleanly recreates `runtime\env` with only the remaining components.
- **About:** Displays app version, independence notice, upstream links, and a button to open the `licenses\` folder.

---

## Architecture & Distributed Layout

MarkFunnel **never imports `markitdown`**. It invokes `uv.exe` and `markitdown.exe` as external processes using paths anchored to `sys.executable` (never the current working directory).

### Distributed Folder Structure
```text
MarkFunnel/
├── MarkFunnel.exe                  # Main GUI executable (PyInstaller one-folder)
├── uv.exe                          # Bundled uv binary for managing Python & packages
├── _internal/                      # Python runtime and dynamically linked PySide6/Qt DLLs (LGPLv3)
├── licenses/                       # Project, uv, and PySide6/Qt license texts + notices
├── config.json                     # Created at first run beside the executable
└── runtime/                        # Created at first run beside the executable
    ├── python/                     # UV_PYTHON_INSTALL_DIR=runtime\python
    ├── cache/                      # UV_CACHE_DIR=runtime\cache
    └── env/                        # Managed Python 3.12 virtual environment
        └── Scripts/
            └── markitdown.exe      # Invoked externally with PYTHONUTF8=1
```

### Runtime Commands Executed Internally
- **Environment variables for `uv`:**
  - `UV_PYTHON_INSTALL_DIR=runtime\python`
  - `UV_CACHE_DIR=runtime\cache`
- **Create virtual environment:**
  ```text
  uv venv runtime\env --managed-python --python 3.12
  ```
- **Install MarkItDown:**
  ```text
  uv pip install --python runtime\env "markitdown[EXTRA1,EXTRA2]"
  ```
  (Uses `"markitdown"` when no optional extras are selected.)
- **Update MarkItDown:**
  Same command with `--upgrade`, pulling from PyPI.
- **Convert a file (with `PYTHONUTF8=1`):**
  ```text
  runtime\env\Scripts\markitdown.exe INPUT -o OUTPUT
  ```

If the user moves or renames the `MarkFunnel` folder, MarkFunnel compares the current app directory with `last_app_dir` in `config.json` and validates `runtime\env\pyvenv.cfg` and `markitdown.exe` at startup, triggering automatic repair when needed.

---

## Developer Setup (PyCharm / Windows 10/11 64-bit)

### Prerequisites
- Windows 10 or 11 (64-bit)
- Python 3.12 (64-bit)
- PyCharm (optional, recommended)
- Internet access to install dependencies and download `uv`

### Source Repository Layout
```text
MarkFunnel/
├── .gitignore
├── requirements.txt
├── MarkFunnel.spec
├── LICENSE
├── THIRD_PARTY_NOTICES.md
├── README.md
├── main.py
├── assets/
│   └── markfunnel_icon.svg
├── vendor/
│   ├── uv.exe                      # Excluded from Git; required for build & local runtime
│   ├── LICENSE-APACHE-uv.txt       # Required by scripts/build.py
│   └── LICENSE-MIT-uv.txt          # Required by scripts/build.py
├── scripts/
│   └── build.py
└── markfunnel/
    ├── __init__.py
    ├── paths.py
    ├── formats.py
    ├── config.py
    ├── file_utils.py
    ├── runtime_manager.py
    ├── conversion_queue.py
    ├── theme.py
    └── ui/
        ├── __init__.py
        ├── icons.py
        ├── widgets.py
        ├── setup_dialog.py
        ├── settings_dialog.py
        └── main_window.py
```

### 1. Create the Virtual Environment & Install Dependencies
In PyCharm, open the project root with a Python 3.12 `.venv` (or run manually in PowerShell):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Verify the installed versions:
```powershell
python -c "import PySide6, PyInstaller; print('PySide6:', PySide6.__version__, '| PyInstaller:', PyInstaller.__version__)"
```

### 2. Place `uv.exe` and Its Licenses in `vendor\`
1. Download `uv-x86_64-pc-windows-msvc.zip` from [astral-sh/uv releases](https://github.com/astral-sh/uv/releases).
2. Extract `uv.exe` into `vendor\uv.exe`.
3. Download `LICENSE-APACHE` and `LICENSE-MIT` from [astral-sh/uv](https://github.com/astral-sh/uv) (or copy them from the archive if present) and save them inside `vendor\` as:
   - `vendor\LICENSE-APACHE-uv.txt` (also accepted: `LICENSE-APACHE` or `LICENSE-APACHE.txt`)
   - `vendor\LICENSE-MIT-uv.txt` (also accepted: `LICENSE-MIT` or `LICENSE-MIT.txt`)

When running from source, `markfunnel/paths.py` automatically falls back to `vendor\uv.exe` if `uv.exe` is not in the root folder.

### 3. Run From Source
Ensure PyCharm runs `MarkFunnel\main.py` with working directory `MarkFunnel\`:
```powershell
python main.py
```

Local test data (`config.json` and `runtime\`) are created in the project root and excluded from Git by `.gitignore`.

---

## Building the Executable & Release Zip

Run the build script from the repository root with `.venv` active:

```powershell
# Build dist\MarkFunnel\ (generates assets\app.ico, runs PyInstaller, copies uv.exe & licenses\)
python scripts\build.py

# Build and also package the GitHub Release archive
python scripts\build.py --zip
```

Optional flag to repackage `uv.exe`, `licenses\`, and the zip without re-running PyInstaller:
```powershell
python scripts\build.py --skip-pyinstaller --zip
```

### What `scripts/build.py` Does
1. Validates required source files, `vendor\uv.exe`, and both `uv` license files.
2. Renders `assets\markfunnel_icon.svg` into a multi-resolution `assets\app.ico` (16–256 px) using PySide6.
3. Runs PyInstaller in **one-folder** mode with `MarkFunnel.spec` (no console window, `contents_directory="_internal"`), excluding `markitdown` and unnecessary/GPL-only Qt modules.
4. Verifies that `markitdown` was **not** accidentally bundled inside `_internal\`.
5. Copies `uv.exe` next to `MarkFunnel.exe`.
6. Populates `dist\MarkFunnel\licenses\` with:
   - `LICENSE-MarkFunnel.txt`
   - `THIRD_PARTY_NOTICES.md`
   - `LICENSE-APACHE-uv.txt` and `LICENSE-MIT-uv.txt`
   - `pyside6\` (license files collected from the installed PySide6/shiboken6 distributions)
   - `README-LICENSES.txt`
7. With `--zip`, creates `release\MarkFunnel-<version>-windows-x64.zip` with `MarkFunnel/` as the top-level directory inside the archive (excluding any stray `runtime\` or `config.json`).

### Publishing a GitHub Release
1. Update `APP_VERSION` in `markfunnel/__init__.py` (e.g., `"1.0.1"`).
2. Run `python scripts\build.py --zip`.
3. Verify the extracted zip on a clean folder (ideally on a machine/VM without Python installed).
4. On GitHub, open **Releases → Draft a new release**.
5. Create a matching tag (e.g., `v1.0.0`), write release notes, attach `release\MarkFunnel-<version>-windows-x64.zip`, and publish.

---

## Manual Test Checklist

Run these checks on the extracted release zip before publishing:

### Packaging, Paths & Startup
- [ ] Extract `MarkFunnel-<version>-windows-x64.zip` to a clean writable folder (e.g., `C:\Temp\MarkFunnelTest\`) on Windows 10/11 64-bit without Python installed (or with Python removed from `PATH`).
- [ ] Confirm `MarkFunnel.exe`, `uv.exe`, `_internal\`, and `licenses\` are present, and that `runtime\` and `config.json` are **not** in the zip.
- [ ] Inspect `licenses\` to confirm `LICENSE-MarkFunnel.txt`, `THIRD_PARTY_NOTICES.md`, `LICENSE-APACHE-uv.txt`, `LICENSE-MIT-uv.txt`, and `pyside6\` are present.
- [ ] Launch `MarkFunnel.exe` from a **different** working directory (e.g., via Command Prompt: `cd C:\Windows && C:\Temp\MarkFunnelTest\MarkFunnel\MarkFunnel.exe`) and verify paths still resolve beside the `.exe`.
- [ ] Test placing the folder in a non-writable location (or temporarily remove write permission) and confirm a clear error dialog is shown.
- [ ] Verify no Microsoft logos appear anywhere and the independence notice is visible in setup, main window footer, and **Settings → About**.

### First-Launch Setup
- [ ] Confirm all 7 optional components are listed (`pdf`, `docx`, `pptx`, `xlsx`, `xls`, `outlook`, `audio-transcription`), plus the tri-state **Select all** checkbox.
- [ ] Confirm the built-in formats notice (HTML, CSV, JSON, XML, EPUB, ZIP) and the audio/internet/FFmpeg warning are visible.
- [ ] Disconnect from the internet and click **Install & Continue**: verify a clear error message appears, the log expands, and **Retry** works once connectivity is restored.
- [ ] During installation, verify the window stays responsive (can move, resize, toggle **Show log details**, copy log).
- [ ] After setup completes, confirm `config.json`, `runtime\python\`, `runtime\cache\`, and `runtime\env\Scripts\markitdown.exe` exist inside the `MarkFunnel\` folder.

### Main Window & Conversions
- [ ] With an empty queue, verify only the large drop zone is prominent (plus minimal header and footer notice).
- [ ] Click inside the drop zone and verify the native file picker opens.
- [ ] Drag and drop multiple files at once; verify the drop zone collapses into a compact strip, files appear with status and remove buttons, and conversion does **not** start automatically.
- [ ] Dragging a folder or duplicate file shows a clean notice without crashing.
- [ ] Remove one file from the queue before converting and verify it disappears.
- [ ] Convert built-in formats without extras: `.html`, `.csv`, `.json`, `.xml`, `.epub`, `.zip`.
- [ ] Convert enabled optional formats: `.pdf`, `.docx`, `.pptx`, `.xlsx`, `.xls`, `.msg`, and an audio file (with internet connected; verify FFmpeg behavior/error clarity if FFmpeg is absent).
- [ ] Test filenames and content containing spaces, accents, and Unicode characters (UTF-8 via `PYTHONUTF8=1`).
- [ ] Convert the same file three times and confirm outputs are saved as `name.md`, `name (1).md`, and `name (2).md` without overwriting.
- [ ] Click the folder icon on a succeeded row and verify Windows Explorer selects the generated `.md` file.
- [ ] Test converting a file inside a read-only / non-writable folder and confirm a clear per-file error is shown.
- [ ] Queue a valid file alongside a corrupted/unreadable file: verify the valid file succeeds, the broken one reports an error with expandable details, and **Retry failed** retries only the failed item.
- [ ] Uninstall an extra (e.g., `xls` or `outlook`), drop a matching file, and click **Convert**: verify MarkFunnel prompts to install the missing component and proceeds cleanly when accepted.
- [ ] During a batch conversion, verify the UI remains responsive and **Cancel** stops the queue cleanly without leaving partial `.md` files.

### Settings, Repair & Folder Move
- [ ] Switch theme between **System**, **Light**, and **Dark**; verify icons, drop zone, cards, logs, and dialogs update live and persist across restarts.
- [ ] With theme set to **System**, toggle Windows Light/Dark mode and verify MarkFunnel updates automatically.
- [ ] Check **Settings → General** shows the installed MarkItDown version; click **Update MarkItDown** and verify the log, progress bar, and updated version display.
- [ ] In **Settings → Components**, add one extra and apply; verify it installs and updates the `Installed` badge.
- [ ] In **Settings → Components**, uncheck an installed extra and apply; verify the confirmation prompt explains that `runtime\env` will be recreated cleanly, then verify the extra is removed.
- [ ] Click **Repair installation** and confirm `runtime\env` is rebuilt cleanly.
- [ ] Close MarkFunnel, **rename or move** the entire `MarkFunnel\` folder to another path, reopen `MarkFunnel.exe`, and confirm automatic repair runs and restores working conversions.

### Display Scaling & Hygiene
- [ ] Test the app at Windows display scaling **100%**, **125%**, **150%**, and **175%**; confirm no clipped buttons, overlapping labels, or blurry icons.
- [ ] Confirm `_internal\` does **not** contain `markitdown` or GPL-only Qt modules (e.g., `QtCharts`, `QtDataVisualization`, `QtWebEngine`).
- [ ] Verify no temporary files are left outside the `MarkFunnel\` folder (other than the `.md` outputs placed beside the user's input files).

---

## License & Third-Party Notices

MarkFunnel is released under the **MIT License** (see [`LICENSE`](LICENSE)).

- **PySide6 / Qt for Python:** Licensed under LGPLv3 and dynamically linked inside `_internal/`.
- **uv:** Dual-licensed under Apache-2.0 and MIT (`licenses/LICENSE-APACHE-uv.txt`, `licenses/LICENSE-MIT-uv.txt`).
- **MarkItDown:** MIT-licensed upstream tool downloaded at runtime into `runtime\env\` and invoked strictly as a separate CLI process.

Full compliance details are documented in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).