"""Module for handling user prompts when interacting with datasets.

This module provides an abstraction for prompting users before performing
operations on large datasets. Only datasets at least
``configuration.large_dataset_gb`` in size prompt: smaller ones fit in
memory, so they are simply loaded in one go.
"""

import math


def _unique(nodes):
    """Drop repeats (x and y may be two columns of one dataset)."""
    return list({id(node): node for node in nodes}.values())


def _size_gb(nodes):
    """Return the total uncompressed size of the nodes in GB."""
    return sum(node.nbytes for node in _unique(nodes)) / 10**9


def _n_chunks(nodes):
    """Return the total number of chunks across the chunked nodes."""
    return sum(
        math.prod(-(-s // c) for s, c in zip(node.shape, node.chunks))
        for node in _unique(nodes)
        if node.is_chunked
    )


def _ask_chunking(app, nodes, on_choice, return_to_normal):
    """Ask how to process chunked data.

    First asks whether to process chunk by chunk. If not, asks whether to
    load everything at once, otherwise aborts. Escape on either question
    aborts.

    Args:
        app (H5Forest): The main application instance.
        nodes (list): The nodes about to be processed.
        on_choice (callable): Called as ``on_choice(use_chunks)``.
        return_to_normal (bool): Return to normal mode when aborting.
    """
    chunked = [node for node in nodes if node.is_chunked]

    def choose(use_chunks):
        """Refocus the tree and run the operation with or without chunks."""
        app.default_focus()
        on_choice(use_chunks)

    def abort():
        """Refocus the tree and report that the operation was aborted."""
        app.default_focus()
        app.print("Operation aborted.")
        if return_to_normal:
            app.return_to_normal_mode()

    def ask_load_all():
        """Offer to load an unchunked dataset in full, or abort."""
        app.prompt_yn(
            "Should we load all at once? (If not, we will abort) [y/n]:",
            lambda: choose(False),
            abort,
            on_cancel=abort,
        )

    app.prompt_yn(
        f"Chunked Dataset found ({_size_gb(chunked):.2f} GB, "
        f"{_n_chunks(chunked)} chunks). "
        "Should we process chunk by chunk? [y/n]:",
        lambda: choose(True),
        ask_load_all,
        on_cancel=abort,
    )


def prompt_for_chunking_preference(app, nodes, operation_callback):
    """
    Prompt user about chunking preference for plotting/histogram operations.

    Args:
        app (H5Forest):
            The main application instance.
        nodes (list):
            List of Node objects to check for chunking.
        operation_callback (callable):
            Function to call with signature: operation_callback(use_chunks)
            where use_chunks is True to use chunked processing.
    """
    chunked = [node for node in nodes if node.is_chunked]
    unchunked = [node for node in nodes if not node.is_chunked]
    limit = app.config.large_dataset_gb()
    always_chunk = app.config.always_chunk_datasets()

    def confirm_unchunked(use_chunks):
        """Unchunked data is always read whole: ask first if it is large."""
        size = _size_gb(unchunked)
        if unchunked and size >= limit:
            app.prompt_yn(
                f"This data is {size:.2f} GB uncompressed. "
                "Proceed with load? [y/n]:",
                lambda: operation_callback(use_chunks=use_chunks),
                lambda: app.print("Operation aborted."),
            )
        else:
            operation_callback(use_chunks=use_chunks)

    if always_chunk or not chunked or _size_gb(chunked) < limit:
        # Chunked data is read chunk by chunk without asking, or small
        # enough to read in one go
        confirm_unchunked(always_chunk)
    else:
        # Loading it all at once is confirmed by the chunking questions
        _ask_chunking(
            app,
            nodes,
            lambda use_chunks: (
                confirm_unchunked(True)
                if use_chunks
                else operation_callback(use_chunks=False)
            ),
            return_to_normal=False,
        )


def prompt_for_dataset_operation(
    app, node, operation_callback, return_to_normal=True
):
    """
    Prompt workflow before computing statistics on a dataset.

    Large chunked datasets ask whether to process chunk by chunk (or load
    everything at once), large unchunked datasets ask before loading.
    Datasets smaller than ``configuration.large_dataset_gb`` never prompt.

    Args:
        app (H5Forest):
            The main application instance.
        node (Node):
            The dataset node to operate on.
        operation_callback (callable):
            Function to call with signature: operation_callback(use_chunks)
            where use_chunks is True to use chunked processing.
        return_to_normal (bool):
            If True, return to normal mode when the user aborts.
    """
    if app.config.always_chunk_datasets() and node.is_chunked:
        operation_callback(use_chunks=True)
        return

    def load_all():
        """Confirm before reading a large dataset into memory."""
        size = _size_gb([node])
        if size < app.config.large_dataset_gb():
            operation_callback(use_chunks=False)
            return

        def abort():
            """Refocus the tree and report that the operation was aborted."""
            app.default_focus()
            app.print("Operation aborted.")
            if return_to_normal:
                app.return_to_normal_mode()

        def proceed():
            """Refocus the tree and run the operation on the whole dataset."""
            app.default_focus()
            operation_callback(use_chunks=False)

        app.prompt_yn(
            f"This dataset is {size:.2f} GB uncompressed. "
            "Proceed with load? [y/n]:",
            proceed,
            abort,
        )

    if not node.is_chunked or _size_gb([node]) < app.config.large_dataset_gb():
        load_all()
        return

    # The chunking questions already confirm loading it all at once
    _ask_chunking(
        app,
        [node],
        lambda use_chunks: operation_callback(use_chunks=use_chunks),
        return_to_normal,
    )
