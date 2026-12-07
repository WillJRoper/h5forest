"""Tests for the ConfigManager class."""

import os
import sys
import warnings
from unittest.mock import Mock, patch

import pytest
import yaml

from h5forest import __version__
from h5forest.config import ConfigManager


@pytest.fixture
def temp_config_dir(tmp_path):
    """Create a temporary config directory for testing."""
    config_dir = tmp_path / ".h5forest"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


@pytest.fixture
def temp_config_file(temp_config_dir):
    """Create a temporary config file for testing."""
    config_path = temp_config_dir / "config.yaml"
    return config_path


@pytest.fixture(autouse=True)
def reset_config_singleton():
    """Reset the ConfigManager singleton instance between tests."""
    ConfigManager._instance = None
    ConfigManager._initialized = False
    yield
    ConfigManager._instance = None
    ConfigManager._initialized = False


@pytest.fixture
def mock_home_dir(temp_config_dir):
    """Mock Path.home() to use temp directory."""
    with patch("h5forest.config.Path.home") as mock_home:
        mock_home.return_value = temp_config_dir.parent
        yield temp_config_dir.parent


@pytest.mark.parametrize("key", ["vim_mode", "always_chunk"])
@pytest.mark.parametrize("value", ["false", "no", "off", 1])
def test_non_boolean_switch_uses_default(mock_home_dir, key, value):
    """Strings like "false" must not switch an option on."""
    config_path = mock_home_dir / ".h5forest" / "config.yaml"
    config_path.write_text(yaml.dump({"configuration": {key: value}}))
    with pytest.warns(UserWarning, match=f"configuration.{key}"):
        config = ConfigManager()
    assert config.get(f"configuration.{key}") is False


class TestConfigManagerSingleton:
    """Test ConfigManager singleton behavior."""

    def test_singleton_instance(self, mock_home_dir):
        """Test that ConfigManager is a singleton."""
        config1 = ConfigManager()
        config2 = ConfigManager()

        assert config1 is config2

    def test_singleton_initialized_once(self, mock_home_dir):
        """Test that ConfigManager is initialized only once."""
        config1 = ConfigManager()
        config1._config["test"] = "value"

        config2 = ConfigManager()

        # Should have the same config since it's the same instance
        assert "test" in config2._config
        assert config2._config["test"] == "value"


@pytest.mark.parametrize(
    "section, option, value",
    [
        ("scatter", "marker", "zz"),
        ("scatter", "line_style", "foo"),
        ("scatter", "line_style", "Dashed"),
        ("scatter", "color", "nope"),
        ("figure", "face_color", "nope"),
        ("density", "colormap", "nope"),
        ("save", "bbox_inches", "foo"),
        ("save", "dpi", 100000),
    ],
)
def test_matplotlib_values_are_checked(section, option, value):
    """Values Matplotlib would reject are invalid, not passed through."""
    assert not ConfigManager._is_plotting_value_valid(section, option, value)


@pytest.mark.parametrize(
    "section, option, value",
    [
        ("scatter", "marker", "."),
        ("scatter", "line_style", "none"),
        ("scatter", "line_style", "--"),
        ("scatter", "color", "r"),
        ("histogram", "color", "#ff000080"),
        ("density", "colormap", "viridis"),
        ("save", "bbox_inches", "tight"),
        ("save", "dpi", 300),
    ],
)
def test_matplotlib_values_that_are_fine(section, option, value):
    """Ordinary Matplotlib values pass."""
    assert ConfigManager._is_plotting_value_valid(section, option, value)


