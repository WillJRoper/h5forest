"""A module defining configuration management for h5forest.

This module provides a singleton `ConfigManager` that loads and manages
user configuration from ``~/.h5forest/config.yaml``. The initial configuration
is seeded from the packaged YAML template ``h5forest/default_config.yaml`` and
then written to the user's config directory on first run. Subsequent runs will
round-trip the user's file (preserving comments and ordering) and merge in any
new options shipped with h5forest.

Packaging
---------
Include ``h5forest/default_config.yaml`` as package data, for example:

- ``pyproject.toml``:
    [tool.setuptools.package-data]
    "h5forest" = ["default_config.yaml"]

- ``MANIFEST.in``:
    include h5forest/default_config.yaml

Dependencies
------------
- ruamel.yaml>=0.18  (round-trip YAML with preserved comments)
"""

from __future__ import annotations

import contextlib
import copy
import math
import os
import re
import tempfile
import warnings
from importlib import resources as importlib_resources
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from prompt_toolkit.key_binding import KeyBindings
from ruamel.yaml import YAML

from h5forest import __version__
from h5forest.errors import error_handler
from h5forest.styles import make_style

# Bin count caps: the density map holds bins x bins counts and the terminal
# histogram draws every bar, so huge counts would eat memory or freeze the UI
MAX_HIST_BINS = 10_000
MAX_DENSITY_BINS = 2_000


def _umask() -> int:
    """Return the process umask (it can only be read by setting it)."""
    mask = os.umask(0)
    os.umask(mask)
    return mask


def _release(version):
    """Return the (major, minor, patch) numbers of a version string.

    Only the leading release numbers count ("2.1.1.dev3+g..." is 2.1.1,
    not the dev number).
    """
    match = re.match(r"\s*v?(\d+(?:\.\d+){0,2})", str(version))
    return tuple(int(n) for n in match.group(1).split(".")) if match else ()


def _is_newer_config(version):
    """Return whether a config was written by a newer h5forest.

    Without git tags (e.g. a shallow clone) setuptools_scm calls this
    build 0.1.dev...: its real version is unknown, so nothing is newer.
    """
    if str(__version__).startswith("0.1.dev"):
        return False
    return _release(version) > _release(__version__)


