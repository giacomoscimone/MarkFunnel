"""Build script for MarkFunnel: generates app.ico, runs PyInstaller, copies uv.exe & licenses."""

from __future__ import annotations

import argparse
import importlib.metadata as importlib_metadata
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
VENDOR_DIR = ROOT_DIR / "vendor"
DIST_APP_DIR = ROOT_DIR / "dist" / "MarkFunnel"
RELEASE_DIR = ROOT_DIR / "release"
SPEC_FILE = ROOT_DIR / "MarkFunnel.spec"
SVG_ICON = ASSETS_DIR / "markfunnel_icon.svg"
ICO_ICON = ASSETS_DIR / "app.ico"

ICO_SIZES: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)
LICENSE_DISTRIBUTIONS: tuple[str, ...] = (
    "PySide6",
    "PySide6_Essentials",
    "PySide6_Addons",
    "shiboken6",
)


def _read_app_version() -> str:
    init_file = ROOT_DIR / "markfunnel" / "__init__.py"
    text = init_file.read_text(encoding="utf-8")
    match = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', text, flags=re.MULTILINE)
    if not match:
        raise RuntimeError(f"Could not determine APP_VERSION from {init_file}")
    return match.group(1)


def _find_vendor_file(*candidates: str) -> Path | None:
    for name in candidates:
        path = VENDOR_DIR / name
        if path.is_file():
            return path
    return None


def _validate_inputs() -> tuple[Path, Path, Path]:
    required_files = [
        ROOT_DIR / "main.py",
        SPEC_FILE,
        SVG_ICON,
        ROOT_DIR / "LICENSE",
        ROOT_DIR / "THIRD_PARTY_NOTICES.md",
    ]
    missing = [str(p) for p in required_files if not p.is_file()]
    if missing:
        raise FileNotFoundError(
            "Missing required project file(s):\n  - " + "\n  - ".join(missing)
        )

    uv_exe = _find_vendor_file("uv.exe")
    if uv_exe is None:
        raise FileNotFoundError(
            f"Missing {VENDOR_DIR / 'uv.exe'}.\n"
            "Download the Windows x64 archive (uv-x86_64-pc-windows-msvc.zip) from "
            "https://github.com/astral-sh/uv/releases, extract uv.exe into vendor\\, "
            "and place LICENSE-APACHE-uv.txt and LICENSE-MIT-uv.txt alongside it."
        )

    uv_apache = _find_vendor_file("LICENSE-APACHE-uv.txt", "LICENSE-APACHE", "LICENSE-APACHE.txt")
    uv_mit = _find_vendor_file("LICENSE-MIT-uv.txt", "LICENSE-MIT", "LICENSE-MIT.txt")
    if uv_apache is None or uv_mit is None:
        raise FileNotFoundError(
            f"Missing uv license file(s) inside {VENDOR_DIR}.\n"
            "Expected LICENSE-APACHE-uv.txt (or LICENSE-APACHE) and "
            "LICENSE-MIT-uv.txt (or LICENSE-MIT) from the official uv release/repository."
        )

    return uv_exe, uv_apache, uv_mit


