"""A module containing a custom progress bar.

This module contains a custom progress bar that can be used to display
progress in the application. This is needed because the prompt_toolkit
ProgressBar doesn't work within widget based applications. Additionally the
tqdm would require redirecting stdout and stderr which would break the entire
application.

Example usage:
    with ProgressBar(100) as bar:
        for i in range(100):
            bar.advance()
"""

import threading

from h5forest.utils import get_window_size

# Set when the app quits: chunked reads stop at their next chunk
CANCEL = threading.Event()


class Cancelled(Exception):
    """A background read was stopped because the app is quitting."""


# Background reads (summaries, plots), joined when the app quits
_workers = []
_workers_lock = threading.Lock()


def start_worker(target=None, thread_class=threading.Thread, thread=None):
    """Run ``target`` in a background thread joined when the app quits.

    ``thread`` starts an already made thread instead.

    Returns:
        threading.Thread: The started thread.
    """
    if thread is None:
        thread = thread_class(target=target, daemon=True)
    # Workers also start workers (a plot starts its range reads)
    with _workers_lock:
        _workers[:] = [t for t in _workers if t.is_alive()]
        _workers.append(thread)
        # Started inside the lock: a thread not yet started is not alive,
        # and another call would drop it from the list
        thread.start()
    return thread


def stop_workers():
    """Stop chunked reads at their next chunk and wait for every worker.

    A daemon thread frozen inside an h5py call at interpreter shutdown
    deadlocks HDF5's clean up; a whole (unchunked) read has to finish.
    """
    CANCEL.set()
    # A worker may start another while we wait (a plot's range read)
    while True:
        with _workers_lock:
            pending = [t for t in _workers if t.is_alive()]
            if not pending:
                _workers.clear()
                break
        for thread in pending:
            try:
                thread.join()
            except Exception:
                # A PlotThread passes its failure on; nobody to tell now
                pass
    CANCEL.clear()


class ProgressBar:
    """
    A class to represent a progress bar.

    This class is a custom progress bar with a simple approach to displaying
    progress in a prompt_toolkit TextArea. This is needed because the
    prompt_toolkit ProgressBar doesn't work within widget based applications.
    Additionally the tqdm would require redirecting stdout and stderr which
    would break the entire application.

    Attributes:
        total_steps (int):
            The total number of steps to complete.
        max_length (int):
            The maximum length of the progress bar.
        current_step (int):
            The current step in the progress bar.
        forest (h5forest.h5_forest.H5Forest):
            The H5Forest instance to use for the progress bar.
        text_area (h5forest.h5_forest.TextArea):
            The text area to display the progress bar in.
    """

    # Bars currently shown (only touched on the UI thread)
    _active = 0

    def __init__(self, total, description=""):
        """
        Initialize the progress bar.

        Args:
            total (int):
                The total number of steps to complete.
        """
        from h5forest.h5_forest import H5Forest

        self.total_steps = total
        self.max_length = get_window_size()[1] - 4
        self.current_step = 0
        self.description = description
        self.forest = H5Forest()
        self.text_area = self.forest.progress_bar_content

        # Last whole percentage drawn (redraw only when it changes, so a
        # dataset with very many chunks cannot flood the UI event loop)
        self._shown_percent = None

    def update_progress(self, step):
        """
        Update the progress bar.

        Args:
            step (int):
                The number of steps to increment the progress bar by.
        """
        # Increment the step
        self.current_step += step

        # An empty dataset has nothing to do, so it is immediately complete
        fraction = (
            self.current_step / self.total_steps if self.total_steps else 1.0
        )
        percent = int(fraction * 100)
        if percent == self._shown_percent:
            return
        self._shown_percent = percent

        # Define the text that'll appear at the end
        back = (
            f"{fraction * 100:.2f}% "
            f"({self.current_step}/{self.total_steps})"
            f" [{self.description}]"
        )

        # How long can the bar be including the end text?
        bar_length = self.max_length - len(back) - 3

        # Work out how many characters should be filled
        filled_length = int(bar_length * fraction)

        # Define the bar
        bar = "█" * filled_length + " " * (bar_length - filled_length)

        # Update the text area (on the UI thread, we may be in a worker)
        self.forest.call_in_ui(self._render, f"{bar} | {back}")

    def _render(self, text):
        """Show the bar text (UI thread only)."""
        self.text_area.text = text
        self.forest.app.invalidate()

    def _set_visible(self, visible):
        """Show or hide the progress panel (UI thread only).

        Several bars can run at once (e.g. a statistic and a histogram), so
        count them and only hide the panel when the last one finishes.
        """
        ProgressBar._active += 1 if visible else -1
        ProgressBar._active = max(ProgressBar._active, 0)
        self.forest.flag_progress_bar = ProgressBar._active > 0
        self.forest.app.invalidate()

    def __enter__(self):
        """Begin the progress bar."""
        # Only show the bar once we are inside the block, so __exit__ is
        # guaranteed to hide it again
        self.forest.call_in_ui(self._set_visible, True)
        self.update_progress(step=0)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """
        End the progress bar.

        Args:
            exc_type (type):
                The type of the exception.
            exc_val (Exception):
                The exception instance.
            exc_tb (Traceback):
                The traceback.
        """
        # Ensure the progress bar shows as complete
        self.update_progress(self.total_steps - self.current_step)

        # Reset the progress bar for potential reuse
        self.current_step = 0
        self._shown_percent = None

        # Cleanup and final update if necessary
        self.forest.call_in_ui(self._set_visible, False)

    def advance(self, step=1):
        """Advance the progress bar (raising Cancelled once quitting)."""
        if CANCEL.is_set():
            raise Cancelled("h5forest is quitting")
        self.update_progress(step=step)