class TestConfigFileCreation:
    """Test config file creation and default values."""

    def test_creates_config_directory(self, mock_home_dir):
        """Test that config directory is created if it doesn't exist."""
        # Use a different temp directory without .h5forest
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            config_dir = tmp_path / ".h5forest"

            # Directory shouldn't exist yet
            assert not config_dir.exists()

            with patch("h5forest.config.Path.home") as mock_home:
                mock_home.return_value = tmp_path
                ConfigManager()

            # Directory should now exist
            assert config_dir.exists()
            assert config_dir.is_dir()

    def test_creates_default_config_file(self, mock_home_dir):
        """Test that default config file is created if it doesn't exist."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"

        assert not config_path.exists()

        ConfigManager()

        assert config_path.exists()
        assert config_path.is_file()

    def test_default_config_is_valid_yaml(self, mock_home_dir):
        """Test that default config file contains valid YAML."""
        ConfigManager()

        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        with open(config_path, "r") as f:
            config = yaml.safe_load(f)

        assert isinstance(config, dict)
        assert "configuration" in config
        assert "plotting" in config
        assert "keymaps" in config

    def test_default_plotting_config(self, mock_home_dir):
        """Test that plotting defaults are available through dot notation."""
        config = ConfigManager()

        assert config.get("plotting.figure.width") == 3.5
        assert config.get("plotting.scatter.marker") == "."
        assert config.get("plotting.scatter.color") == "r"
        assert config.get("plotting.histogram.bins") == 50
        assert config.get("plotting.histogram.type") == "bar"
        assert config.get("plotting.save.dpi") == 100

    def test_default_vim_mode_disabled(self, mock_home_dir):
        """Test that vim mode is disabled by default."""
        config = ConfigManager()

        assert config.is_vim_mode_enabled() is False
        assert config.get("configuration.vim_mode") is False


class TestConfigLoading:
    """Test configuration loading from file."""

    def test_loads_existing_config(self, mock_home_dir):
        """Test loading an existing config file."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create custom config
        custom_config = {
            "configuration": {"vim_mode": False, "always_chunk": True},
            "keymaps": {"normal_mode": {"quit": "Q"}},
        }

        with open(config_path, "w") as f:
            yaml.dump(custom_config, f)

        config = ConfigManager()

        assert config.get("configuration.vim_mode") is False
        assert config.get("configuration.always_chunk") is True
        assert config.get("keymaps.normal_mode.quit") == "Q"

    def test_merges_with_defaults(self, mock_home_dir):
        """Test that user config is merged with defaults."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create partial config (only override vim_mode)
        custom_config = {"configuration": {"vim_mode": False}}

        with open(config_path, "w") as f:
            yaml.dump(custom_config, f)

        config = ConfigManager()

        # User override
        assert config.get("configuration.vim_mode") is False

        # Default values still present
        assert config.get("configuration.always_chunk") is False
        assert config.get("keymaps.normal_mode.quit") == "q"

    def test_get_plotting_options(self, mock_home_dir):
        """Test validated plotting section access."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)
        custom_config = {
            "plotting": {
                "scatter": {
                    "marker": "s",
                    "color": "navy",
                    "marker_size": 12,
                    "alpha": 0.5,
                }
            }
        }
        with open(config_path, "w") as f:
            yaml.dump(custom_config, f)

        options = ConfigManager().get_plotting_options("scatter")

        assert options["marker"] == "s"
        assert options["color"] == "navy"
        assert options["marker_size"] == 12
        assert options["alpha"] == 0.5
        assert options["line_style"] == "none"

    def test_invalid_plotting_options_use_defaults(self, mock_home_dir):
        """Test invalid plotting values warn and use packaged defaults."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)
        custom_config = {
            "plotting": {
                "figure": {
                    "width": -1,
                    "grid": "yes",
                    "grid_axis": ["x"],
                },
                "histogram": {"bins": 0, "type": ["pie"], "alpha": 2},
                "density": {"bins": True, "log_color": 1, "colormap": 5},
                "save": {"dpi": None},
            }
        }
        with open(config_path, "w") as f:
            yaml.dump(custom_config, f)

        config = ConfigManager()
        with pytest.warns(UserWarning, match="Invalid plotting"):
            figure = config.get_plotting_options("figure")
        with pytest.warns(UserWarning, match="Invalid plotting"):
            histogram = config.get_plotting_options("histogram")
        with pytest.warns(UserWarning, match="Invalid plotting"):
            density = config.get_plotting_options("density")
        with pytest.warns(UserWarning, match="Invalid plotting"):
            save = config.get_plotting_options("save")

        assert figure["width"] == 3.5
        assert figure["grid"] is True
        assert figure["grid_axis"] == "both"
        assert histogram["bins"] == 50
        assert histogram["type"] == "bar"
        assert histogram["alpha"] is None
        assert density == {"bins": 100, "log_color": True, "colormap": None}
        assert save["dpi"] == 100

    def test_density_plotting_options(self, mock_home_dir):
        """Test valid density options are returned as configured."""
        config = ConfigManager()
        config._config["plotting"]["density"] = {
            "bins": 30,
            "log_color": False,
            "colormap": "magma",
        }

        options = config.get_plotting_options("density")

        assert options == {"bins": 30, "log_color": False, "colormap": "magma"}

    def test_non_mapping_plotting_section_uses_defaults(self, mock_home_dir):
        """Test a plotting section with the wrong shape is ignored."""
        config = ConfigManager()
        config._config["plotting"]["scatter"] = "red"

        with pytest.warns(UserWarning, match="must be a mapping"):
            options = config.get_plotting_options("scatter")

        assert options["marker"] == "."
        assert options["color"] == "r"

    def test_plotting_backend(self, mock_home_dir):
        """The backend defaults to terminal; kitty and matplotlib are valid."""
        config = ConfigManager()
        assert config.get_plotting_backend() == "terminal"
        for backend in ("kitty", "matplotlib"):
            config._config["plotting"]["backend"] = backend
            assert config.get_plotting_backend() == backend

    @pytest.mark.parametrize("value", ["window", ["terminal"], None])
    def test_invalid_plotting_backend_uses_terminal(
        self, mock_home_dir, value
    ):
        """An invalid backend warns and falls back to terminal."""
        config = ConfigManager()
        config._config["plotting"]["backend"] = value
        with pytest.warns(UserWarning, match="Invalid plotting.backend"):
            assert config.get_plotting_backend() == "terminal"

    @patch("h5forest.h5_forest.H5Forest")
    def test_unknown_plotting_section_reports_error(
        self, mock_h5forest_class, mock_home_dir
    ):
        """Test requesting an unknown plotting section is reported safely."""
        mock_forest = Mock()
        mock_h5forest_class.return_value = mock_forest

        result = ConfigManager().get_plotting_options("unknown")

        assert result is None
        mock_forest.print.assert_called_once()
        assert (
            "Unknown plotting configuration section"
            in (mock_forest.print.call_args[0][0])
        )

    def test_unknown_plotting_option_is_invalid(self):
        """Test validator additions must explicitly define their rules."""
        assert not ConfigManager._is_plotting_value_valid(
            "scatter", "unknown", "value"
        )

    def test_handles_invalid_yaml(self, mock_home_dir):
        """Test handling of invalid YAML in config file."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create invalid YAML
        with open(config_path, "w") as f:
            f.write("invalid: yaml: content: ][")

        # Should emit a warning
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            config = ConfigManager()

            # Should fall back to defaults
            assert config.get("configuration.vim_mode") is False

            # Should have warning about failed config read
            assert len(w) > 0
            assert "Failed to read config" in str(w[0].message)

    def test_handles_missing_sections(self, mock_home_dir):
        """Test handling config files with missing sections."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create config with only configuration section
        custom_config = {"configuration": {"vim_mode": False}}

        with open(config_path, "w") as f:
            yaml.dump(custom_config, f)

        config = ConfigManager()

        # User config
        assert config.get("configuration.vim_mode") is False

        # Defaults should fill in missing keymaps
        assert config.get("keymaps.normal_mode.quit") == "q"


class TestGetMethods:
    """Test configuration retrieval methods."""

    def test_get_simple_key(self, mock_home_dir):
        """Test getting a simple key."""
        config = ConfigManager()

        vim_mode = config.get("configuration.vim_mode")
        assert vim_mode is False

    def test_get_nested_key(self, mock_home_dir):
        """Test getting a nested key using dot notation."""
        config = ConfigManager()

        quit_key = config.get("keymaps.normal_mode.quit")
        assert quit_key == "q"

    def test_get_missing_key_returns_default(self, mock_home_dir):
        """Test that missing keys return the default value."""
        config = ConfigManager()

        result = config.get("nonexistent.key", "default_value")
        assert result == "default_value"

    def test_get_keymap(self, mock_home_dir):
        """Test getting keymap values."""
        config = ConfigManager()

        quit_key = config.get_keymap("normal_mode", "quit")
        assert quit_key == "q"

        move_up = config.get_keymap("tree_navigation", "move_up")
        assert move_up == "up"

    def test_get_keymap_missing_raises_error(self, mock_home_dir):
        """Test that missing keymaps raise an error."""
        config = ConfigManager()

        # The error handler wraps the KeyError, so we expect a TypeError
        # when it tries to instantiate H5Forest without required args
        with pytest.raises((KeyError, TypeError)):
            config.get_keymap("nonexistent_mode", "action")


class TestVimModeValidation:
    """Test vim mode key reservation and validation."""

    def test_reserved_keys_list(self, mock_home_dir):
        """Test that reserved keys are defined."""
        config = ConfigManager()

        expected_keys = {"h", "j", "k", "l", "g", "G"}
        assert config.VIM_RESERVED_KEYS == expected_keys

    def test_validates_config_on_load(self, mock_home_dir):
        """Test that config validation runs on load."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Try to remap a reserved key with vim mode enabled
        custom_config = {
            "configuration": {"vim_mode": True},
            "keymaps": {
                "normal_mode": {"quit": "j"}  # Try to use reserved key
            },
        }

        with open(config_path, "w") as f:
            yaml.dump(custom_config, f)

        # Should emit a warning
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            ConfigManager()

            # Should have warning about conflict with vim_mode
            assert len(w) > 0
            warning_message = str(w[0].message)
            assert (
                "conflict with vim_mode" in warning_message
                or "vim" in warning_message.lower()
            )

    @pytest.mark.parametrize(
        "value, expected, warns",
        [
            ("blink", "blink", False),
            ("reverse blink", "reverse blink", False),
            ("blnik", "reverse", True),
            (3, "reverse", True),
        ],
    )
    def test_cursor_style(self, mock_home_dir, value, expected, warns):
        """Valid cursor styles are kept; invalid ones fall back with a
        warning."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        with open(config_path, "w") as f:
            yaml.dump({"configuration": {"cursor_style": value}}, f)

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            config = ConfigManager()

        assert config.cursor_style() == expected
        assert any("cursor_style" in str(x.message) for x in w) is warns

    def test_allows_reserved_keys_in_default_bindings(self, mock_home_dir):
        """Test that reserved keys are allowed in their default bindings."""
        config = ConfigManager()

        # Default bindings use arrow keys
        assert config.get_keymap("tree_navigation", "move_up") == "up"
        assert config.get_keymap("tree_navigation", "move_down") == "down"
        assert config.get_keymap("tree_navigation", "move_left") == "left"
        assert config.get_keymap("tree_navigation", "move_right") == "right"


class TestConfigProperties:
    """Test ConfigManager properties."""

    def test_config_path_property(self, mock_home_dir):
        """Test config_path property returns correct path."""
        config = ConfigManager()

        expected_path = mock_home_dir / ".h5forest" / "config.yaml"
        assert config.config_path == expected_path

    def test_config_property_returns_copy(self, mock_home_dir):
        """Test that config property returns a copy, not reference."""
        config = ConfigManager()

        config_dict = config.config
        config_dict["test"] = "modified"

        # Original should be unchanged
        assert "test" not in config.config


class TestConfigReload:
    """Test configuration reloading."""


class TestDeepMerge:
    """Test deep merge functionality."""

    def test_deep_merge_nested_dicts(self, mock_home_dir):
        """Test that nested dictionaries are merged correctly."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Override only one keymap in normal_mode
        custom_config = {
            "keymaps": {
                "normal_mode": {
                    "quit": "Q"  # Override this
                    # search, copy_path, etc. should use defaults
                }
            }
        }

        with open(config_path, "w") as f:
            yaml.dump(custom_config, f)

        config = ConfigManager()

        # Custom override
        assert config.get_keymap("normal_mode", "quit") == "Q"

        # Defaults preserved
        assert config.get_keymap("normal_mode", "copy_path") == "c"
        assert config.get_keymap("normal_mode", "expand_attributes") == "A"

    def test_deep_merge_preserves_other_modes(self, mock_home_dir):
        """Test that modifying one mode doesn't affect others."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Only modify normal_mode
        custom_config = {"keymaps": {"normal_mode": {"quit": "Q"}}}

        with open(config_path, "w") as f:
            yaml.dump(custom_config, f)

        config = ConfigManager()

        # Other modes should still have defaults
        assert config.get_keymap("tree_navigation", "move_up") == "up"
        assert config.get_keymap("jump_mode", "leader") == "g"
        assert config.get_keymap("dataset_mode", "leader") == "d"


class TestConfigVersion:
    """Test configuration version tracking and migration."""

    def test_default_config_has_version(self, mock_home_dir):
        """Test that default config includes version."""
        config = ConfigManager()

        assert "version" in config.config
        assert config.get("version") == __version__

    def test_new_config_file_has_version(self, mock_home_dir):
        """Test that newly created config file has version."""
        ConfigManager()

        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        with open(config_path, "r") as f:
            content = f.read()

        assert f'version: "{__version__}"' in content

    def test_old_config_without_version_gets_migrated(self, mock_home_dir):
        """Test that config without version gets migrated."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create old config without version
        old_config = {
            "configuration": {"vim_mode": False},
            "keymaps": {"normal_mode": {"quit": "x"}},
        }

        with open(config_path, "w") as f:
            yaml.dump(old_config, f)

        config = ConfigManager()

        # Version should be updated
        assert config.get("version") == __version__

        # User settings should be preserved
        assert config.get("configuration.vim_mode") is False
        assert config.get_keymap("normal_mode", "quit") == "x"

        # New defaults should be added
        assert config.get("configuration.always_chunk") is False
        assert config.get_keymap("normal_mode", "copy_path") == "c"

    def test_migration_preserves_user_settings(self, mock_home_dir):
        """Test that migration preserves all user customizations."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create old config with custom settings
        old_config = {
            "version": "0.9",  # Old version
            "configuration": {"vim_mode": False},
            "keymaps": {
                "normal_mode": {
                    "quit": "x",
                    "copy_path": "y",
                },
                "tree_navigation": {
                    "move_up": "w",
                    "move_down": "s",
                },
            },
        }

        with open(config_path, "w") as f:
            yaml.dump(old_config, f)

        config = ConfigManager()

        # All user settings preserved
        assert config.get("configuration.vim_mode") is False
        assert config.get_keymap("normal_mode", "quit") == "x"
        assert config.get_keymap("normal_mode", "copy_path") == "y"
        assert config.get_keymap("tree_navigation", "move_up") == "w"
        assert config.get_keymap("tree_navigation", "move_down") == "s"

        # New defaults added for missing keys
        assert config.get_keymap("normal_mode", "expand_attributes") == "A"
        assert config.get_keymap("tree_navigation", "move_left") == "left"

    def test_migration_updates_config_file(self, mock_home_dir):
        """Test that migration saves updated config to file."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create old config
        old_config = {
            "configuration": {"vim_mode": True},
        }

        with open(config_path, "w") as f:
            yaml.dump(old_config, f)

        ConfigManager()

        # Read the updated file
        with open(config_path, "r") as f:
            updated_config = yaml.safe_load(f)

        # File should have version now
        assert updated_config["version"] == __version__

        # File should have new defaults
        assert "always_chunk" in updated_config["configuration"]
        assert "keymaps" in updated_config

    def test_same_version_no_migration(self, mock_home_dir, capsys):
        """Test that same version doesn't trigger migration."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create config with current version
        current_config = {
            "version": __version__,
            "configuration": {"vim_mode": True, "always_chunk": False},
            "keymaps": {"normal_mode": {"quit": "q"}},
        }

        with open(config_path, "w") as f:
            yaml.dump(current_config, f)

        ConfigManager()

        # Should NOT have migrated
        captured = capsys.readouterr()
        assert "Migrating config" not in captured.out


class TestConfigErrorHandling:
    """Test configuration error handling and edge cases."""

    def test_general_exception_during_load(self, mock_home_dir, mocker):
        """Test handling of general exceptions during config load."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create config file with bad content that causes exception
        with open(config_path, "w") as f:
            f.write("invalid: yaml: content: ][")

        # Should emit a warning and fall back to defaults
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            config = ConfigManager()

            # Should have warning about failed config read
            assert len(w) > 0
            assert "Failed to read config" in str(w[0].message)

            # Config should use defaults
            assert config.get("configuration.vim_mode") is False

    def test_save_config_error_handling(self, mock_home_dir, mocker):
        """Test error handling when saving config fails."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create old config without version
        old_config = {"configuration": {"vim_mode": True}}

        with open(config_path, "w") as f:
            yaml.dump(old_config, f)

        # Mock the YAML dump method to raise an exception when writing
        from ruamel.yaml import YAML

        original_dump = YAML.dump

        def mock_dump(self, data, stream):
            # Written to a temporary file next to config.yaml
            if hasattr(stream, "name") and ".h5forest" in str(stream.name):
                raise PermissionError("Cannot write to file")
            return original_dump(self, data, stream)

        mocker.patch.object(YAML, "dump", mock_dump)

        # Should emit a warning about failed write
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            ConfigManager()

            # Should have warning about failed config write
            assert len(w) > 0
            assert any(
                "Cannot write to file" in str(warning.message) for warning in w
            )

    def test_invalid_version_type(self, mock_home_dir):
        """Test handling of invalid version type in config."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create config with non-string version
        invalid_config = {
            "version": 1.0,  # Number instead of string
            "configuration": {"vim_mode": True},
        }

        with open(config_path, "w") as f:
            yaml.dump(invalid_config, f)

        config = ConfigManager()

        # Should handle it gracefully - version will be compared as number
        # and likely trigger migration
        assert config.get("version") == __version__

    def test_missing_config_sections(self, mock_home_dir):
        """Test handling of config with completely missing sections."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create config with no sections at all
        empty_config = {}

        with open(config_path, "w") as f:
            yaml.dump(empty_config, f)

        config = ConfigManager()

        # Should merge with defaults
        assert config.get("configuration.vim_mode") is False
        assert config.get_keymap("normal_mode", "quit") == "q"

    def test_null_config_file(self, mock_home_dir):
        """Test handling of null/empty config file content."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create empty file
        config_path.touch()

        config = ConfigManager()

        # yaml.safe_load on empty file returns None, which we handle
        assert config.get("configuration.vim_mode") is False

    def test_config_with_extra_unknown_keys(self, mock_home_dir):
        """Test that unknown keys in config don't break anything."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create config with unknown keys
        config_with_extras = {
            "version": __version__,
            "configuration": {
                "vim_mode": True,
                "unknown_option": "value",
            },
            "unknown_section": {"key": "value"},
            "keymaps": {"normal_mode": {"quit": "q"}},
        }

        with open(config_path, "w") as f:
            yaml.dump(config_with_extras, f)

        config = ConfigManager()

        # Should load without errors
        assert config.get("configuration.vim_mode") is True
        # Unknown keys are preserved
        assert config.get("configuration.unknown_option") == "value"

    def test_obsolete_keymaps_are_dropped(self, mock_home_dir):
        """Keymap actions/modes h5forest no longer has are removed from the
        file, so they can't trigger vim_mode warnings on every start."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, "w") as f:
            yaml.dump(
                {
                    "version": __version__,
                    "configuration": {"vim_mode": True},
                    "keymaps": {
                        "window_mode": {"leader": "w", "focus_hist": "h"},
                        "old_mode": {"thing": "x"},
                        "normal_mode": "not a mapping",
                    },
                },
                f,
            )

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            ConfigManager()
        assert not any("vim_mode" in str(x.message) for x in w)

        with open(config_path) as f:
            saved = yaml.safe_load(f)
        assert "focus_hist" not in saved["keymaps"]["window_mode"]
        assert saved["keymaps"]["window_mode"]["leader"] == "w"
        assert "old_mode" not in saved["keymaps"]

    @pytest.mark.parametrize(
        "value, expected, warns",
        [
            (2.5, 2.5, False),
            (0, 0, False),
            (-1, 1.0, True),
            ("big", 1.0, True),
        ],
    )
    def test_large_dataset_gb(self, mock_home_dir, value, expected, warns):
        """A valid threshold is kept; a bad one falls back with a warning."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        with open(config_path, "w") as f:
            yaml.dump({"configuration": {"large_dataset_gb": value}}, f)

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            config = ConfigManager()

        assert config.large_dataset_gb() == expected
        assert any("large_dataset_gb" in str(x.message) for x in w) is warns

    @pytest.mark.parametrize(
        "value, expected", [(False, False), (True, True), ("yes", True)]
    )
    def test_histogram_terminal_outline(self, mock_home_dir, value, expected):
        """terminal_outline must be a real bool; anything else uses the
        default (true)."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        with open(config_path, "w") as f:
            yaml.dump(
                {"plotting": {"histogram": {"terminal_outline": value}}}, f
            )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            options = ConfigManager().get_plotting_options("histogram")
        assert options["terminal_outline"] is expected

    @pytest.mark.parametrize(
        "configured, expected",
        [
            ({}, {"text_scale": 2, "tight_layout": True}),
            (
                {"text_scale": 1.5, "tight_layout": False},
                {"text_scale": 1.5, "tight_layout": False},
            ),
            (
                {"text_scale": 0, "tight_layout": "no"},
                {"text_scale": 2, "tight_layout": True},
            ),
            ({"text_scale": True}, {"text_scale": 2, "tight_layout": True}),
        ],
    )
    def test_kitty_options(self, mock_home_dir, configured, expected):
        """Kitty image options are kept when valid, else the defaults."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        with open(config_path, "w") as f:
            yaml.dump({"plotting": {"kitty": configured}}, f)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            options = ConfigManager().get_plotting_options("kitty")
        assert options == expected

    @pytest.mark.parametrize(
        "value, expected",
        [
            (None, None),
            ("dark_background", "dark_background"),
            ("default", "default"),
            ("no_such_style", None),
            (["dark_background"], None),
        ],
    )
    def test_figure_style(self, mock_home_dir, value, expected):
        """Only a style sheet Matplotlib knows is passed on."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        with open(config_path, "w") as f:
            yaml.dump({"plotting": {"figure": {"style": value}}}, f)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            options = ConfigManager().get_plotting_options("figure")
        assert options["style"] == expected

    def test_non_mapping_keymaps_left_alone(self):
        """Pruning skips keymaps (or a mode) that are not mappings."""
        assert not ConfigManager._drop_obsolete_keymaps(
            {"keymaps": "oops"}, {"keymaps": {}}
        )
        assert not ConfigManager._drop_obsolete_keymaps(
            {"keymaps": {"normal_mode": "oops"}},
            {"keymaps": {"normal_mode": {"quit": "q"}}},
        )


