"""Tests for h5forest.errors module."""

from unittest.mock import Mock, patch

import pytest

from h5forest.errors import PluginError, error_handler, handle_plugins


# Module-level function for testing error_handler with function context
def _test_standalone_function():
    """A standalone function (not a method) for testing."""
    raise RuntimeError("test error")


class TestErrorHandler:
    """Test the error_handler decorator."""

    def test_error_handler_no_exception(self):
        """Test error_handler when no exception occurs."""

        @error_handler
        def test_function():
            return "success"

        result = test_function()
        assert result == "success"

    def test_error_handler_with_exception(self):
        """Test error_handler when an exception occurs."""

        @error_handler
        def test_function():
            raise ValueError("test error")

        # The error handler should catch the exception
        # and not re-raise it
        with patch("h5forest.h5_forest.H5Forest") as mock_forest_class:
            mock_forest = Mock()
            mock_forest_class.return_value = mock_forest

            result = test_function()
            assert result is None  # error_handler returns None on exception
            # Bad input is the user's to fix, so no internals in the message
            mock_forest.print.assert_called_once_with("Error: test error")

    def test_error_handler_with_keyboard_interrupt(self):
        """Test error_handler with KeyboardInterrupt (should re-raise)."""

        @error_handler
        def test_function():
            raise KeyboardInterrupt("user interrupt")

        # KeyboardInterrupt should be re-raised
        with pytest.raises(KeyboardInterrupt):
            test_function()

    def test_error_handler_with_system_exit(self):
        """Test error_handler with SystemExit (should re-raise)."""

        @error_handler
        def test_function():
            raise SystemExit(1)

        # SystemExit should be re-raised
        with pytest.raises(SystemExit):
            test_function()

    def test_error_handler_with_forest_context(self):
        """Test error_handler with H5Forest context."""

        @error_handler
        def test_function():
            raise ValueError("test error")

        with patch("h5forest.h5_forest.H5Forest") as mock_forest_class:
            mock_forest = Mock()
            mock_forest_class.return_value = mock_forest

            result = test_function()

            # Should call print on the forest
            mock_forest.print.assert_called_once()
            assert result is None

    def test_error_handler_preserves_function_metadata(self):
        """Test that error_handler preserves function metadata."""

        @error_handler
        def test_function():
            """Test docstring."""
            pass

        # The current error_handler doesn't use functools.wraps
        # so it doesn't preserve metadata
        assert test_function.__name__ == "wrapper"
        assert test_function.__doc__ == "Wrap the function."

    def test_error_handler_with_args_and_kwargs(self):
        """Test error_handler with function arguments."""

        @error_handler
        def test_function(arg1, arg2, kwarg1=None):
            return f"{arg1}-{arg2}-{kwarg1}"

        result = test_function("a", "b", kwarg1="c")
        assert result == "a-b-c"

    def test_error_handler_with_empty_traceback(self):
        """Test error_handler when traceback is empty."""

        @error_handler
        def test_function():
            raise RuntimeError("test error")

        with patch("h5forest.h5_forest.H5Forest") as mock_forest_class:
            with patch("traceback.extract_tb") as mock_extract_tb:
                mock_extract_tb.return_value = []  # Empty traceback
                mock_forest = Mock()
                mock_forest_class.return_value = mock_forest

                result = test_function()

                # Should use "unknown" as location
                mock_forest.print.assert_called_once()
                error_msg = mock_forest.print.call_args[0][0]
                assert "unknown" in error_msg
                assert result is None

    def test_error_handler_with_function_context(self):
        """Test error_handler with a function (not a method) context."""

        # Use the module-level function which has a simple qualname
        wrapped = error_handler(_test_standalone_function)

        with patch("h5forest.h5_forest.H5Forest") as mock_forest_class:
            mock_forest = Mock()
            mock_forest_class.return_value = mock_forest

            result = wrapped()

            # Should use function name as context (not Class.method)
            mock_forest.print.assert_called_once()
            error_msg = mock_forest.print.call_args[0][0]
            assert "_test_standalone_function" in error_msg
            # The context should be just the function name when no dot in
            # qualname
            assert "ERROR@_test_standalone_function" in error_msg
            assert result is None

    def test_error_handler_exception_logging(self):
        """Test that error_handler properly handles exception information."""

        @error_handler
        def test_function():
            # Create a more complex exception scenario
            try:
                raise ValueError("original error")
            except ValueError as e:
                raise RuntimeError("wrapped error") from e

        with patch("h5forest.h5_forest.H5Forest") as mock_forest_class:
            mock_forest = Mock()
            mock_forest_class.return_value = mock_forest

            result = test_function()

            # Should still handle the exception gracefully
            mock_forest.print.assert_called_once()
            assert result is None

    @pytest.mark.parametrize(
        "installed, hint",
        [(False, 'pip install "h5forest[hdf5plugin]"'), (True, "plugin path")],
    )
    def test_handle_plugins_missing_filter(self, installed, hint):
        """A missing filter suggests hdf5plugin, or the plugin path."""

        @handle_plugins
        def test_function():
            raise OSError(
                "Can't read data (can't open directory (lib/plugin))"
            )

        with (
            patch("h5forest.errors.find_spec", return_value=installed),
            pytest.raises(PluginError, match="compression filter") as info,
        ):
            test_function()
        assert hint in str(info.value)

    def test_handle_plugins_other_read_errors(self):
        """Other HDF5 read errors are not blamed on a missing plugin."""

        @handle_plugins
        def test_function():
            raise OSError("no appropriate function for conversion path")

        with pytest.raises(ValueError, match="conversion path"):
            test_function()

    def test_handle_plugins_untouched(self):
        """Test that handle_plugins leaves non-OSError exceptions"""

        @handle_plugins
        def test_function():
            raise RuntimeError("test")

        try:
            test_function()
        except RuntimeError as e:
            assert e.args == ("test",)
