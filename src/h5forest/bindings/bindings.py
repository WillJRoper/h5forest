"""A module containing the keybindings for the basic UI.

This module contains the keybindings for the basic UI. These keybindings are
always active and are not dependent on any leader key. The functions in this
module should not be called directly, but are intended to be used by the main
application.
"""

from prompt_toolkit.filters import Condition
from prompt_toolkit.widgets import Label

from h5forest.bindings.dataset_funcs import (
    close_values,
    copy_snippet,
    export_values,
    mean,
    minimum_maximum,
    show_values,
    show_values_in_range,
    std,
    summary,
)
from h5forest.bindings.hist_funcs import (
    edit_bins,
    edit_hist,
    edit_hist_entry,
    exit_edit_hist,
    plot_hist,
    reset_hist,
    save_hist,
    select_data,
    select_weights,
    toggle_x_scale,
    toggle_y_scale,
)
from h5forest.bindings.jump_funcs import (
    goto_back,
    goto_bottom,
    goto_forward,
    goto_next,
    goto_parent,
    goto_top,
    jump_to_key,
    jump_to_mark,
    set_mark,
)
from h5forest.bindings.normal_funcs import (
    close_help,
    copy_key,
    dataset_leader_mode,
    dismiss_message,
    exit_app,
    exit_leader_mode,
    goto_leader_mode,
    hist_leader_mode,
    plotting_leader_mode,
    restore_tree_to_initial,
    show_help,
    window_leader_mode,
)
from h5forest.bindings.plot_funcs import (
    close_plot_view,
    edit_plot,
    edit_plot_entry,
    exit_edit_plot,
    plot_density,
    plot_scatter,
    plot_toggle_x_scale,
    plot_toggle_y_scale,
    reset_plot,
    save_scatter,
    select_x,
    select_y,
)
from h5forest.bindings.search_funcs import (
    accept_search_results,
    exit_search_mode,
    next_match,
    prev_match,
    search_leader_mode,
)
from h5forest.bindings.tree_funcs import (
    collapse_attributes,
    expand_attributes,
    expand_collapse_node,
    move_down,
    move_down_ten,
    move_left,
    move_right,
    move_up,
    move_up_ten,
)
from h5forest.bindings.utils import translate_key_label
from h5forest.bindings.window_funcs import (
    grow_bottom_panel,
    grow_right_panel,
    move_attr,
    move_hist,
    move_plot,
    move_tree,
    move_values,
    next_pane,
    prev_pane,
    reset_panel_sizes,
    shrink_bottom_panel,
    shrink_right_panel,
    toggle_info_row,
)
from h5forest.utils import DynamicLabelLayout