def test_unquoted_digit_keymap_is_used(mock_home_dir, recwarn):
    """An unquoted digit (a YAML int) is the key, without a warning."""
    config_path = mock_home_dir / ".h5forest" / "config.yaml"
    config_path.write_text("keymaps:\n  normal_mode:\n    quit: 1\n")
    config = ConfigManager()
    assert config.get_keymap("normal_mode", "quit") == "1"
    assert not [w for w in recwarn if "quit" in str(w.message)]


def test_non_string_keymap_is_refused(mock_home_dir):
    """A keymap value that is not a string cannot be bound."""
    config = ConfigManager()
    config._config["keymaps"]["normal_mode"]["quit"] = ["q"]
    # Reported (like any error from a key action), not raised
    with patch("h5forest.h5_forest.H5Forest") as forest:
        assert config.get_keymap("normal_mode", "quit") is None
    assert "not a string" in forest.return_value.print.call_args[0][0]


class TestConfigReloadMethod:
    """Test the reload() method thoroughly."""


class TestConfigValidationEdgeCases:
    """Test configuration validation edge cases."""

    def test_validation_with_no_vim_conflicts(self, mock_home_dir):
        """Test that validation passes with no conflicts."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Config with vim mode and no conflicts
        config_data = {
            "version": __version__,
            "configuration": {"vim_mode": True},
            "keymaps": {
                "normal_mode": {"quit": "q", "copy_path": "c"},  # No conflicts
            },
        }

        with open(config_path, "w") as f:
            yaml.dump(config_data, f)

        # Should not emit any warnings
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            ConfigManager()

            # Should have no warnings about conflicts
            conflict_warnings = [
                warning
                for warning in w
                if "conflict" in str(warning.message).lower()
            ]
            assert len(conflict_warnings) == 0

    def test_validation_with_multiple_conflicts(self, mock_home_dir):
        """Test validation reports multiple conflicts."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Config with multiple vim key conflicts
        config_data = {
            "version": __version__,
            "configuration": {"vim_mode": True},
            "keymaps": {
                "normal_mode": {
                    "quit": "h",  # Conflict!
                    "copy_path": "j",  # Conflict!
                },
                "dataset_mode": {
                    "view_values": "k",  # Conflict!
                },
            },
        }

        with open(config_path, "w") as f:
            yaml.dump(config_data, f)

        # Should emit a warning
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            ConfigManager()

            # Should have warnings for all conflicts
            assert len(w) > 0
            warning_message = str(w[0].message)
            assert "normal_mode.quit = 'h'" in warning_message
            assert "normal_mode.copy_path = 'j'" in warning_message
            assert "dataset_mode.view_values = 'k'" in warning_message


