"""Tests for h5forest.progress module."""

from unittest.mock import Mock, patch

from h5forest.progress import ProgressBar


class TestProgressBar:
    """Test the ProgressBar class."""

    def test_progress_bar_init(self):
        """Test ProgressBar initialization."""
        with (
            patch("h5forest.h5_forest.H5Forest") as mock_forest_class,
            patch("h5forest.progress.get_window_size") as mock_get_window_size,
        ):
            mock_forest = Mock()
            mock_forest.call_in_ui.side_effect = lambda f, *a: f(*a)
            mock_forest_class.return_value = mock_forest
            mock_get_window_size.return_value = (24, 80)

            pb = ProgressBar(total=100, description="test")

            assert pb.total_steps == 100
            assert pb.current_step == 0
            assert pb.description == "test"

    def test_progress_bar_update(self):
        """Test ProgressBar update method."""
        with (
            patch("h5forest.h5_forest.H5Forest") as mock_forest_class,
            patch("h5forest.progress.get_window_size") as mock_get_window_size,
        ):
            mock_forest = Mock()
            mock_forest.call_in_ui.side_effect = lambda f, *a: f(*a)
            mock_forest_class.return_value = mock_forest
            mock_get_window_size.return_value = (24, 80)

            pb = ProgressBar(total=100)
            pb.update_progress(25)

            assert pb.current_step == 25
            # Should update text area
            assert hasattr(pb, "text_area")

    def test_progress_bar_advance(self):
        """Test ProgressBar advance method."""
        with (
            patch("h5forest.h5_forest.H5Forest") as mock_forest_class,
            patch("h5forest.progress.get_window_size") as mock_get_window_size,
        ):
            mock_forest = Mock()
            mock_forest.call_in_ui.side_effect = lambda f, *a: f(*a)
            mock_forest_class.return_value = mock_forest
            mock_get_window_size.return_value = (24, 80)

            pb = ProgressBar(total=100)
            pb.advance(step=25)

            assert pb.current_step == 25

    def test_progress_bar_context_manager(self):
        """Test ProgressBar as context manager."""
        with (
            patch("h5forest.h5_forest.H5Forest") as mock_forest_class,
            patch("h5forest.progress.get_window_size") as mock_get_window_size,
        ):
            mock_forest = Mock()
            mock_forest.call_in_ui.side_effect = lambda f, *a: f(*a)
            mock_forest_class.return_value = mock_forest
            mock_get_window_size.return_value = (24, 80)

            with ProgressBar(total=100) as pb:
                pb.advance(50)
                assert pb.current_step == 50

    def test_progress_bar_with_zero_total(self):
        """Test ProgressBar with zero total (edge case)."""
        with (
            patch("h5forest.h5_forest.H5Forest") as mock_forest_class,
            patch("h5forest.progress.get_window_size") as mock_get_window_size,
        ):
            mock_forest = Mock()
            mock_forest.call_in_ui.side_effect = lambda f, *a: f(*a)
            mock_forest_class.return_value = mock_forest
            mock_get_window_size.return_value = (24, 80)

            pb = ProgressBar(total=0)

            # An empty dataset is immediately complete, not a crash
            pb.update_progress(0)

            assert pb.current_step == 0
            assert "100.00%" in pb.text_area.text

    def test_progress_bar_description(self):
        """Test ProgressBar with description."""
        with (
            patch("h5forest.h5_forest.H5Forest") as mock_forest_class,
            patch("h5forest.progress.get_window_size") as mock_get_window_size,
        ):
            mock_forest = Mock()
            mock_forest.call_in_ui.side_effect = lambda f, *a: f(*a)
            mock_forest_class.return_value = mock_forest
            mock_get_window_size.return_value = (24, 80)

            pb = ProgressBar(total=100, description="Processing")

            assert pb.description == "Processing"
            assert pb.total_steps == 100


def test_progress_flag_cleared_and_completes_at_100_percent():
    """The bar is hidden on exit and never reports more than 100%."""
    with (
        patch("h5forest.h5_forest.H5Forest") as forest_cls,
        patch("h5forest.progress.get_window_size", return_value=(24, 80)),
    ):
        forest = forest_cls.return_value
        forest.call_in_ui.side_effect = lambda f, *a: f(*a)
        forest.flag_progress_bar = False
        with ProgressBar(total=10) as pb:
            assert forest.flag_progress_bar is True
            pb.advance(4)
        assert forest.flag_progress_bar is False
        assert "100.00% (10/10)" in pb.text_area.text


def test_progress_redraws_only_when_percent_changes_and_bars_share_panel():
    """Many tiny chunks do not flood the UI; overlapping bars keep it shown."""
    with (
        patch("h5forest.h5_forest.H5Forest") as forest_cls,
        patch("h5forest.progress.get_window_size", return_value=(24, 80)),
    ):
        forest = forest_cls.return_value
        forest.call_in_ui.side_effect = lambda f, *a: f(*a)
        renders = []
        with ProgressBar(total=10_000) as first:
            first._render = renders.append
            for _ in range(10_000):
                first.advance(1)
            with ProgressBar(total=1):
                assert forest.flag_progress_bar is True
            # The inner bar finishing must not hide the outer one
            assert forest.flag_progress_bar is True
        assert forest.flag_progress_bar is False
        assert len(renders) <= 101
