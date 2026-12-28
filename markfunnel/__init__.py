"""MarkFunnel desktop application package."""

APP_NAME = "MarkFunnel"
APP_VERSION = "1.0.0"
APP_ORG = "MarkFunnel"
APP_USER_MODEL_ID = "MarkFunnel.Desktop.1"
APP_TAGLINE = "Convert local files to Markdown using MarkItDown"
APP_LICENSE = "MIT"

INDEPENDENCE_NOTICE = (
    "MarkFunnel is an independent open-source project and is not affiliated with, "
    "endorsed by, or sponsored by Microsoft Corporation."
)

MARKITDOWN_REPO_URL = "https://github.com/microsoft/markitdown"
UV_REPO_URL = "https://github.com/astral-sh/uv"

__version__ = APP_VERSION

__all__ = [
    "APP_LICENSE",
    "APP_NAME",
    "APP_ORG",
    "APP_TAGLINE",
    "APP_USER_MODEL_ID",
    "APP_VERSION",
    "INDEPENDENCE_NOTICE",
    "MARKITDOWN_REPO_URL",
    "UV_REPO_URL",
    "__version__",
]