class TestTranslateKeyLabel:
    """Tests for the translate_key_label function."""

    def test_control_keys(self):
        """Test control key translation."""
        from h5forest.bindings.utils import translate_key_label

        assert translate_key_label("c-c") == "Ctrl+C"
        assert translate_key_label("c-a") == "Ctrl+A"
        assert translate_key_label("c-z") == "Ctrl+Z"

    def test_alt_keys(self):
        """Test alt key translation."""
        from h5forest.bindings.utils import translate_key_label

        assert translate_key_label("a-x") == "Alt+X"
        assert translate_key_label("m-x") == "Alt+X"  # m- is also alt
        assert translate_key_label("a-p") == "Alt+P"

    def test_shift_keys(self):
        """Test shift key translation."""
        from h5forest.bindings.utils import translate_key_label

        assert translate_key_label("s-a") == "Shift+A"
        assert translate_key_label("s-x") == "Shift+X"

    def test_capitalize_fallback(self):
        """Test capitalize fallback for unknown keys."""
        from h5forest.bindings.utils import translate_key_label

        # Test fallback for keys not in the translation map
        assert translate_key_label("insert") == "Insert"
        assert translate_key_label("scrolllock") == "Scrolllock"


class TestConfigManagerEdgeCases:
    """Tests for ConfigManager edge cases."""

    def test_use_default_config(self, mock_home_dir):
        """Test loading default config without reading from disk."""
        from h5forest.config import ConfigManager

        # Force default config by passing use_default=True
        config = ConfigManager(use_default=True)

        # Should still have basic config structure
        assert config.get("configuration.vim_mode") is False
        assert config.get("configuration.always_chunk") is False

    def test_always_chunk_datasets_true(self, mock_home_dir):
        """Test always_chunk_datasets method when enabled."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        config_data = {
            "version": __version__,
            "configuration": {"vim_mode": False, "always_chunk": True},
            "keymaps": {},
        }

        with open(config_path, "w") as f:
            yaml.dump(config_data, f)

        config = ConfigManager()
        assert config.always_chunk_datasets() is True

    def test_always_chunk_datasets_false(self, mock_home_dir):
        """Test always_chunk_datasets method when disabled."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        config_data = {
            "version": __version__,
            "configuration": {"vim_mode": False, "always_chunk": False},
            "keymaps": {},
        }

        with open(config_path, "w") as f:
            yaml.dump(config_data, f)

        config = ConfigManager()
        assert config.always_chunk_datasets() is False

    def test_add_missing_keys_with_non_dict(self):
        """Test _add_missing_keys with non-dict inputs."""
        from h5forest.config import ConfigManager

        # Test with non-dict target (should return False, no change)
        result = ConfigManager._add_missing_keys("not a dict", {})
        assert result is False

        # Test with non-dict reference (should return False, no change)
        result = ConfigManager._add_missing_keys({}, "not a dict")
        assert result is False

    def test_to_plain_with_list(self):
        """Test _to_plain with list input."""
        from h5forest.config import ConfigManager

        # Test with list containing dicts
        test_list = [{"a": 1}, {"b": 2}, 3]
        result = ConfigManager._to_plain(test_list)
        assert result == [{"a": 1}, {"b": 2}, 3]

    def test_validate_config_with_non_dict_keymaps(self, mock_home_dir):
        """Test _validate_config when a keymap mode value is not a dict."""
        config_path = mock_home_dir / ".h5forest" / "config.yaml"
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Create config with non-dict keymaps and vim_mode enabled
        # (vim_mode must be True for _validate_config to actually run)
        config_data = {
            "version": __version__,
            "configuration": {"vim_mode": True},
            "keymaps": {
                "normal_mode": "not a dict",  # This will be skipped
                "tree_navigation": {"move_up": "up"},  # Valid
            },
        }

        with open(config_path, "w") as f:
            yaml.dump(config_data, f)

        # Should not raise, just skip the invalid keymap
        config = ConfigManager()
        # Valid keymap should still work
        assert config.get_keymap("tree_navigation", "move_up") == "up"


