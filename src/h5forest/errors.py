"""A module containing functions for graceful error handling."""

import traceback
from importlib.util import find_spec
from pathlib import Path


def error_handler(func):
    """
    Wrap a function in a try/except block to catch errors.

    Errors are printed to the mini buffer with detailed context including:
    - Class name (if method)
    - Module and file location
    - Line number where error occurred
    - Full exception message

    Args:
        func (function):
            The function to wrap.
    """

    def wrapper(*args, **kwargs):
        """Wrap the function."""
        try:
            return func(*args, **kwargs)
        except KeyboardInterrupt:
            # Re-raise the KeyboardInterrupt to ensure it's not caught here
            raise
        except Exception as e:
            # Nested import to avoid circular dependencies
            from h5forest.h5_forest import H5Forest

            # Bad input or data (e.g. zeros on a log axis) is the user's to
            # fix, so give them the message without our internals
            if isinstance(e, (ValueError, PluginError)):
                H5Forest().print(f"Error: {e}")
                return None

            # Get detailed error context
            tb = traceback.extract_tb(e.__traceback__)

            # Find the frame where the error actually occurred (last frame)
            if tb:
                last_frame = tb[-1]
                filename = Path(last_frame.filename).name
                lineno = last_frame.lineno
                location = f"{filename}:{lineno}"
            else:
                location = "unknown"

            # Try to get class name if this is a method
            qualname = func.__qualname__
            if "." in qualname:
                # It's a method, extract class name
                class_name = qualname.rsplit(".", 1)[0]
                method_name = qualname.rsplit(".", 1)[1]
                context = f"{class_name}.{method_name}"
            else:
                # It's a function
                context = func.__name__

            # Build error message with context
            error_msg = f"ERROR@{context} ({location}): {e}"

            H5Forest().print(error_msg)

    return wrapper


# HDF5 error text that means a compression filter is not installed
MISSING_FILTER_TEXT = ("not registered", "plugin", "can't open directory")


class PluginError(Exception):
    """A dataset needs an HDF5 compression filter that is not installed."""


def handle_plugins(func):
    """
    Wrap a function in a try/except block to catch the OSError
    which occurs when h5py is missing its plugins.

    The error is transformed into an PluginError which recommends
    users install h5py with hdf5plugin.

    Args:
        func (function):
            The function to wrap.
    """

    def wrapper(*args, **kwargs):
        """Call ``func``, turning HDF5 read errors into readable ones."""
        try:
            return func(*args, **kwargs)
        except OSError as e:
            message = str(e)
            # Only a missing compression filter is helped by hdf5plugin
            # (not e.g. "filter returned failure", a damaged chunk)
            if any(text in message.lower() for text in MISSING_FILTER_TEXT):
                hint = (
                    "it is not installed in your HDF5 plugin path"
                    if find_spec("hdf5plugin")
                    else 'try `pip install "h5forest[hdf5plugin]"`'
                )
                raise PluginError(
                    "Cannot read dataset: it needs an HDF5 compression "
                    f"filter ({hint})"
                ) from e
            raise ValueError(f"Cannot read dataset: {message}") from e

    return wrapper
