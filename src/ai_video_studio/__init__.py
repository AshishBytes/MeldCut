"""Thin backwards-compatibility shim forwarding ai_video_studio to meldcut."""

from __future__ import annotations

import importlib
import sys
import warnings

import meldcut as _meldcut

warnings.warn(
    "Package 'ai_video_studio' is deprecated; import 'meldcut' instead.",
    DeprecationWarning,
    stacklevel=2,
)

__version__ = _meldcut.__version__
__path__ = _meldcut.__path__  # Allow submodule imports like ai_video_studio.web.app


def __getattr__(name: str):
    return getattr(_meldcut, name)