class TestConfigRegressions:
    """Regression tests for config loading edge cases."""

    def _write(self, home, text):
        path = home / ".h5forest" / "config.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def test_invalid_yaml_is_backed_up(self, mock_home_dir):
        """A config that fails to parse is kept as a .bak, not destroyed."""
        bad = "invalid: yaml: content: ]["
        path = self._write(mock_home_dir, bad)

        with warnings.catch_warnings(record=True):
            warnings.simplefilter("always")
            ConfigManager()

        assert path.with_suffix(".yaml.bak").read_text() == bad
        assert "keymaps" in path.read_text()

    def test_use_default_does_not_touch_disk(self, mock_home_dir):
        """use_default=True must not create a config file."""
        ConfigManager(use_default=True)
        assert not (mock_home_dir / ".h5forest" / "config.yaml").exists()

    def test_vim_conflict_reset_to_default(self, mock_home_dir):
        """A binding that clashes with vim keys really is ignored."""
        self._write(
            mock_home_dir,
            "configuration:\n  vim_mode: true\n"
            "keymaps:\n  normal_mode:\n    quit: j\n",
        )
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            config = ConfigManager()

        assert config.get_keymap("normal_mode", "quit") == "q"
        assert any("reset to their defaults" in str(x.message) for x in w)

    def test_blank_keymaps_fall_back_to_defaults(self, mock_home_dir):
        """Empty sections and blank entries use the default keys."""
        self._write(
            mock_home_dir,
            "keymaps:\n  normal_mode:\n    quit:\n  jump_mode:\n",
        )
        config = ConfigManager()

        assert config.get_keymap("normal_mode", "quit") == "q"
        assert config.get_keymap("jump_mode", "leader") == "g"