def generate_ico_from_svg(svg_path: Path, ico_path: Path) -> None:
    """Render SVG into a multi-size PNG-backed Windows .ico using PySide6 (no Pillow needed)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication([])

    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        raise RuntimeError(f"Invalid SVG icon file: {svg_path}")

    png_frames: list[tuple[int, bytes]] = []
    for size in ICO_SIZES:
        image = QImage(size, size, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)

        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        renderer.render(painter, QRectF(0.0, 0.0, float(size), float(size)))
        painter.end()

        data = QByteArray()
        buffer = QBuffer(data)
        if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
            raise RuntimeError(f"Could not open memory buffer while rendering {size}px icon.")
        if not image.save(buffer, "PNG"):
            buffer.close()
            raise RuntimeError(f"Could not encode {size}px icon frame as PNG.")
        buffer.close()
        png_frames.append((size, bytes(data)))

    header = struct.pack("<HHH", 0, 1, len(png_frames))
    directory_entries = bytearray()
    offset = 6 + (16 * len(png_frames))

    for size, payload in png_frames:
        dim = 0 if size >= 256 else size
        entry = struct.pack(
            "<BBBBHHII",
            dim,
            dim,
            0,  # color count
            0,  # reserved
            1,  # color planes
            32,  # bits per pixel
            len(payload),
            offset,
        )
        directory_entries.extend(entry)
        offset += len(payload)

    ico_path.parent.mkdir(parents=True, exist_ok=True)
    with ico_path.open("wb") as fh:
        fh.write(header)
        fh.write(directory_entries)
        for _, payload in png_frames:
            fh.write(payload)

    print(f"[build] Generated {ico_path} ({len(png_frames)} sizes: {ICO_SIZES})")


def run_pyinstaller() -> None:
    """Invoke PyInstaller using the active Python interpreter and MarkFunnel.spec."""
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        str(SPEC_FILE),
    ]
    print(f"[build] Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=str(ROOT_DIR), check=False)
    if result.returncode != 0:
        raise RuntimeError(f"PyInstaller failed with exit code {result.returncode}")

    exe_path = DIST_APP_DIR / "MarkFunnel.exe"
    internal_dir = DIST_APP_DIR / "_internal"
    if not exe_path.is_file() or not internal_dir.is_dir():
        raise RuntimeError(
            f"Expected one-folder output not found under {DIST_APP_DIR} "
            "(missing MarkFunnel.exe or _internal/)."
        )

    # Sanity check: ensure markitdown was never swept into _internal.
    bundled_markitdown = list(internal_dir.glob("markitdown*"))
    if bundled_markitdown:
        raise RuntimeError(
            f"markitdown must not be bundled inside _internal/, found: {bundled_markitdown}"
        )


def _is_license_file(rel_path: str) -> bool:
    normalized = rel_path.replace("\\", "/")
    parts = normalized.split("/")
    filename = parts[-1].lower()
    dir_parts = [part.lower() for part in parts[:-1]]
    if "licenses" in dir_parts or "license" in dir_parts:
        return True
    return filename.startswith(("license", "copying", "notice", "copyright"))


def _copy_installed_qt_licenses(licenses_dir: Path) -> int:
    copied = 0
    for dist_name in LICENSE_DISTRIBUTIONS:
        try:
            dist = importlib_metadata.distribution(dist_name)
        except importlib_metadata.PackageNotFoundError:
            continue

        files = dist.files
        if not files:
            continue

        for pkg_file in files:
            rel_str = str(pkg_file).replace("\\", "/")
            if not _is_license_file(rel_str):
                continue
            if rel_str.startswith("..") or rel_str.startswith("/"):
                continue
            try:
                src = Path(dist.locate_file(pkg_file)).resolve()
            except OSError:
                continue
            if not src.is_file():
                continue

            dest = licenses_dir / "pyside6" / dist_name / Path(rel_str).name
            if dest.exists():
                stem = Path(rel_str).stem
                suffix = Path(rel_str).suffix
                dest = licenses_dir / "pyside6" / dist_name / f"{stem}_{copied}{suffix}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            copied += 1

    # Also capture any LICENSES directory residing directly inside the PySide6 package tree.
    try:
        import PySide6

        pyside_root = Path(PySide6.__file__).resolve().parent
        for candidate_name in ("LICENSES", "licenses"):
            src_dir = pyside_root / candidate_name
            if src_dir.is_dir():
                for src in src_dir.rglob("*"):
                    if not src.is_file():
                        continue
                    rel = src.relative_to(src_dir)
                    dest = licenses_dir / "pyside6" / "qt_licenses" / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dest)
                    copied += 1
    except Exception:
        pass

    return copied


def populate_distribution(uv_exe: Path, uv_apache: Path, uv_mit: Path) -> int:
    """Copy uv.exe and all required license files into dist/MarkFunnel/."""
    dest_uv = DIST_APP_DIR / "uv.exe"
    shutil.copy2(uv_exe, dest_uv)
    print(f"[build] Copied {uv_exe.name} -> {dest_uv}")

    licenses_dir = DIST_APP_DIR / "licenses"
    if licenses_dir.exists():
        shutil.rmtree(licenses_dir)
    licenses_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(ROOT_DIR / "LICENSE", licenses_dir / "LICENSE-MarkFunnel.txt")
    shutil.copy2(
        ROOT_DIR / "THIRD_PARTY_NOTICES.md",
        licenses_dir / "THIRD_PARTY_NOTICES.md",
    )
    shutil.copy2(uv_apache, licenses_dir / "LICENSE-APACHE-uv.txt")
    shutil.copy2(uv_mit, licenses_dir / "LICENSE-MIT-uv.txt")

    qt_count = _copy_installed_qt_licenses(licenses_dir)

    summary_text = (
        "MarkFunnel Release License Bundle\n"
        "=================================\n\n"
        "MarkFunnel is an independent open-source project and is not affiliated with,\n"
        "endorsed by, or sponsored by Microsoft Corporation.\n\n"
        "Included files:\n"
        "- LICENSE-MarkFunnel.txt      : MIT License for MarkFunnel\n"
        "- THIRD_PARTY_NOTICES.md      : Component attributions and compliance notes\n"
        "- LICENSE-APACHE-uv.txt       : Apache-2.0 License for bundled uv.exe\n"
        "- LICENSE-MIT-uv.txt          : MIT License for bundled uv.exe\n"
        "- pyside6/                    : License texts for dynamically linked PySide6 / Qt (LGPLv3)\n\n"
        "Qt / PySide6 source code is available from:\n"
        "https://download.qt.io/official_releases/qt/\n"
        "https://code.qt.io/cgit/pyside/pyside-setup.git/\n\n"
        "MarkItDown (https://github.com/microsoft/markitdown) is NOT bundled in this archive;\n"
        "it is downloaded at runtime into runtime\\env\\ and invoked as a separate process.\n"
    )
    (licenses_dir / "README-LICENSES.txt").write_text(summary_text, encoding="utf-8")

    total_files = sum(1 for item in licenses_dir.rglob("*") if item.is_file())
    print(f"[build] Populated {licenses_dir} ({total_files} files, {qt_count} PySide6/Qt license files)")
    return total_files


def create_release_zip(version: str) -> Path:
    """Create release/MarkFunnel-<version>-windows-x64.zip with MarkFunnel/ as root folder."""
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = RELEASE_DIR / f"MarkFunnel-{version}-windows-x64.zip"
    if zip_path.exists():
        zip_path.unlink()

    with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for item in sorted(DIST_APP_DIR.rglob("*")):
            if not item.is_file():
                continue
            # Never package developer runtime state or local config if present.
            rel = item.relative_to(DIST_APP_DIR)
            if rel.parts and rel.parts[0].lower() in ("runtime",):
                continue
            if rel.name.lower() in ("config.json", "config.json.tmp"):
                continue
            arcname = Path("MarkFunnel") / rel
            zf.write(item, arcname=str(arcname))

    size_mb = zip_path.stat().st_size / (1024 * 1024)
    print(f"[build] Created release zip: {zip_path} ({size_mb:.1f} MB)")
    return zip_path


def _folder_size_mb(path: Path) -> float:
    total = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return total / (1024 * 1024)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the MarkFunnel Windows one-folder release.")
    parser.add_argument(
        "--zip",
        action="store_true",
        help="Also create release/MarkFunnel-<version>-windows-x64.zip.",
    )
    parser.add_argument(
        "--skip-pyinstaller",
        action="store_true",
        help="Reuse existing dist/MarkFunnel/ and only refresh uv.exe, licenses/, and optional zip.",
    )
    return parser.parse_args()


def main() -> int:
    if sys.platform != "win32":
        print("[build] Warning: MarkFunnel releases must be built on Windows 10/11 x64.")

    args = parse_args()
    version = _read_app_version()
    uv_exe, uv_apache, uv_mit = _validate_inputs()

    generate_ico_from_svg(SVG_ICON, ICO_ICON)

    if not args.skip_pyinstaller:
        run_pyinstaller()
    elif not (DIST_APP_DIR / "MarkFunnel.exe").is_file():
        raise FileNotFoundError(
            f"--skip-pyinstaller was passed, but {DIST_APP_DIR / 'MarkFunnel.exe'} does not exist."
        )

    populate_distribution(uv_exe, uv_apache, uv_mit)

    print(f"[build] Output folder ready: {DIST_APP_DIR} ({_folder_size_mb(DIST_APP_DIR):.1f} MB)")

    if args.zip:
        create_release_zip(version)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"[build] ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)