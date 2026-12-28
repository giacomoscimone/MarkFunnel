"""Definitions of built-in MarkItDown formats and installable extras."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ExtraOption:
    """Optional MarkItDown extra selectable during setup or in Settings."""

    id: str
    label: str
    extensions: tuple[str, ...]
    description: str
    default_selected: bool = False
    requires_internet: bool = False
    may_require_ffmpeg: bool = False

    @property
    def extensions_display(self) -> str:
        """Human-readable comma-separated extension list."""
        return ", ".join(self.extensions)


@dataclass(frozen=True)
class BuiltinFormat:
    """File format supported by MarkItDown without optional extras."""

    label: str
    extensions: tuple[str, ...]


BUILTIN_FORMATS: tuple[BuiltinFormat, ...] = (
    BuiltinFormat(label="HTML", extensions=(".html", ".htm")),
    BuiltinFormat(label="CSV", extensions=(".csv",)),
    BuiltinFormat(label="JSON", extensions=(".json",)),
    BuiltinFormat(label="XML", extensions=(".xml",)),
    BuiltinFormat(label="EPUB", extensions=(".epub",)),
    BuiltinFormat(label="ZIP", extensions=(".zip",)),
)

EXTRA_OPTIONS: tuple[ExtraOption, ...] = (
    ExtraOption(
        id="pdf",
        label="PDF",
        extensions=(".pdf",),
        description="PDF documents (.pdf)",
        default_selected=True,
    ),
    ExtraOption(
        id="docx",
        label="Word",
        extensions=(".docx",),
        description="Microsoft Word documents (.docx)",
        default_selected=True,
    ),
    ExtraOption(
        id="pptx",
        label="PowerPoint",
        extensions=(".pptx",),
        description="PowerPoint presentations (.pptx)",
        default_selected=True,
    ),
    ExtraOption(
        id="xlsx",
        label="Excel",
        extensions=(".xlsx",),
        description="Excel workbooks (.xlsx)",
        default_selected=True,
    ),
    ExtraOption(
        id="xls",
        label="Legacy Excel",
        extensions=(".xls",),
        description="Older Excel workbooks (.xls)",
        default_selected=False,
    ),
    ExtraOption(
        id="outlook",
        label="Outlook",
        extensions=(".msg",),
        description="Outlook email messages (.msg)",
        default_selected=False,
    ),
    ExtraOption(
        id="audio-transcription",
        label="Audio transcription",
        extensions=(".wav", ".mp3", ".m4a", ".flac", ".ogg", ".wma", ".aac"),
        description="Speech-to-text for audio files (.wav, .mp3, .m4a, .flac, .ogg, .wma, .aac)",
        default_selected=False,
        requires_internet=True,
        may_require_ffmpeg=True,
    ),
)

EXTRA_BY_ID: dict[str, ExtraOption] = {extra.id: extra for extra in EXTRA_OPTIONS}

_EXTENSION_TO_EXTRA: dict[str, ExtraOption] = {
    ext.lower(): extra
    for extra in EXTRA_OPTIONS
    for ext in extra.extensions
}

_BUILTIN_EXTENSIONS: frozenset[str] = frozenset(
    ext.lower()
    for fmt in BUILTIN_FORMATS
    for ext in fmt.extensions
)

AUDIO_AND_FFMPEG_NOTICE = (
    "Audio transcription requires an active internet connection. "
    "Some audio and media formats (such as MP3, M4A, FLAC, OGG, AAC, and WMA) "
    "may also require FFmpeg to be installed separately on your system."
)


def get_extra_ids() -> list[str]:
    """Return all supported extra IDs in canonical display order."""
    return [extra.id for extra in EXTRA_OPTIONS]


def get_default_selected_extras() -> list[str]:
    """Return the extras pre-checked on first launch."""
    return [extra.id for extra in EXTRA_OPTIONS if extra.default_selected]


def get_builtin_labels_summary() -> str:
    """Return a concise summary of formats that work without any extra."""
    return ", ".join(fmt.label for fmt in BUILTIN_FORMATS)


def normalize_extras(extras: Iterable[str]) -> list[str]:
    """Deduplicate, drop unknown entries, and sort extras into canonical order."""
    requested = {item.strip().lower() for item in extras if isinstance(item, str)}
    return [extra.id for extra in EXTRA_OPTIONS if extra.id in requested]


def build_markitdown_requirement(extras: Iterable[str]) -> str:
    """Build the pip requirement string for uv pip install."""
    normalized = normalize_extras(extras)
    if not normalized:
        return "markitdown"
    return f"markitdown[{','.join(normalized)}]"


def is_builtin_extension(extension: str) -> bool:
    """Return True if the file extension works with base MarkItDown (no extra)."""
    return extension.lower() in _BUILTIN_EXTENSIONS


def get_required_extra_for_path(path: Path | str) -> ExtraOption | None:
    """Return the ExtraOption required for a given file path, or None if not mapped."""
    suffix = Path(path).suffix.lower()
    return _EXTENSION_TO_EXTRA.get(suffix)


def get_missing_extras_for_paths(
    paths: Iterable[Path | str],
    installed_extras: Iterable[str],
) -> list[ExtraOption]:
    """Return unique ExtraOption objects needed by paths but not currently installed."""
    installed = set(normalize_extras(installed_extras))
    needed_ids: set[str] = set()
    for path in paths:
        extra = get_required_extra_for_path(path)
        if extra is not None and extra.id not in installed:
            needed_ids.add(extra.id)
    return [extra for extra in EXTRA_OPTIONS if extra.id in needed_ids]


def build_file_dialog_filter() -> str:
    """Build a Qt QFileDialog filter covering all built-in and optional formats."""
    all_patterns: list[str] = []
    category_filters: list[str] = []

    builtin_patterns = [f"*{ext}" for fmt in BUILTIN_FORMATS for ext in fmt.extensions]
    all_patterns.extend(builtin_patterns)
    category_filters.append(f"Built-in formats ({' '.join(builtin_patterns)})")

    for extra in EXTRA_OPTIONS:
        patterns = [f"*{ext}" for ext in extra.extensions]
        all_patterns.extend(patterns)
        category_filters.append(f"{extra.label} ({' '.join(patterns)})")

    supported_filter = f"Supported files ({' '.join(all_patterns)})"
    return ";;".join([supported_filter, *category_filters, "All files (*)"])