class TestConfigShapeRegressions:
    """Second review: valid YAML with the wrong shape, repeated failures."""

    def _write(self, home, text):
        path = home / ".h5forest" / "config.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    @pytest.mark.parametrize("text", ["just a string\n", "- a\n- list\n"])
    def test_top_level_not_a_mapping_falls_back(self, mock_home_dir, text):
        path = self._write(mock_home_dir, text)
        with warnings.catch_warnings(record=True):
            warnings.simplefilter("always")
            config = ConfigManager()
        assert config.get_keymap("normal_mode", "quit") == "q"
        assert path.with_suffix(".yaml.bak").read_text() == text

    def test_section_not_a_mapping_uses_defaults(self, mock_home_dir):
        self._write(
            mock_home_dir, "configuration:\n  vim_mode: true\nkeymaps: 5\n"
        )
        config = ConfigManager()
        assert config.get_keymap("normal_mode", "quit") == "q"

    def test_second_failure_keeps_first_backup(self, mock_home_dir):
        path = self._write(mock_home_dir, "first: [")
        with warnings.catch_warnings(record=True):
            warnings.simplefilter("always")
            ConfigManager()
            ConfigManager._instance = None
            ConfigManager._initialized = False
            path.write_text("second: [")
            ConfigManager()
        assert path.with_suffix(".yaml.bak").read_text() == "first: ["
        assert path.with_suffix(".yaml.bak.1").read_text() == "second: ["


