"""Yhwach agent package."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("yhwach")
except PackageNotFoundError:
    __version__ = "0.1.10"