class H5KeyBindings:
    """A class holding and applying keybindings based on application state."""

    def __init__(self, app):
        """Initialize the keybindings."""

        # Attach the application instance
        self.app = app

        # Attach the config instance
        self.config = app.config

        # Is vim mode enabled? This just a friendly pointer to the config
        self.vim_mode_enabled = self.config.is_vim_mode_enabled()

        # ========== Define attributes to hold all the keys ==========

        # Normal mode keys
        self.dataset_leader_key = self.config.get_keymap(
            "dataset_mode",
            "leader",
        )
        self.goto_leader_key = self.config.get_keymap(
            "jump_mode",
            "leader",
        )
        self.hist_leader_key = self.config.get_keymap(
            "hist_mode",
            "leader",
        )
        self.plot_leader_key = self.config.get_keymap(
            "plot_mode",
            "leader",
        )
        self.window_leader_key = self.config.get_keymap(
            "window_mode",
            "leader",
        )
        self.search_leader_key = self.config.get_keymap(
            "search_mode",
            "leader",
        )
        self.restore_key = self.config.get_keymap(
            "normal_mode",
            "restore_tree",
        )
        self.next_match_key = self.config.get_keymap(
            "normal_mode",
            "next_match",
        )
        self.prev_match_key = self.config.get_keymap(
            "normal_mode",
            "prev_match",
        )
        self.copy_key_binding = self.config.get_keymap(
            "normal_mode",
            "copy_path",
        )
        self.quit_key = self.config.get_keymap(
            "normal_mode",
            "quit",
        )
        self.toggle_attrs_key = self.config.get_keymap(
            "normal_mode",
            "expand_attributes",
        )
        self.dismiss_message_key = self.config.get_keymap(
            "normal_mode",
            "dismiss_message",
        )
        self.set_mark_key = self.config.get_keymap(
            "normal_mode",
            "set_mark",
        )
        self.jump_mark_key = self.config.get_keymap(
            "normal_mode",
            "jump_mark",
        )
        self.help_key = self.config.get_keymap(
            "normal_mode",
            "help",
        )

        # Tree keys. "expand/collapse" is the legacy name for "expand"; both
        # are in every config (missing keys are filled in from defaults), so
        # the legacy one only wins if the user changed it and not "expand"
        self.expand_collapse_key = self.config.get_keymap(
            "tree_navigation",
            "expand",
        )
        legacy_expand_key = self.config.get_keymap(
            "tree_navigation",
            "expand/collapse",
        )
        if self.expand_collapse_key == self.config.get_default_keymap(
            "tree_navigation", "expand"
        ) and legacy_expand_key != self.config.get_default_keymap(
            "tree_navigation", "expand/collapse"
        ):
            self.expand_collapse_key = legacy_expand_key
        self.jump_up_key = self.config.get_keymap(
            "tree_navigation",
            "jump_up_10",
        )

        # Motion keys
        self.jump_down_key = self.config.get_keymap(
            "tree_navigation",
            "jump_down_10",
        )
        self.move_up_key = self.config.get_keymap(
            "tree_navigation",
            "move_up",
        )
        self.move_down_key = self.config.get_keymap(
            "tree_navigation",
            "move_down",
        )
        self.move_left_key = self.config.get_keymap(
            "tree_navigation",
            "move_left",
        )
        self.move_right_key = self.config.get_keymap(
            "tree_navigation",
            "move_right",
        )
        self.vim_move_up_key = "k"  # Fixed vim key
        self.vim_move_down_key = "j"  # Fixed vim key
        self.vim_move_left_key = "h"  # Fixed vim key
        self.vim_move_right_key = "l"  # Fixed vim key

        # Dataset mode keys
        self.view_values_key = self.config.get_keymap(
            "dataset_mode",
            "view_values",
        )
        self.view_range_key = self.config.get_keymap(
            "dataset_mode",
            "view_values_range",
        )
        self.close_values_key = self.config.get_keymap(
            "dataset_mode",
            "close_values",
        )
        self.min_max_key = self.config.get_keymap(
            "dataset_mode",
            "min_max",
        )
        self.mean_key = self.config.get_keymap(
            "dataset_mode",
            "mean",
        )
        self.std_key = self.config.get_keymap(
            "dataset_mode",
            "std_dev",
        )
        self.summary_key = self.config.get_keymap(
            "dataset_mode",
            "summary",
        )
        self.export_key = self.config.get_keymap(
            "dataset_mode",
            "export",
        )
        self.copy_snippet_key = self.config.get_keymap(
            "dataset_mode",
            "copy_snippet",
        )

        # Search mode keys
        self.accept_search_key = self.config.get_keymap(
            "search_mode",
            "accept_search",
        )
        self.cancel_search_key = self.config.get_keymap(
            "search_mode",
            "cancel_search",
        )
        self.exit_search_key = self.config.get_keymap(
            "search_mode",
            "exit_search",
        )

        # Window mode keys
        self.grow_width_key = self.config.get_keymap(
            "window_mode",
            "grow_width",
        )
        self.shrink_width_key = self.config.get_keymap(
            "window_mode",
            "shrink_width",
        )
        self.grow_height_key = self.config.get_keymap(
            "window_mode",
            "grow_height",
        )
        self.shrink_height_key = self.config.get_keymap(
            "window_mode",
            "shrink_height",
        )
        self.reset_sizes_key = self.config.get_keymap(
            "window_mode",
            "reset_sizes",
        )
        self.toggle_info_key = self.config.get_keymap(
            "window_mode",
            "toggle_info",
        )

        # Pane navigation keys (focus pane N, cycle through panes)
        self.pane_keys = [
            self.config.get_keymap("pane_navigation", action)
            for action in (
                "focus_tree",
                "focus_attributes",
                "focus_values",
                "focus_plot",
                "focus_hist",
            )
        ]
        self.next_pane_key = self.config.get_keymap(
            "pane_navigation",
            "next_pane",
        )
        self.prev_pane_key = self.config.get_keymap(
            "pane_navigation",
            "prev_pane",
        )

        # Go to mode keys
        self.top_key = self.config.get_keymap(
            "jump_mode",
            "top",
        )
        self.top_alt_key = self.config.get_keymap(
            "jump_mode",
            "top_alt",
        )
        self.bottom_key = self.config.get_keymap(
            "jump_mode",
            "bottom",
        )
        self.bottom_alt_key = self.config.get_keymap(
            "jump_mode",
            "bottom_alt",
        )
        self.parent_key = self.config.get_keymap(
            "jump_mode",
            "parent",
        )
        self.next_sibling_key = self.config.get_keymap(
            "jump_mode",
            "next_sibling",
        )
        self.jump_to_key_key = self.config.get_keymap(
            "jump_mode",
            "jump_to_key",
        )
        self.back_key = self.config.get_keymap(
            "jump_mode",
            "back",
        )
        self.forward_key = self.config.get_keymap(
            "jump_mode",
            "forward",
        )

        # Histogram mode keys
        self.edit_config_key = self.config.get_keymap(
            "hist_mode",
            "edit_config",
        )
        self.edit_entry_key = self.config.get_keymap(
            "hist_mode",
            "edit_entry",
        )
        self.select_data_key = self.config.get_keymap(
            "hist_mode",
            "select_data",
        )
        self.select_weights_key = self.config.get_keymap(
            "hist_mode",
            "select_weights",
        )
        self.edit_bins_key = self.config.get_keymap(
            "hist_mode",
            "edit_bins",
        )
        self.toggle_x_scale_key = self.config.get_keymap(
            "hist_mode",
            "toggle_x_scale",
        )
        self.toggle_y_scale_key = self.config.get_keymap(
            "hist_mode",
            "toggle_y_scale",
        )
        self.reset_hist_key = self.config.get_keymap(
            "hist_mode",
            "reset",
        )
        self.show_hist_key = self.config.get_keymap(
            "hist_mode",
            "show_hist",
        )
        self.save_hist_key = self.config.get_keymap(
            "hist_mode",
            "save_hist",
        )

        # Plot mode keys
        self.edit_plot_config_key = self.config.get_keymap(
            "plot_mode",
            "edit_config",
        )
        self.edit_plot_entry_key = self.config.get_keymap(
            "plot_mode",
            "edit_entry",
        )
        self.select_x_data_key = self.config.get_keymap(
            "plot_mode",
            "select_x",
        )
        self.select_y_data_key = self.config.get_keymap(
            "plot_mode",
            "select_y",
        )
        self.toggle_x_log_scale_key = self.config.get_keymap(
            "plot_mode",
            "toggle_x_scale",
        )
        self.toggle_y_log_scale_key = self.config.get_keymap(
            "plot_mode",
            "toggle_y_scale",
        )
        self.reset_plot_key = self.config.get_keymap(
            "plot_mode",
            "reset",
        )
        self.show_plot_key = self.config.get_keymap(
            "plot_mode",
            "show_plot",
        )
        self.save_plot_key = self.config.get_keymap(
            "plot_mode",
            "save_plot",
        )
        self.show_density_key = self.config.get_keymap(
            "plot_mode",
            "show_density",
        )

        # ====== Define attributes to hold all the different labels ======

        # Normal mode labels
        self.dataset_mode_label = Label(
            f"{translate_key_label(self.dataset_leader_key)} → Dataset Mode"
        )
        self.goto_mode_label = Label(
            f"{translate_key_label(self.goto_leader_key)} → Goto Mode"
        )
        self.hist_mode_label = Label(
            f"{translate_key_label(self.hist_leader_key)} → Histogram Mode"
        )
        self.plotting_mode_label = Label(
            f"{translate_key_label(self.plot_leader_key)} → Plotting Mode"
        )
        self.window_mode_label = Label(
            f"{translate_key_label(self.window_leader_key)} → Window Mode"
        )
        self.search_label = Label(
            f"{translate_key_label(self.search_leader_key)} → Search"
        )
        self.restore_tree_label = Label(
            f"{translate_key_label(self.restore_key)} → Restore Tree"
        )
        self.match_step_label = Label(
            f"{translate_key_label(self.next_match_key)}/"
            f"{translate_key_label(self.prev_match_key)} → Next/Prev Match"
        )
        self.copy_key_label = Label(
            f"{translate_key_label(self.copy_key_binding)} → Copy Key"
        )
        self.mark_label = Label(
            f"{translate_key_label(self.set_mark_key)}/"
            f"{translate_key_label(self.jump_mark_key)} → Set/Jump Mark"
        )
        self.exit_label = Label(f"{translate_key_label(self.quit_key)} → Exit")
        self.exit_mode_label = Label(
            f"{translate_key_label(self.quit_key)}/ESC → Exit Mode"
        )
        self.expand_attrs_label = Label(
            f"{translate_key_label(self.toggle_attrs_key)} → Expand Attributes"
        )
        self.dismiss_message_label = Label(
            f"{translate_key_label(self.dismiss_message_key)} → "
            "Dismiss Message"
        )
        self.shrink_attrs_label = Label(
            f"{translate_key_label(self.toggle_attrs_key)} → Shrink Attributes"
        )
        self.help_label = Label(f"{translate_key_label(self.help_key)} → Help")
        self.close_help_label = Label(
            f"{translate_key_label(self.help_key)}/"
            f"{translate_key_label(self.quit_key)}/ESC → Close Help"
        )

        self.close_plot_view_label = Label(
            f"{translate_key_label(self.quit_key)}/ESC → Close Plot"
        )

        # Shown while a y/n question is open
        self.prompt_answer_label = Label("y/n → Answer   ESC → Cancel")
        self.letter_answer_label = Label("a-z → Mark   ESC → Cancel")
        self.text_input_label = Label("Enter → Confirm   ESC → Cancel")

        # Tree labels
        self.expand_collapse_label = Label(
            f"{translate_key_label(self.expand_collapse_key)} → "
            "Open/Close Group"
        )
        self.move_ten_label = Label(
            f"{translate_key_label(self.jump_up_key)}/"
            f"{translate_key_label(self.jump_down_key)} → Up/Down 10"
        )

        # Dataset mode labels
        self.view_values_label = Label(
            f"{translate_key_label(self.view_values_key)} → Show Values"
        )
        self.view_range_label = Label(
            f"{translate_key_label(self.view_range_key)} "
            "→ Show Values In Range"
        )
        self.close_values_label = Label(
            f"{translate_key_label(self.close_values_key)} → Close Value View"
        )
        self.min_max_label = Label(
            f"{translate_key_label(self.min_max_key)} → Get Minima and Maxima"
        )
        self.mean_label = Label(
            f"{translate_key_label(self.mean_key)} → Get Mean"
        )
        self.std_label = Label(
            f"{translate_key_label(self.std_key)} → Get Standard Deviation"
        )
        self.summary_label = Label(
            f"{translate_key_label(self.summary_key)} → Get Summary"
        )
        self.export_label = Label(
            f"{translate_key_label(self.export_key)} → Export Values"
        )
        self.copy_snippet_label = Label(
            f"{translate_key_label(self.copy_snippet_key)} → Copy h5py Snippet"
        )

        # Search mode labels
        self.accept_search_label = Label(
            f"{translate_key_label(self.accept_search_key)} → Accept"
        )
        self.cancel_search_label = Label(
            f"{translate_key_label(self.exit_search_key)}/"
            f"{translate_key_label(self.cancel_search_key)} → Cancel"
        )

        # Pane labels (help page), one per numbered pane
        self.focus_tree_label = Label(
            f"{translate_key_label(self.pane_keys[0])} → Tree"
        )
        self.focus_attrs_label = Label(
            f"{translate_key_label(self.pane_keys[1])} → Attributes"
        )
        self.focus_values_label = Label(
            f"{translate_key_label(self.pane_keys[2])} → Values"
        )
        self.focus_plot_label = Label(
            f"{translate_key_label(self.pane_keys[3])} → Plot (opens it)"
        )
        self.focus_hist_label = Label(
            f"{translate_key_label(self.pane_keys[4])} → Histogram (opens it)"
        )
        self.cycle_panes_label = Label(
            f"{translate_key_label(self.next_pane_key)}/"
            f"{translate_key_label(self.prev_pane_key)} → Next/Previous Pane"
        )

        # Window mode labels
        self.resize_width_label = Label(
            f"{translate_key_label(self.grow_width_key)}/"
            f"{translate_key_label(self.shrink_width_key)} → Wider/Narrower"
        )
        self.resize_height_label = Label(
            f"{translate_key_label(self.grow_height_key)}/"
            f"{translate_key_label(self.shrink_height_key)} → Taller/Shorter"
        )
        self.reset_sizes_label = Label(
            f"{translate_key_label(self.reset_sizes_key)} → Reset Sizes"
        )
        self.toggle_info_label = Label(
            f"{translate_key_label(self.toggle_info_key)} → Hide/Show Info"
        )

        # Pane navigation label
        self.panes_label = Label(
            f"{translate_key_label(self.pane_keys[0])}-"
            f"{translate_key_label(self.pane_keys[-1])}/"
            f"{translate_key_label(self.next_pane_key)} → Panes"
        )

        # Go to mode labels
        self.goto_top_label = Label(
            f"{translate_key_label(self.top_alt_key)}/"
            f"{translate_key_label(self.top_key)} → Go to Top"
        )
        self.goto_bottom_label = Label(
            f"{translate_key_label(self.bottom_alt_key)}/"
            f"{translate_key_label(self.bottom_key)} → Go to Bottom"
        )
        self.goto_parent_label = Label(
            f"{translate_key_label(self.parent_key)} → Go to Parent"
        )
        self.goto_next_sibling_label = Label(
            f"{translate_key_label(self.next_sibling_key)} → "
            "Go to Next Sibling"
        )
        self.jump_to_key_label = Label(
            f"{translate_key_label(self.jump_to_key_key)} → Jump to Key"
        )
        self.goto_back_forward_label = Label(
            f"{translate_key_label(self.back_key)}/"
            f"{translate_key_label(self.forward_key)} → Back/Forward"
        )

        # Histogram mode labels
        self.edit_config_label = Label(
            f"{translate_key_label(self.edit_config_key)} → Edit Config"
        )
        self.exit_edit_label = Label(
            f"{translate_key_label(self.edit_config_key)} → Back to Tree"
        )
        self.edit_entry_label = Label(
            f"{translate_key_label(self.edit_entry_key)} → Edit Entry"
        )
        self.select_data_label = Label(
            f"{translate_key_label(self.select_data_key)} → Select Data"
        )
        self.select_weights_label = Label(
            f"{translate_key_label(self.select_weights_key)} → Select Weights"
        )
        self.edit_bins_label = Label(
            f"{translate_key_label(self.edit_bins_key)} → Edit Bins"
        )
        self.toggle_x_scale_label = Label(
            f"{translate_key_label(self.toggle_x_scale_key)} → Toggle x Scale"
        )
        self.toggle_y_scale_label = Label(
            f"{translate_key_label(self.toggle_y_scale_key)} → Toggle y Scale"
        )
        self.reset_hist_label = Label(
            f"{translate_key_label(self.reset_hist_key)} → Reset"
        )
        self.show_hist_label = Label(
            f"{translate_key_label(self.show_hist_key)} → Show Histogram"
        )
        self.save_hist_label = Label(
            f"{translate_key_label(self.save_hist_key)} → Save Histogram"
        )

        # Plot mode labels
        self.edit_plot_config_label = Label(
            f"{translate_key_label(self.edit_plot_config_key)} → Edit Config"
        )
        self.exit_plot_edit_label = Label(
            f"{translate_key_label(self.edit_plot_config_key)} → Back to Tree"
        )
        self.edit_plot_entry_label = Label(
            f"{translate_key_label(self.edit_plot_entry_key)} → Edit Entry"
        )
        self.select_x_data_label = Label(
            f"{translate_key_label(self.select_x_data_key)} → Select x-axis"
        )
        self.select_y_data_label = Label(
            f"{translate_key_label(self.select_y_data_key)} → Select y-axis"
        )
        self.toggle_x_log_scale_label = Label(
            f"{translate_key_label(self.toggle_x_log_scale_key)} → "
            "Toggle x Scale"
        )
        self.toggle_y_log_scale_label = Label(
            f"{translate_key_label(self.toggle_y_log_scale_key)} → "
            "Toggle y Scale"
        )
        self.reset_plot_label = Label(
            f"{translate_key_label(self.reset_plot_key)} → Reset"
        )
        self.show_plot_label = Label(
            f"{translate_key_label(self.show_plot_key)} → Show Plot"
        )
        self.save_plot_label = Label(
            f"{translate_key_label(self.save_plot_key)} → Save Plot"
        )
        self.show_density_label = Label(
            f"{translate_key_label(self.show_density_key)} → Show Density"
        )

        # ========== Define all the filters we will need ==========

        # Normal mode filters
        self.filter_normal_mode = lambda: app.flag_normal_mode
        self.filter_leader_mode = lambda: (
            not app.flag_normal_mode
            and not app.flag_search_mode
            and not app.app.layout.has_focus(app.mini_buffer_content)
        )
        # An accepted search's filtered view is shown
        self.filter_search_results = lambda: (
            app.flag_normal_mode and app.tree.original_tree_text is not None
        )
        # Motion keys must not fire while the user is typing text, otherwise
        # vim keys (h/j/k/l) can never be entered into a prompt
        self.filter_not_searching = lambda: (
            not (
                app.flag_search_mode
                or app.app.layout.has_focus(app.mini_buffer_content)
            )
        )
        # Help opens from any mode, but not while typing or answering a
        # prompt, or over the help page / plot view
        self.filter_help_available = lambda: (
            self.filter_not_searching()
            and not app.flag_in_prompt
            and not app.flag_help_visible
            and not app.flag_plot_view_visible
        )
        self.filter_tree_focus = lambda: app.tree_has_focus
        self.filter_cursor_on_dataset = lambda: (
            app.tree.get_current_node(app.current_row).is_dataset
        )
        self.filter_expanded_attrs = lambda: (
            app.flag_expanded_attrs and self.filter_tree_focus()
        )
        self.filter_not_expanded_attrs = lambda: (
            not app.flag_expanded_attrs and self.filter_tree_focus()
        )
        self.filter_dataset_mode = lambda: app.flag_dataset_mode
        # A message is on screen and the user is not typing into a prompt
        self.filter_message_shown = lambda: (
            len(app.mini_buffer_content.text) > 0
            and not app.app.layout.has_focus(app.mini_buffer_content)
            and not app.flag_in_prompt
            and not app._flag_search_mode
        )
        self.filter_dataset_values_shown = lambda: (
            app.flag_dataset_mode and app.dataset_values_has_content
        )
        self.filter_search_mode = lambda: app.flag_search_mode
        self.filter_window_mode = lambda: app.flag_window_mode
        self.filter_jump_mode = lambda: app.flag_jump_mode
        self.filter_hist_mode = lambda: app.flag_hist_mode
        self.filter_hist_mode_tree_focused = lambda: (
            app.flag_hist_mode and self.filter_tree_focus()
        )
        # Enter (by default) both selects histogram data and expands groups:
        # in histogram mode it selects datasets and still opens groups
        self.filter_hist_select_data = lambda: (
            self.filter_hist_mode_tree_focused()
            and self.filter_cursor_on_dataset()
        )
        self.filter_expand_node = lambda: (
            self.filter_tree_focus()
            and not (
                self.select_data_key == self.expand_collapse_key
                and self.filter_hist_select_data()
            )
        )
        self.filter_hist_mode_hist_focused = lambda: (
            app.flag_hist_mode and app.histogram_config_has_focus
        )
        self.filter_have_hist_data = lambda: (
            app.flag_hist_mode and app.histogram_plotter.data_assigned
        )
        self.filter_plot_mode = lambda: app.flag_plotting_mode
        self.filter_plot_mode_tree_focused = lambda: (
            app.flag_plotting_mode and self.filter_tree_focus()
        )
        self.filter_plot_mode_plot_focused = lambda: (
            app.flag_plotting_mode and app.plot_config_has_focus
        )
        self.filter_have_plot_data = lambda: (
            app.flag_plotting_mode and app.scatter_plotter.data_assigned
        )

    def bind_function(self, key, function, filter_lambda):
        """Bind a function to a key with a filter condition.

        Args:
            key (str): The key to bind the function to.
            function (callable): The function to bind.
            filter_lambda (callable): A lambda function that returns a boolean
                indicating whether the binding should be active.
        """
        # While a y/n question is open only its own keys (y/n/Esc) work, so
        # e.g. "q" cannot leave the question half answered. Likewise only
        # the close keys work while the help page is open
        self.app.kb.add(
            key,
            filter=Condition(
                lambda: (
                    not self.app.flag_in_prompt
                    and not self.app.flag_help_visible
                    and not self.app.flag_plot_view_visible
                    and filter_lambda()
                )
            ),
        )(function)

    def _init_normal_mode_bindings(self):
        """Initialise normal mode keybindings."""
        # Bind mode leader keys
        self.bind_function(
            self.goto_leader_key,
            goto_leader_mode,
            self.filter_normal_mode,
        )
        self.bind_function(
            self.dataset_leader_key,
            dataset_leader_mode,
            self.filter_normal_mode,
        )
        self.bind_function(
            self.window_leader_key,
            window_leader_mode,
            self.filter_normal_mode,
        )
        self.bind_function(
            self.hist_leader_key,
            hist_leader_mode,
            self.filter_normal_mode,
        )
        self.bind_function(
            self.plot_leader_key,
            plotting_leader_mode,
            self.filter_normal_mode,
        )

        # Bind the search leader key but only if tree has focus
        self.bind_function(
            self.search_leader_key,
            search_leader_mode,
            self.filter_normal_mode,
        )

        # Bind the tree restoration key
        self.bind_function(
            self.restore_key,
            restore_tree_to_initial,
            self.filter_normal_mode,
        )

        # Bind stepping between the matches of an accepted search
        self.bind_function(
            self.next_match_key,
            next_match,
            self.filter_search_results,
        )
        self.bind_function(
            self.prev_match_key,
            prev_match,
            self.filter_search_results,
        )

        # Bind the copy key
        self.bind_function(
            self.copy_key_binding,
            copy_key,
            self.filter_normal_mode,
        )

        # Bind setting and jumping to marks
        self.bind_function(
            self.set_mark_key,
            set_mark,
            self.filter_normal_mode,
        )
        self.bind_function(
            self.jump_mark_key,
            jump_to_mark,
            self.filter_normal_mode,
        )

        # Binding the quitting machinery
        self.bind_function(
            self.quit_key,
            exit_app,
            self.filter_normal_mode,
        )

        # Bind exiting a leader mode (Esc too). Not while typing: search and
        # prompts handle their own Esc and must accept q as text
        self.bind_function(
            self.quit_key,
            exit_leader_mode,
            self.filter_leader_mode,
        )
        self.bind_function(
            "escape",
            exit_leader_mode,
            self.filter_leader_mode,
        )

        # Bind dismissing the message box (in a leader mode Esc leaves the
        # mode first)
        self.bind_function(
            self.dismiss_message_key,
            dismiss_message,
            lambda: (
                self.filter_message_shown()
                and not (
                    self.dismiss_message_key == "escape"
                    and self.filter_leader_mode()
                )
            ),
        )

        # Bind opening the help page, and closing it again (these bypass
        # bind_function, which blocks every key while help is open)
        self.bind_function(
            self.help_key, show_help, self.filter_help_available
        )
        help_open = Condition(lambda: self.app.flag_help_visible)
        for key in (self.help_key, self.quit_key, "escape"):
            self.app.kb.add(key, filter=help_open)(close_help)

        # Likewise only these keys close the terminal plot view
        plot_open = Condition(lambda: self.app.flag_plot_view_visible)
        for key in (self.quit_key, "escape"):
            self.app.kb.add(key, filter=plot_open)(close_plot_view)

    def _init_motion_bindings(self):
        """Initialise motion keybindings."""
        # Bind vim motions if vim mode is enabled (these work everywhere
        # regardless of focus but need to ignore when typing is done in search)
        if self.vim_mode_enabled:
            self.bind_function(
                self.vim_move_left_key,
                move_left,
                self.filter_not_searching,
            )
            self.bind_function(
                self.vim_move_down_key,
                move_down,
                self.filter_not_searching,
            )
            self.bind_function(
                self.vim_move_up_key,
                move_up,
                self.filter_not_searching,
            )
            self.bind_function(
                self.vim_move_right_key,
                move_right,
                self.filter_not_searching,
            )

        # The user can also add their own movement keys via the config but
        # we only need to bind these if they are not up/down/left/right or
        # the vim keys (assuming vim mode is enabled)
        if self.move_up_key != "up" and not (
            self.vim_mode_enabled and self.move_up_key == self.vim_move_up_key
        ):
            self.bind_function(
                self.move_up_key,
                move_up,
                self.filter_not_searching,
            )
        if self.move_down_key != "down" and not (
            self.vim_mode_enabled
            and self.move_down_key == self.vim_move_down_key
        ):
            self.bind_function(
                self.move_down_key,
                move_down,
                self.filter_not_searching,
            )
        if self.move_left_key != "left" and not (
            self.vim_mode_enabled
            and self.move_left_key == self.vim_move_left_key
        ):
            self.bind_function(
                self.move_left_key,
                move_left,
                self.filter_not_searching,
            )
        if self.move_right_key != "right" and not (
            self.vim_mode_enabled
            and self.move_right_key == self.vim_move_right_key
        ):
            self.bind_function(
                self.move_right_key,
                move_right,
                self.filter_not_searching,
            )

    def _init_tree_bindings(self):
        """Initialise tree navigation keybindings."""
        # Bind expand/collapse attributes key
        self.bind_function(
            self.expand_collapse_key,
            expand_collapse_node,
            self.filter_expand_node,
        )

        # Bind jump keys
        self.bind_function(
            self.jump_up_key,
            move_up_ten,
            self.filter_tree_focus,
        )
        self.bind_function(
            self.jump_down_key,
            move_down_ten,
            self.filter_tree_focus,
        )

        # Binding the expand/collapse attributes keys
        self.bind_function(
            self.toggle_attrs_key,
            expand_attributes,
            self.filter_not_expanded_attrs,
        )
        self.bind_function(
            self.toggle_attrs_key,
            collapse_attributes,
            self.filter_expanded_attrs,
        )

    def _init_dataset_bindings(self):
        """Initialize dataset mode keybindings."""
        # Bind dataset mode keys
        self.bind_function(
            self.view_values_key,
            show_values,
            self.filter_dataset_mode,
        )
        self.bind_function(
            self.view_range_key,
            show_values_in_range,
            self.filter_dataset_mode,
        )
        self.bind_function(
            self.close_values_key,
            close_values,
            self.filter_dataset_values_shown,
        )
        self.bind_function(
            self.min_max_key,
            minimum_maximum,
            self.filter_dataset_mode,
        )
        self.bind_function(
            self.mean_key,
            mean,
            self.filter_dataset_mode,
        )
        self.bind_function(
            self.std_key,
            std,
            self.filter_dataset_mode,
        )
        self.bind_function(
            self.summary_key,
            summary,
            self.filter_dataset_mode,
        )
        self.bind_function(
            self.export_key,
            export_values,
            self.filter_dataset_mode,
        )
        self.bind_function(
            self.copy_snippet_key,
            copy_snippet,
            self.filter_dataset_mode,
        )

    def _init_search_bindings(self):
        """Initialize search mode keybindings."""
        # Bind search mode keys
        self.bind_function(
            self.accept_search_key,
            accept_search_results,
            self.filter_search_mode,
        )
        self.bind_function(
            self.cancel_search_key,
            exit_search_mode,
            self.filter_search_mode,
        )
        self.bind_function(
            self.exit_search_key,
            exit_search_mode,
            self.filter_search_mode,
        )

    def _init_window_bindings(self):
        """Initialize window mode keybindings."""
        # Bind window mode resize keys (these keep window mode active)
        for key, func in (
            (self.grow_width_key, grow_right_panel),
            (self.shrink_width_key, shrink_right_panel),
            (self.grow_height_key, grow_bottom_panel),
            (self.shrink_height_key, shrink_bottom_panel),
            (self.reset_sizes_key, reset_panel_sizes),
            (self.toggle_info_key, toggle_info_row),
        ):
            self.bind_function(key, func, self.filter_window_mode)

    def _init_pane_bindings(self):
        """Initialize the pane navigation keybindings (active in any mode)."""
        # 4/5 open the plot/histogram panes even when they are closed
        for key, func in zip(
            self.pane_keys,
            (move_tree, move_attr, move_values, move_plot, move_hist),
        ):
            self.bind_function(key, func, self.filter_not_searching)
        self.bind_function(
            self.next_pane_key,
            next_pane,
            self.filter_not_searching,
        )
        self.bind_function(
            self.prev_pane_key,
            prev_pane,
            self.filter_not_searching,
        )

    def _init_jump_bindings(self):
        """Initialize jump mode keybindings."""
        # Bind jump mode keys
        self.bind_function(
            self.top_key,
            goto_top,
            self.filter_jump_mode,
        )
        self.bind_function(
            self.top_alt_key,
            goto_top,
            self.filter_jump_mode,
        )
        self.bind_function(
            self.bottom_key,
            goto_bottom,
            self.filter_jump_mode,
        )
        self.bind_function(
            self.bottom_alt_key,
            goto_bottom,
            self.filter_jump_mode,
        )
        self.bind_function(
            self.parent_key,
            goto_parent,
            self.filter_jump_mode,
        )
        self.bind_function(
            self.next_sibling_key,
            goto_next,
            self.filter_jump_mode,
        )
        self.bind_function(
            self.jump_to_key_key,
            jump_to_key,
            self.filter_jump_mode,
        )
        self.bind_function(
            self.back_key,
            goto_back,
            self.filter_jump_mode,
        )
        self.bind_function(
            self.forward_key,
            goto_forward,
            self.filter_jump_mode,
        )

    def _init_histogram_bindings(self):
        """Initialize histogram mode keybindings."""
        # Bind histogram mode keys
        self.bind_function(
            self.edit_config_key,
            edit_hist,
            self.filter_hist_mode_tree_focused,
        )
        self.bind_function(
            self.edit_entry_key,
            edit_hist_entry,
            self.filter_hist_mode_hist_focused,
        )
        self.bind_function(
            self.select_data_key,
            select_data,
            self.filter_hist_select_data,
        )
        self.bind_function(
            self.select_weights_key,
            select_weights,
            self.filter_hist_mode_tree_focused,
        )
        self.bind_function(
            self.edit_bins_key,
            edit_bins,
            self.filter_hist_mode,
        )
        self.bind_function(
            self.toggle_x_scale_key,
            toggle_x_scale,
            self.filter_hist_mode,
        )
        self.bind_function(
            self.toggle_y_scale_key,
            toggle_y_scale,
            self.filter_hist_mode,
        )
        self.bind_function(
            self.reset_hist_key,
            reset_hist,
            self.filter_hist_mode,
        )
        self.bind_function(
            self.show_hist_key,
            plot_hist,
            self.filter_have_hist_data,
        )
        self.bind_function(
            self.save_hist_key,
            save_hist,
            self.filter_have_hist_data,
        )
        self.bind_function(
            self.edit_config_key,
            exit_edit_hist,
            self.filter_hist_mode_hist_focused,
        )

    def _init_plot_bindings(self):
        """Initialize plot mode keybindings."""
        # Bind plot mode keys
        self.bind_function(
            self.edit_plot_config_key,
            edit_plot,
            self.filter_plot_mode_tree_focused,
        )
        self.bind_function(
            self.edit_plot_entry_key,
            edit_plot_entry,
            self.filter_plot_mode_plot_focused,
        )
        self.bind_function(
            self.select_x_data_key,
            select_x,
            self.filter_plot_mode_tree_focused,
        )
        self.bind_function(
            self.select_y_data_key,
            select_y,
            self.filter_plot_mode_tree_focused,
        )
        self.bind_function(
            self.toggle_x_log_scale_key,
            plot_toggle_x_scale,
            self.filter_plot_mode,
        )
        self.bind_function(
            self.toggle_y_log_scale_key,
            plot_toggle_y_scale,
            self.filter_plot_mode,
        )
        self.bind_function(
            self.reset_plot_key,
            reset_plot,
            self.filter_plot_mode,
        )
        self.bind_function(
            self.show_plot_key,
            plot_scatter,
            self.filter_have_plot_data,
        )
        self.bind_function(
            self.save_plot_key,
            save_scatter,
            self.filter_have_plot_data,
        )
        self.bind_function(
            self.show_density_key,
            plot_density,
            self.filter_have_plot_data,
        )
        self.bind_function(
            self.edit_plot_config_key,
            exit_edit_plot,
            self.filter_plot_mode_plot_focused,
        )

    def _init_bindings(self):
        """Initialize all keybindings."""
        self._init_normal_mode_bindings()
        self._init_motion_bindings()
        self._init_tree_bindings()
        self._init_dataset_bindings()
        self._init_search_bindings()
        self._init_window_bindings()
        self._init_pane_bindings()
        self._init_jump_bindings()
        self._init_histogram_bindings()
        self._init_plot_bindings()

    def get_current_hotkeys(self):
        """Get the current hotkeys based on application state."""
        # While a y/n question is open only its answers apply
        if self.app.flag_in_prompt:
            if self.app._flag_letter_prompt:
                return DynamicLabelLayout([self.letter_answer_label])
            return DynamicLabelLayout([self.prompt_answer_label])

        # While the help page is open only its close keys apply
        if self.app.flag_help_visible:
            return DynamicLabelLayout([self.close_help_label])
        if self.app.flag_plot_view_visible:
            return DynamicLabelLayout([self.close_plot_view_label])

        # While text is typed into the input line only Enter/Esc act
        if self.app.app.layout.has_focus(self.app.mini_buffer_content):
            return DynamicLabelLayout([self.text_input_label])

        # Initialise a list in which we will store the hotkey labels to show
        # Note that order matters here as it defines the order in which the
        # hotkeys are shown in the UI
        hotkeys = []

        # Opening and closing nodes if tree has focus
        if self.filter_tree_focus():
            hotkeys.append(self.expand_collapse_label)

        # Show mode leaders in normal mode
        if self.filter_normal_mode():
            hotkeys.append(self.goto_mode_label)
            hotkeys.append(self.dataset_mode_label)
            hotkeys.append(self.window_mode_label)
            hotkeys.append(self.hist_mode_label)
            hotkeys.append(self.plotting_mode_label)
            hotkeys.append(self.panes_label)

        # If tree has focus, show jump 10 keys
        if self.filter_tree_focus():
            hotkeys.append(self.move_ten_label)

        # Show the search key if in normal mode
        if self.filter_normal_mode():
            hotkeys.append(self.search_label)

        # Show the tree restoration key if in normal mode
        if self.filter_normal_mode():
            hotkeys.append(self.restore_tree_label)

        # Show stepping between matches while search results are shown
        if self.filter_search_results():
            hotkeys.append(self.match_step_label)

        # Show the copy key if in normal mode
        if self.filter_normal_mode():
            hotkeys.append(self.copy_key_label)
            hotkeys.append(self.mark_label)

        # Show the expand/shrink attributes key if in normal mode and tree
        # has focus
        if self.filter_not_expanded_attrs():
            hotkeys.append(self.expand_attrs_label)
        elif self.filter_expanded_attrs():
            hotkeys.append(self.shrink_attrs_label)

        # Show the dataset mode keys if in dataset mode
        if self.filter_dataset_mode():
            hotkeys.append(self.view_values_label)
            hotkeys.append(self.view_range_label)
            if self.filter_dataset_values_shown():
                hotkeys.append(self.close_values_label)
            hotkeys.append(self.min_max_label)
            hotkeys.append(self.mean_label)
            hotkeys.append(self.std_label)
            hotkeys.append(self.summary_label)
            hotkeys.append(self.export_label)
            hotkeys.append(self.copy_snippet_label)

        # Show the search mode keys if in search mode
        if self.filter_search_mode():
            hotkeys.append(self.accept_search_label)

        # Show the window mode keys if in window mode
        if self.filter_window_mode():
            hotkeys.append(self.resize_width_label)
            hotkeys.append(self.resize_height_label)
            hotkeys.append(self.reset_sizes_label)
            hotkeys.append(self.toggle_info_label)

        # Show the jump mode keys if in jump mode
        if self.filter_jump_mode():
            hotkeys.append(self.goto_top_label)
            hotkeys.append(self.goto_bottom_label)
            hotkeys.append(self.goto_parent_label)
            hotkeys.append(self.goto_next_sibling_label)
            hotkeys.append(self.jump_to_key_label)
            hotkeys.append(self.goto_back_forward_label)

        # Show the histogram mode keys if in histogram mode
        if self.filter_hist_mode():
            if self.filter_hist_mode_tree_focused():
                hotkeys.append(self.edit_config_label)
                hotkeys.append(self.select_data_label)
                hotkeys.append(self.select_weights_label)
            if self.filter_hist_mode_hist_focused():
                hotkeys.append(self.edit_entry_label)
                hotkeys.append(self.exit_edit_label)
            hotkeys.append(self.edit_bins_label)
            hotkeys.append(self.toggle_x_scale_label)
            hotkeys.append(self.toggle_y_scale_label)
            hotkeys.append(self.reset_hist_label)
            if self.filter_have_hist_data():
                hotkeys.append(self.show_hist_label)
                hotkeys.append(self.save_hist_label)

        # Show the plot mode keys if in plot mode
        if self.filter_plot_mode():
            if self.filter_plot_mode_tree_focused():
                hotkeys.append(self.edit_plot_config_label)
                hotkeys.append(self.select_x_data_label)
                hotkeys.append(self.select_y_data_label)
            if self.filter_plot_mode_plot_focused():
                hotkeys.append(self.edit_plot_entry_label)
                hotkeys.append(self.exit_plot_edit_label)
            hotkeys.append(self.toggle_x_log_scale_label)
            hotkeys.append(self.toggle_y_log_scale_label)
            hotkeys.append(self.reset_plot_label)
            if self.filter_have_plot_data():
                hotkeys.append(self.show_plot_label)
                hotkeys.append(self.save_plot_label)
                hotkeys.append(self.show_density_label)

        # Show how to close the message box while a message is visible
        if self.filter_message_shown():
            hotkeys.append(self.dismiss_message_label)

        # We have special text for cancelling/exiting search mode (help is
        # unavailable while typing)
        if self.filter_search_mode():
            hotkeys.append(self.cancel_search_label)
            return DynamicLabelLayout(hotkeys, pinned=1)

        # Help works in every other mode, then quit or leave the mode
        hotkeys.append(self.help_label)
        if self.filter_normal_mode():
            hotkeys.append(self.exit_label)
        else:
            hotkeys.append(self.exit_mode_label)

        # Keep help and the way out visible when the panel is capped on a
        # short terminal
        return DynamicLabelLayout(hotkeys, pinned=2)

    def get_help_text(self):
        """Return the help page text: every mode's (live) key bindings."""
        k = translate_key_label
        move = (
            f"{k(self.move_up_key)}/{k(self.move_down_key)}/"
            f"{k(self.move_left_key)}/{k(self.move_right_key)} → Move"
        )
        if self.vim_mode_enabled:
            move += " (or k/j/h/l)"
        sections = {
            "Normal": [
                self.goto_mode_label,
                self.dataset_mode_label,
                self.window_mode_label,
                self.hist_mode_label,
                self.plotting_mode_label,
                self.search_label,
                self.restore_tree_label,
                self.match_step_label,
                self.copy_key_label,
                self.mark_label,
                self.panes_label,
                self.expand_attrs_label,
                self.dismiss_message_label,
                self.help_label,
                self.exit_label,
            ],
            "Tree navigation": [
                move,
                self.expand_collapse_label,
                self.move_ten_label,
            ],
            "Goto": [
                self.goto_top_label,
                self.goto_bottom_label,
                self.goto_parent_label,
                self.goto_next_sibling_label,
                self.jump_to_key_label,
                self.goto_back_forward_label,
            ],
            "Dataset": [
                self.view_values_label,
                self.view_range_label,
                self.close_values_label,
                self.min_max_label,
                self.mean_label,
                self.std_label,
                self.summary_label,
                self.export_label,
                self.copy_snippet_label,
            ],
            "Panes": [
                self.focus_tree_label,
                self.focus_attrs_label,
                self.focus_values_label,
                self.focus_plot_label,
                self.focus_hist_label,
                self.cycle_panes_label,
            ],
            "Window": [
                self.resize_width_label,
                self.resize_height_label,
                self.reset_sizes_label,
                self.toggle_info_label,
            ],
            "Plot": [
                self.edit_plot_config_label,
                self.edit_plot_entry_label,
                self.select_x_data_label,
                self.select_y_data_label,
                self.toggle_x_log_scale_label,
                self.toggle_y_log_scale_label,
                self.reset_plot_label,
                self.show_plot_label,
                self.save_plot_label,
                self.show_density_label,
            ],
            "Histogram": [
                self.edit_config_label,
                self.edit_entry_label,
                self.select_data_label,
                self.select_weights_label,
                self.edit_bins_label,
                self.toggle_x_scale_label,
                self.toggle_y_scale_label,
                self.reset_hist_label,
                self.show_hist_label,
                self.save_hist_label,
            ],
            "Search": [self.accept_search_label, self.cancel_search_label],
        }
        exit_mode = self.exit_mode_label.text
        lines = []
        for mode, entries in sections.items():
            if mode not in ("Normal", "Tree navigation", "Search"):
                entries = entries + [exit_mode]
            lines.append(mode)
            lines += [f"  {getattr(e, 'text', e)}" for e in entries]
            lines.append("")
        return "\n".join(lines).rstrip()

    def get_mode_title(self):
        """Get the current mode title based on application state."""
        # Get the application instance for clarity
        app = self.app

        # Determine the current mode and return the appropriate title (the
        # help page and plot view take over the screen, whatever the mode)
        if app.flag_plot_view_visible:
            return "Plot View"
        elif app.flag_help_visible:
            return "Help"
        elif app.flag_normal_mode:
            return "Normal Mode"
        elif app.flag_jump_mode:
            return "Goto Mode"
        elif app.flag_dataset_mode:
            return "Dataset Mode"
        elif app.flag_window_mode:
            return "Window Mode"
        elif app.flag_plotting_mode:
            return "Plotting Mode"
        elif app.flag_hist_mode:
            return "Histogram Mode"
        elif app.flag_search_mode:
            return "Search Mode"
        else:
            return "Unknown Mode"