class ConfigManager:
    """Singleton class to manage h5forest configuration.

    This class loads configuration from ``~/.h5forest/config.yaml`` and
    provides helpers to access values using dot notation and keymap shortcuts.
    It ensures only one instance exists throughout the application lifecycle.

    Behavior:
      - On first run, copies the packaged ``default_config.yaml`` to the user's
        config path, stamping ``version`` with the running ``__version__``.
      - On subsequent runs, loads and *round-trips* the user's config, merging
        any *new* options from the packaged template while preserving comments,
        ordering, and user values.
      - If the user's config version differs from the package template version,
        automatically updates the stored ``version`` and writes the file.

    Attributes:
        VIM_RESERVED_KEYS:
            Keys that cannot be remapped when vim mode is enabled.
    """

    # Singleton instance and initialization flag.
    _instance: Optional["ConfigManager"] = None
    _initialized: bool = False

    # Reserved keys that cannot be remapped when vim mode is enabled.
    VIM_RESERVED_KEYS: Set[str] = {"h", "j", "k", "l", "g", "G"}

    def __new__(cls, use_default: bool = False) -> "ConfigManager":
        """Ensure only one instance of :class:`ConfigManager` exists.

        Args:
            use_default: If True, forces loading default config without
                reading from disk.

        Returns:
            ConfigManager: The singleton instance.

        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, use_default: bool = False) -> None:
        """Initialize the ConfigManager (only happens once).

        Args:
            use_default: If True, forces loading default config without
                reading from disk.
        """
        if self._initialized:
            return

        # Are we forcing default config load?
        self._use_default = use_default

        # Paths (see _yaml for the round-trip loader)
        self._config_dir = Path.home() / ".h5forest"
        self._config_path = self._config_dir / "config.yaml"
        self._template_path = importlib_resources.files("h5forest").joinpath(
            "data",
            "default_config.yaml",
        )

        # Round-trip document (CommentedMap) and plain dict mirrors, used for
        # validation and lookups.
        self._config_doc: Any = None
        self._defaults_plain: Dict[str, Any] = {}
        self._config: Dict[str, Any] = {}

        self._load_config()
        ConfigManager._initialized = True

    def _ensure_config_dir_exists(self) -> None:
        """Create the config directory if it does not exist."""
        # Not parents: a HOME that does not exist is not ours to create
        self._config_dir.mkdir(exist_ok=True)

    @property
    def _yaml(self) -> YAML:
        """Return a fresh round-trip YAML loader/dumper.

        A fresh one each time: loading a document with a ``%YAML 1.1``
        directive switches the instance to YAML 1.1, which would then read
        the template's ``n``/``y`` keys as booleans (and write the header
        into the config).
        """
        yaml = YAML(typ="rt")
        yaml.preserve_quotes = True
        yaml.indent(mapping=2, sequence=4, offset=2)
        return yaml

    def _load_default_template(self) -> Any:
        """Load the packaged default YAML template as a round-trip document.

        The template's ``version`` is overwritten with the current package
        version before returning.

        Returns:
            Any: A ruamel ``CommentedMap`` representing the template.
        """
        with importlib_resources.as_file(self._template_path) as p:
            with p.open("r", encoding="utf-8") as f:
                doc = self._yaml.load(f)
        # Stamp the runtime version into the template.
        doc["version"] = str(__version__)
        return doc

    def _create_default_config(self) -> None:
        """Create the initial user config file from the packaged template.

        Raises:
            OSError: If the file cannot be written.
        """
        self._ensure_config_dir_exists()
        self._write_doc(self._load_default_template())

    def _write_doc(self, doc: Any) -> None:
        """Write ``doc`` to the config file in one step.

        It goes to a temporary file that then replaces the config, so a
        failed write (full disk, quota) or another h5forest starting at the
        same time never sees a half-written file. A config the user made
        read-only is left alone.

        Raises:
            OSError: If the file cannot be written.
        """
        # Through a symlink (dotfile managers) replace the target
        target = self._config_path.resolve()
        if target.exists() and not os.access(target, os.W_OK):
            return
        try:
            f = tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=target.parent,
                suffix=".tmp",
                delete=False,
            )
        except PermissionError:
            # A read-only directory holding a writable file (e.g. a
            # dotfiles setup): write it in place, as before
            with target.open("w", encoding="utf-8") as f:
                self._yaml.dump(doc, f)
            return
        tmp = f.name
        try:
            with f:
                self._yaml.dump(doc, f)
            if target.exists():
                os.chmod(tmp, target.stat().st_mode)
            else:
                os.chmod(tmp, 0o666 & ~_umask())
            os.replace(tmp, target)
        except BaseException:
            with contextlib.suppress(OSError):
                os.remove(tmp)
            raise

    def _read_user_config(self) -> Any:
        """Return the user's config document, creating or replacing it.

        A file that does not parse is moved to ``config.yaml.bak`` (keeping
        any earlier backup) and replaced with the defaults, with a warning.

        Raises:
            OSError: If the file or its directory cannot be read or written.
        """
        if not self._config_path.exists():
            self._create_default_config()
        if not self._config_path.is_file():
            # e.g. a FIFO, which opening would wait on forever
            raise OSError(f"{self._config_path} is not a regular file")
        try:
            with self._config_path.open("r", encoding="utf-8") as f:
                user_doc = self._yaml.load(f) or {}
            if not isinstance(user_doc, dict):
                raise ValueError(
                    "the top level must be a mapping of sections, not "
                    f"{type(user_doc).__name__}"
                )
            return user_doc
        except OSError:
            # Unreadable is not broken: never replace the user's file
            raise
        except Exception as exc:
            # Keep the user's broken file so their edits are not lost, without
            # overwriting a backup kept from an earlier failure
            backup = self._config_path.with_suffix(".yaml.bak")
            n = 1
            while backup.exists():
                backup = self._config_path.with_suffix(f".yaml.bak.{n}")
                n += 1
            self._config_path.replace(backup)
            warnings.warn(
                f"Failed to read config at '{self._config_path}': {exc}. "
                f"Moved it to '{backup}' and using default configuration."
            )
            self._create_default_config()
            with self._config_path.open("r", encoding="utf-8") as f:
                return self._yaml.load(f) or {}

    def _load_config(self) -> None:
        """Load configuration from disk, creating or migrating as needed.

        The algorithm is:
          1. If the user config does not exist, create it from the template.
          2. Load the user config and the packaged template as round-trip docs.
          3. Recursively add any keys missing from the user config using the
             template as reference (preserving comments).
          4. Drop keymap actions h5forest no longer has (their keys would
             otherwise be validated, and warned about, on every start).
          5. If ``version`` differs, update it and mark the document as
             changed.
          6. If changed, write the updated doc back to disk.
          7. Cache a plain-dict mirror for fast lookups and validation.

        On YAML parse errors, the broken file is moved to ``config.yaml.bak``,
        a warning is emitted and a fresh default config is written.

        Raises:
            OSError: If reading or writing the config file fails.
        """
        # Read (creating if needed) the user's config. If the file or its
        # directory cannot be used (e.g. a read-only or unreadable home) carry
        # on with the defaults, leaving the user's file alone
        if not self._use_default:
            try:
                user_doc = self._read_user_config()
            except OSError as exc:
                warnings.warn(
                    f"Cannot use config at '{self._config_path}': {exc}. "
                    "Using default configuration."
                )
                self._use_default = True

        # If we're forcing default config load, skip the disk entirely and
        # just load the default template.
        if self._use_default:
            default_doc = self._load_default_template()
            self._config_doc = default_doc
            self._config = self._to_plain(default_doc)
            self._defaults_plain = self._to_plain(default_doc)
            return

        # Load default template.
        default_doc = self._load_default_template()

        # Merge missing keys from default into user config.
        changed = self._add_missing_keys(user_doc, default_doc)

        # A config written by a newer h5forest (another environment) is
        # used as it is: its keymaps are not obsolete, just unknown here,
        # and rewriting it would lose them
        newer = _is_newer_config(user_doc.get("version"))
        if not newer:
            changed |= self._drop_obsolete_keymaps(user_doc, default_doc)

        # Update version if it differs and flag that the config has changed.
        if not newer and (
            str(user_doc.get("version")) != str(default_doc.get("version"))
        ):
            user_doc["version"] = default_doc["version"]
            changed = True

        # If we made any changes, write back to disk including the new keys
        # and updated version.
        if changed and not newer:
            try:
                self._write_doc(user_doc)
            except Exception as exc:
                warnings.warn(f"Failed to write updated config: {exc}")

        # Cache both round-trip and plain forms.
        self._config_doc = user_doc
        self._config = self._to_plain(user_doc)
        self._defaults_plain = self._to_plain(default_doc)

        # Validate after load/merge.
        self._validate_bools()
        self._validate_config()
        self._validate_cursor_style()
        self._validate_large_dataset_gb()
        self._validate_keymaps()

    @staticmethod
    def _drop_obsolete_keymaps(target: Any, reference: Any) -> bool:
        """Remove keymap modes/actions that are not in ``reference``.

        Only the ``keymaps`` section is pruned: other unknown keys are left
        alone.

        Returns:
            bool: True if ``target`` was modified; False otherwise.
        """
        user_maps = target.get("keymaps")
        default_maps = reference.get("keymaps", {})
        if not isinstance(user_maps, dict):
            return False

        changed = False
        for mode in list(user_maps):
            if mode not in default_maps:
                del user_maps[mode]
                changed = True
                continue
            actions = user_maps[mode]
            if not isinstance(actions, dict):
                continue
            for action in list(actions):
                if action not in default_maps[mode]:
                    del actions[action]
                    changed = True
        return changed

    @staticmethod
    def _add_missing_keys(target: Any, reference: Any) -> bool:
        """Recursively add keys from ``reference`` to ``target`` if absent.

        This operates on ruamel round-trip nodes, so comments and anchors are
        preserved when copying nodes from ``reference`` to ``target``.

        Args:
            target: The document to modify in place.
            reference: The document providing the reference structure.

        Returns:
            bool: True if ``target`` was modified; False otherwise.
        """
        changed = False
        if not isinstance(reference, dict) or not isinstance(target, dict):
            return changed

        for key, ref_val in reference.items():
            # A section that is empty (None) or not a mapping at all (e.g.
            # ``keymaps: 5``) is unusable, so it is replaced by the defaults
            if key not in target or (
                isinstance(ref_val, dict) and not isinstance(target[key], dict)
            ):
                target[key] = copy.deepcopy(ref_val)
                changed = True
            else:
                tgt_val = target[key]
                if isinstance(ref_val, dict) and isinstance(tgt_val, dict):
                    if ConfigManager._add_missing_keys(tgt_val, ref_val):
                        changed = True
        return changed

    @staticmethod
    def _to_plain(node: Any) -> Any:
        """Convert a ruamel node tree to standard Python objects.

        Args:
            node: A value that may contain ruamel
                ``CommentedMap``/``CommentedSeq``.

        Returns:
            Any: The same data represented as ``dict``, ``list``, and scalars.
        """
        if isinstance(node, dict):
            return {k: ConfigManager._to_plain(v) for k, v in node.items()}
        if isinstance(node, list):
            return [ConfigManager._to_plain(x) for x in node]
        return node

    def _validate_config(self) -> None:
        """Validate configuration and protect reserved keys in vim mode.

        If the user maps a reserved key to an action that does not use that
        key by default, the binding falls back to the default and a warning
        is emitted.

        Reserved keys: ``h, j, k, l, g, G``.
        """
        vim_mode = self.get("configuration.vim_mode", False)
        if not vim_mode:
            return

        violations: List[str] = []
        # Known sections are mappings here: _add_missing_keys replaced any
        # that were not with the defaults. Modes and actions this version
        # does not know (a config from a newer h5forest) are not used here
        keymaps = self._config.get("keymaps", {})
        defaults = self._defaults_plain.get("keymaps", {})
        for mode, bindings in keymaps.items():
            if mode not in defaults:
                continue
            for action, key in bindings.items():
                if action not in defaults[mode]:
                    continue
                default_for_action = defaults[mode][action]
                if (
                    isinstance(key, str)
                    and key in self.VIM_RESERVED_KEYS
                    and key != default_for_action
                ):
                    violations.append(f"{mode}.{action} = '{key}'")
                    bindings[action] = default_for_action

        if violations:
            warnings.warn(
                "The following keybindings conflict with vim_mode and have "
                "been reset to their defaults:\n"
                + "\n".join(f"  - {v}" for v in violations)
                + "\n\nVim reserved keys: "
                + ", ".join(sorted(self.VIM_RESERVED_KEYS))
                + "\nTo use these keys for other actions, disable vim mode "
                "by setting\n  configuration.vim_mode: false\n"
            )

    def _validate_keymaps(self) -> None:
        """Reset keys prompt_toolkit cannot bind to the default with a warning.

        A blank entry is left alone, get_keymap falls back to the default.
        """
        defaults = self._defaults_plain.get("keymaps", {})
        bad: List[str] = []
        for mode, bindings in self._config.get("keymaps", {}).items():
            # Unknown modes and actions (a config from a newer h5forest)
            # are not used here
            if mode not in defaults:
                continue
            for action, key in bindings.items():
                # None: the default is used
                if key is None or action not in defaults[mode]:
                    continue
                # An unquoted digit (focus_tree: 1) is a YAML int
                if isinstance(key, int) and not isinstance(key, bool):
                    key = bindings[action] = str(key)
                try:
                    if not isinstance(key, str):
                        raise ValueError
                    KeyBindings().add(key)(lambda event: None)
                except ValueError:
                    default = defaults.get(mode, {}).get(action)
                    bad.append(
                        f"{mode}.{action} = {key!r} (using {default!r})"
                    )
                    bindings[action] = default
        if bad:
            warnings.warn(
                "Invalid keybindings reset to their defaults (keys are "
                "prompt_toolkit names, e.g. 'c-q' or 'f1'):\n"
                + "\n".join(f"  - {b}" for b in bad)
            )

    def _validate_cursor_style(self) -> None:
        """Reset an unparseable cursor_style to the default with a warning."""
        section = self._config["configuration"]
        value = section.get("cursor_style")
        default = self._defaults_plain["configuration"]["cursor_style"]
        try:
            if not isinstance(value, str):
                raise ValueError
            make_style(value)
        except ValueError:
            warnings.warn(
                f"Invalid configuration.cursor_style {value!r}; "
                f"using {default!r}."
            )
            section["cursor_style"] = default

    def _validate_large_dataset_gb(self) -> None:
        """Reset a non-numeric or negative threshold to the default."""
        section = self._config["configuration"]
        value = section.get("large_dataset_gb")
        default = self._defaults_plain["configuration"]["large_dataset_gb"]
        if not self._is_number(value) or value < 0:
            warnings.warn(
                f"Invalid configuration.large_dataset_gb {value!r}; "
                f"using {default!r}."
            )
            section["large_dataset_gb"] = default

    def _validate_bools(self) -> None:
        """Reset non-boolean switches (e.g. ``"false"``) to the default.

        Any non-empty string is truthy, so ``vim_mode: "false"`` would
        otherwise turn vim mode on.
        """
        section = self._config["configuration"]
        for key in ("vim_mode", "always_chunk"):
            value = section.get(key)
            default = self._defaults_plain["configuration"][key]
            if not isinstance(value, bool):
                warnings.warn(
                    f"Invalid configuration.{key} {value!r}, expected true "
                    f"or false; using {default!r}."
                )
                section[key] = default

    @error_handler
    def get(self, key_path: str, default: Any = None) -> Any:
        """Get a configuration value using dot notation.

        Dot notation descends through nested mappings. Keys containing slashes
        (e.g., ``expand/collapse``) are treated as literal key names.

        Args:
            key_path: Path to the config value (e.g.,
                ``"configuration.vim_mode"``).
            default: Value to return if the path does not exist.

        Returns:
            Any: The configuration value or ``default`` if not found.

        Example:
            >>> cfg = ConfigManager()
            >>> cfg.get("configuration.vim_mode")
            False
            >>> cfg.get("keymaps.normal_mode.quit")
            'q'
        """
        keys = key_path.split(".")
        value: Any = self._config
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default
        return value

    @error_handler
    def get_keymap(self, mode: str, action: str) -> Optional[str]:
        """Get a specific key binding for a mode and action.

        Args:
            mode: Mode name (e.g., ``"normal_mode"``, ``"tree_navigation"``).
            action: Action name (e.g., ``"quit"``, ``"move_up"``).

        Returns:
            Optional[str]: The key binding or ``None`` if not found.

        Example:
            >>> ConfigManager().get_keymap("normal_mode", "quit")
            'q'
        """
        v = self.get(f"keymaps.{mode}.{action}")

        # An entry left blank in the user's file falls back to the default
        if v is None:
            v = (
                self._defaults_plain.get("keymaps", {})
                .get(mode, {})
                .get(action)
            )

        # Ensure the result is a string if found, otherwise throw an error.
        if v is None:
            raise KeyError(
                f"Keymap for mode '{mode}' action '{action}' not found "
                f"in the config @ {self.config_path}."
            )
        elif not isinstance(v, str):
            raise ValueError(
                f"Keymap for mode '{mode}' action '{action}' is not a string."
            )
        return v

    def get_default_keymap(self, mode: str, action: str) -> Optional[str]:
        """Return the packaged default key for a mode and action.

        Args:
            mode: Mode name (e.g., ``"tree_navigation"``).
            action: Action name (e.g., ``"expand"``).

        Returns:
            Optional[str]: The default key binding, or ``None``.
        """
        return (
            self._defaults_plain.get("keymaps", {}).get(mode, {}).get(action)
        )

    @staticmethod
    def _is_number(value: Any) -> bool:
        """Return whether a value is a configurable numeric quantity.

        ``bool`` needs an explicit exclusion because Python treats it as a
        subclass of ``int``. Accepting ``True`` as a figure width or DPI would
        technically pass a normal numeric check, but it is almost certainly a
        typo in a YAML file and should fall back to the documented default.
        """
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
        )

    @classmethod
    def _is_plotting_value_valid(
        cls, section: str, option: str, value: Any
    ) -> bool:
        """Validate one plotting option before handing it to Matplotlib.

        The plotting config contains a mixture of ordinary values, optional
        Matplotlib keyword arguments, and a handful of small enums. Keeping
        the rules here means ``get_plotting_options`` can treat every option
        in the same way: a valid user value goes through, while anything else
        falls back to the packaged default with a warning.

        We intentionally return ``False`` for options we do not recognise.
        The caller only asks about keys from our defaults, so reaching the
        final branch usually means a new option was added without adding its
        validation rule here as well. Failing closed is safer than passing an
        unchecked value into Matplotlib and getting an opaque plotting error.
        """
        # Colours are optional because ``None`` asks Matplotlib to use its own
        # colour cycle or style defaults. A string is deliberately broad here:
        # Matplotlib understands named colours, hex values, and several other
        # string formats, and it remains the authority on those details.
        nullable_colors = {
            ("figure", "face_color"),
            ("figure", "axes_face_color"),
            ("scatter", "color"),
            ("scatter", "edge_color"),
            ("scatter", "line_color"),
            ("histogram", "color"),
            ("histogram", "edge_color"),
        }

        # Figure dimensions and DPI cannot do anything useful at zero or
        # below. These values are required, unlike the optional artist widths
        # below, so ``None`` is not accepted for this group.
        positive_numbers = {
            ("figure", "width"),
            ("figure", "height"),
            ("save", "dpi"),
            ("kitty", "text_scale"),
        }

        # A width of zero is meaningful here: it lets someone turn an edge or
        # line off without also changing its colour. ``None`` means that we do
        # not pass the keyword at all and let Matplotlib choose its default.
        non_negative_numbers = {
            ("scatter", "marker_line_width"),
            ("scatter", "line_width"),
            ("histogram", "line_width"),
        }

        # Matplotlib expresses alpha as a fraction. As with the other optional
        # artist settings, ``None`` means "leave this up to Matplotlib".
        alpha_options = {
            ("figure", "grid_alpha"),
            ("scatter", "alpha"),
            ("histogram", "alpha"),
        }
        key = (section, option)

        # Deal with the shared option families first, then handle the handful
        # of options whose rules are unique to one setting.
        if key in nullable_colors:
            from matplotlib.colors import is_color_like

            return value is None or (
                isinstance(value, str) and is_color_like(value)
            )

        # A huge DPI makes saving run out of memory
        if key == ("save", "dpi"):
            return cls._is_number(value) and 0 < value <= 1200
        # Likewise a huge kitty image
        if key == ("kitty", "text_scale"):
            return cls._is_number(value) and 0 < value <= 10
        if key in positive_numbers:
            return cls._is_number(value) and value > 0

        # Marker size differs from the required positive values only because
        # omitting it is useful: Matplotlib can then choose a style-dependent
        # default marker size.
        if key == ("scatter", "marker_size"):
            return value is None or (cls._is_number(value) and value > 0)
        if key in non_negative_numbers:
            return value is None or (cls._is_number(value) and value >= 0)
        if key in alpha_options:
            return value is None or (cls._is_number(value) and 0 <= value <= 1)

        # Do not accept 0/1 here even though bool is a subclass of int in
        # Python. Requiring an actual bool catches a surprisingly easy config
        # typo and keeps the public setting unambiguous.
        if key in {
            ("figure", "grid"),
            ("density", "log_color"),
            ("histogram", "terminal_outline"),
            ("kitty", "tight_layout"),
        }:
            return isinstance(value, bool)

        # These values are passed to Matplotlib as enums. Restricting them here
        # gives the user a useful config warning instead of a later exception
        # while a plot is being generated.
        if key == ("figure", "grid_axis"):
            return isinstance(value, str) and value in {"both", "x", "y"}
        if key == ("scatter", "marker"):
            from matplotlib.markers import MarkerStyle

            try:
                MarkerStyle(value)
            except (TypeError, ValueError):
                return False
            return isinstance(value, str)
        if key == ("scatter", "line_style"):
            from matplotlib.lines import lineStyles

            names = {"solid", "dashed", "dashdot", "dotted", "none"}
            return isinstance(value, str) and (
                value in lineStyles or value in names
            )

        # Bin counts must be a real positive integer. The explicit bool
        # check matters because ``isinstance(True, int)`` is true in Python.
        if key in {("histogram", "bins"), ("density", "bins")}:
            limit = (
                MAX_HIST_BINS if section == "histogram" else MAX_DENSITY_BINS
            )
            return (
                isinstance(value, int)
                and not isinstance(value, bool)
                and 0 < value <= limit
            )

        # These are the histogram renderers supported by the Plotter. Keeping
        # the whitelist in step with that implementation avoids accepting a
        # value here only to replace it later while constructing the plotter.
        if key == ("histogram", "type"):
            return isinstance(value, str) and value in {
                "bar",
                "step",
                "stepfilled",
            }

        # ``None`` disables Matplotlib's bounding-box adjustment (or uses its
        # default colormap); strings such as "tight" or "viridis" are passed
        # through for Matplotlib to interpret.
        if key == ("save", "bbox_inches"):
            return value is None or value == "tight"
        if key == ("density", "colormap"):
            from matplotlib import colormaps

            return value is None or (
                isinstance(value, str) and value in colormaps
            )

        # A style sheet must be one Matplotlib can find, or every later plot
        # would fail. Imported here so that reading a config stays cheap.
        if key == ("figure", "style"):
            from matplotlib import style

            return value is None or (
                isinstance(value, str)
                and value in ("default", *style.available)
            )

        # Unknown options are unsafe by default. See the docstring above for
        # why this is preferable to accepting an unchecked value here.
        return False

    @error_handler
    def get_plotting_options(self, section: str) -> Dict[str, Any]:
        """Return validated options for one plotting section.

        Invalid values fall back to their packaged defaults and emit a
        warning. Unknown user keys are left untouched in the config file but
        are not returned to plotting code.

        Args:
            section: One of ``figure``, ``scatter``, ``histogram``,
                ``density``, ``save`` or ``kitty``.

        Returns:
            Dict[str, Any]: Validated options for the requested section.
        """
        # The packaged defaults are also our schema. Building the result from
        # these keys, rather than directly returning the user's mapping, means
        # unknown settings never leak through as surprise Matplotlib kwargs.
        default_plotting = self._defaults_plain.get("plotting", {})
        if section not in default_plotting:
            raise KeyError(
                f"Unknown plotting configuration section: {section}"
            )

        defaults = default_plotting[section]
        configured = self.get(f"plotting.{section}", {})

        # A section can be valid YAML while still having the wrong shape, for
        # example ``scatter: red``. Treat the whole section as absent in that
        # case so each option below naturally resolves to its default.
        if not isinstance(configured, dict):
            warnings.warn(
                f"plotting.{section} must be a mapping; using defaults."
            )
            configured = {}

        # Validate one known option at a time. This gives a precise warning for
        # every bad value and, importantly, lets valid neighbours survive even
        # when another setting in the same section is malformed.
        options = {}
        for option, default in defaults.items():
            value = configured.get(option, default)
            if not self._is_plotting_value_valid(section, option, value):
                warnings.warn(
                    f"Invalid plotting.{section}.{option} value {value!r}; "
                    f"using default {default!r}."
                )
                value = default

            # Most values are immutable scalars today, but copying here keeps
            # this accessor safe if a list or mapping option is added later.
            # A plotter must not be able to mutate our cached config defaults.
            options[option] = copy.deepcopy(value)
        return options

    def get_plotting_backend(self) -> str:
        """Return where plots are shown.

        One of ``terminal`` (drawn as text), ``kitty`` (drawn as an image
        with the kitty graphics protocol) or ``matplotlib`` (a window). An
        invalid value falls back to ``terminal`` with a warning, like the
        other plotting options.
        """
        value = self.get("plotting.backend", "terminal")
        if value not in ("terminal", "kitty", "matplotlib"):
            warnings.warn(
                f"Invalid plotting.backend value {value!r}; "
                "using default 'terminal'."
            )
            return "terminal"
        return value

    @error_handler
    def is_vim_mode_enabled(self) -> bool:
        """Return whether vim mode is enabled.

        Returns:
            bool: True if vim mode is enabled; False otherwise.
        """
        return bool(self.get("configuration.vim_mode", False))

    @error_handler
    def always_chunk_datasets(self) -> bool:
        """Return whether datasets should always be chunked.

        Returns:
            bool: True if datasets should always be chunked; False otherwise.
        """
        return bool(self.get("configuration.always_chunk", False))

    def large_dataset_gb(self) -> float:
        """Return the size (GB) from which a dataset counts as large."""
        return self.get("configuration.large_dataset_gb", 1.0)

    def cursor_style(self) -> str:
        """Return the prompt_toolkit style string for the cursor row."""
        return self.get("configuration.cursor_style", "reverse")

    @property
    def config_path(self) -> Path:
        """Path to the user's ``config.yaml``."""
        return self._config_path

    @property
    def using_defaults(self) -> bool:
        """Whether the packaged defaults are in use instead of the file."""
        return self._use_default

    def changed_keymaps(self) -> list:
        """Return the keys the user has set away from their default.

        Returns:
            list: ``(mode, action, default, current)`` tuples.
        """
        return [
            (mode, action, key, self.get_keymap(mode, action))
            for mode, actions in self._defaults_plain.get(
                "keymaps", {}
            ).items()
            for action, key in actions.items()
            if self.get_keymap(mode, action) != key
        ]

    @property
    def config(self) -> Dict[str, Any]:
        """A shallow copy of the full configuration dictionary.

        Returns:
            Dict[str, Any]: The loaded configuration.
        """
        return self._config.copy()
