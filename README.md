# h5forest

[![PyPI - Version](https://img.shields.io/pypi/v/h5forest.svg?logo=pypi)](https://pypi.org/project/h5forest/)
[![PyPI downloads](https://img.shields.io/pypi/dm/h5forest.svg)](https://pypi.org/project/h5forest/)
[![Python versions](https://img.shields.io/pypi/pyversions/h5forest.svg)](https://pypi.org/project/h5forest/)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Contributions welcome](https://img.shields.io/badge/contributions-welcome-brightgreen.svg?style=flat)](https://github.com/WillJRoper/h5forest/blob/main/CONTRIBUTING.md)
[![Test Suite](https://github.com/WillJRoper/h5forest/actions/workflows/test.yml/badge.svg)](https://github.com/WillJRoper/h5forest/actions/workflows/test.yml)
[![codecov](https://codecov.io/gh/WillJRoper/h5forest/branch/main/graph/badge.svg)](https://codecov.io/gh/WillJRoper/h5forest)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit&logoColor=white)](https://github.com/pre-commit/pre-commit)

HDF5 Forest (`h5forest`) is a Text-based User Interface (TUI) for exploring HDF5 files.

![h5forest browsing a FLARES galaxy catalogue: viewing values, a summary, a log-log scatter plot, search and a histogram](https://raw.githubusercontent.com/WillJRoper/h5forest/main/docs/assets/demo.gif)

`h5ls` works, and `h5glance` is a great improvement, so "Why bother?" I hear you ask.

Well, `h5forest` brings interactivity and new functionality not available in its long-standing brethren. `h5forest` includes:

<img src="https://raw.githubusercontent.com/WillJRoper/h5forest/main/docs/assets/screenshot.jpg"
     alt="h5forest showing a dataset's values, metadata, attributes and summary"
     width="550"
     align="right">

- An interactive interface capable of handling large files with deep hierarchies.
- Fully asynchronous operation for a blazingly fast (🔥) and responsive feel.
- A real-time metadata and attribute display.
- Memory efficiency with lazy loading.
- Peeking inside Datasets.
- On-the-fly statistics.
- Scatter plots, density maps and histograms drawn right in the terminal (or in `matplotlib` windows if you prefer).
- Fuzzy search with real-time filtering to quickly find datasets and groups.
- A fully terminal-based interface with optional vim-style navigation (configurable in `~/.h5forest/config.yaml`).

<br clear="right">

For more details [read the documentation](https://willjroper.github.io/h5forest/) for installation, usage guides, and examples.

## Getting started

`h5forest` can be installed through `pip`:

```bash
pip install h5forest
```

You will now have the `h5forest` command installed. Simply run

```
h5forest /path/to/hdf5/file.hdf5
```

on the command line to get started exploring a file.

## Testimonials

"This is the most compelling and useful procrastination I've ever seen" - Frustrated collaborator waiting for actual work to be done.

"Why has no one done this before? Let’s nominate him for a peerage." - Professor incapable of peerage nomination.

"Nice" - PhD supervisor.
