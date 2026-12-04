"""Fuzzy matching utilities for searching HDF5 tree paths.

This module provides fuzzy matching functionality using RapidFuzz's default
scoring algorithm for fast searching through large lists of paths.

Example usage:
    from h5forest.fuzzy import search_paths

    results = search_paths("grpmass", all_paths, limit=20)
    # Returns: [("/Group1/Mass_Data", 95.0), ("/Group2/Mass", 88.5), ...]
"""

import re

from rapidfuzz import process, utils


def get_match_indices(query, text):
    """
    Get the character indices in text that match the query.

    This performs a simple subsequence match to find which characters
    in the text correspond to characters in the query.

    Args:
        query (str):
            The search query string.
        text (str):
            The text to find matches in.

    Returns:
        list:
            List of character indices in text that matched query characters.
            Returns empty list if no match or empty query.
    """
    if not query or not text:
        return []

    query_lower = query.lower()
    text_lower = text.lower()
    matched_indices = []
    text_idx = 0

    # Try to find each query character in order
    for char in query_lower:
        try:
            text_idx = text_lower.index(char, text_idx)
            matched_indices.append(text_idx)
            text_idx += 1
        except ValueError:
            # Character not found - return what we have so far
            return matched_indices

    return matched_indices


def search_paths(query, paths, limit=20):
    """
    Search for paths matching the query using fuzzy matching.

    Uses RapidFuzz's default scoring algorithm with case-insensitive
    matching. Only returns results where all query characters appear in
    order in the path.

    Args:
        query (str):
            The search query string.
        paths (list):
            List of path strings to search through.
        limit (int):
            Maximum number of results to return (default: 20).

    Returns:
        list:
            List of tuples (path, score) sorted by score descending.
            Returns empty list if query is empty.
    """
    # Whitespace separates terms, as in fzf, so "z005 R200" works
    terms = query.split()
    if not terms or not paths:
        return []

    # Keep only paths containing every term's characters in order before
    # scoring, otherwise near-misses can crowd real matches out of the limit
    # Each "[^c]*c" step jumps straight to the next occurrence of c, so there
    # is only one way to match and no backtracking (a lazy ".*?" pattern
    # took seconds on names with many repeated characters, e.g. "000000")
    in_order = [
        re.compile(
            "".join(f"[^{re.escape(c)}]*{re.escape(c)}" for c in term),
            re.IGNORECASE,
        )
        for term in terms
    ]
    candidates = [
        path for path in paths if all(rx.match(path) for rx in in_order)
    ]

    # Rank the candidates with RapidFuzz's default scorer, case-insensitive
    results = process.extract(
        query=query,
        choices=candidates,
        limit=limit,
        processor=utils.default_process,  # Lowercase and strip whitespace
    )
    return [(choice, score) for choice, score, _ in results]