@pytest.mark.parametrize("key", [10, ["q", "x"], "gg", "ctrl+q", "F1", ""])
def test_unbindable_keymap_falls_back_with_warning(mock_home_dir, key):
    """Keys prompt_toolkit cannot bind warn and use the default."""
    config_path = mock_home_dir / ".h5forest" / "config.yaml"
    config_path.write_text(
        yaml.dump({"keymaps": {"normal_mode": {"quit": key}}})
    )
    with pytest.warns(UserWarning, match="normal_mode.quit"):
        config = ConfigManager()
    assert config.get_keymap("normal_mode", "quit") == "q"


@pytest.mark.skipif(
    sys.platform == "win32", reason="chmod cannot make a directory read-only"
)
def test_read_only_home_uses_defaults(tmp_path):
    """A home the config cannot be created in warns, not crashes."""
    home = tmp_path / "home"
    home.mkdir()
    home.chmod(0o555)
    try:
        with (
            patch("h5forest.config.Path.home", return_value=home),
            pytest.warns(UserWarning, match="Cannot use config"),
        ):
            config = ConfigManager()
        assert config.get_keymap("normal_mode", "quit") == "q"
        assert not (home / ".h5forest").exists()
    finally:
        home.chmod(0o755)


@pytest.mark.parametrize(
    "section, option, value",
    [
        ("histogram", "bins", 10_001),
        ("density", "bins", 2_001),
        ("figure", "width", float("inf")),
        ("save", "dpi", float("nan")),
    ],
)
def test_values_the_plots_would_refuse(section, option, value):
    """Config values outside the plot limits are invalid at load."""
    assert not ConfigManager._is_plotting_value_valid(section, option, value)


@pytest.mark.skipif(
    sys.platform == "win32", reason="chmod cannot make a file unreadable"
)
def test_unreadable_config_is_left_alone(mock_home_dir):
    """A config that cannot be read is not replaced or moved."""
    config_path = mock_home_dir / ".h5forest" / "config.yaml"
    config_path.write_text("configuration:\n  vim_mode: true\n")
    config_path.chmod(0)
    try:
        with pytest.warns(UserWarning, match="Cannot use config"):
            config = ConfigManager()
    finally:
        config_path.chmod(0o644)
    assert config.get("configuration.vim_mode") is False
    assert config_path.read_text() == "configuration:\n  vim_mode: true\n"
    assert not list(config_path.parent.glob("*.bak*"))


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs FIFOs")
def test_config_that_is_not_a_regular_file_is_not_opened(mock_home_dir):
    """A FIFO at the config path would block start-up forever."""
    config_path = mock_home_dir / ".h5forest" / "config.yaml"
    config_path.unlink(missing_ok=True)
    os.mkfifo(config_path)
    with pytest.warns(UserWarning, match="not a regular file"):
        config = ConfigManager()
    assert config.get_keymap("normal_mode", "quit") == "q"


def test_newer_config_is_left_alone(mock_home_dir):
    """A config from a newer h5forest keeps its unknown keymaps on disk."""
    config_path = mock_home_dir / ".h5forest" / "config.yaml"
    text = (
        'version: "99.0.0"\n'
        "keymaps:\n  normal_mode:\n    quit: c-q\n    future_action: z\n"
    )
    config_path.write_text(text)
    # A real release: a build without git tags has no comparable version
    with patch("h5forest.config.__version__", "2.1.1"):
        config = ConfigManager()
    assert config_path.read_text() == text
    assert config.get_keymap("normal_mode", "quit") == "c-q"
