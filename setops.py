import locale
import os

import sublime
import sublime_plugin


ACTIVE_VIEW_HISTORY = {}

OPERATIONS = [
    ("intersection", "Intersection"),
    ("union", "Union"),
    ("diff", "Difference A 、 B"),
]


class LineSource:
    def __init__(self, kind, identifier, display_name, lines):
        self.kind = kind
        self.identifier = identifier
        self.display_name = display_name
        self.lines = lines


def is_supported_view(view):
    return bool(
        view
        and not view.settings().get("is_widget")
        and not view.settings().get("setops_result_view")
    )


def collect_candidate_views(window):
    return [view for view in window.views() if is_supported_view(view)]


def path_key(path):
    return os.path.normcase(os.path.realpath(path))


def format_view_name(view):
    file_name = view.file_name()
    if file_name:
        return os.path.basename(file_name)

    explicit_name = view.name()
    if explicit_name:
        return explicit_name

    return "Untitled"


def normalize_lines(text):
    lines = []
    seen = set()

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line in seen:
            continue
        seen.add(line)
        lines.append(line)

    return lines


def build_source_from_view(view):
    return LineSource(
        "view",
        view.id(),
        format_view_name(view),
        normalize_lines(view.substr(sublime.Region(0, view.size()))),
    )


def decode_file_bytes(data):
    encodings = ["utf-8-sig", "utf-16"]
    preferred = locale.getpreferredencoding(False)
    if preferred and preferred not in encodings:
        encodings.append(preferred)

    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue

    return data.decode("utf-8", errors="replace")


def find_open_view_for_path(path):
    target_key = path_key(path)
    for window in sublime.windows():
        for view in window.views():
            file_name = view.file_name()
            if file_name and path_key(file_name) == target_key:
                return view
    return None


def build_source_from_path(path):
    if not os.path.isfile(path):
        raise ValueError("Expected a file path: {}".format(path))

    open_view = find_open_view_for_path(path)
    if open_view:
        return build_source_from_view(open_view)

    with open(path, "rb") as handle:
        text = decode_file_bytes(handle.read())

    return LineSource("path", path_key(path), os.path.basename(path), normalize_lines(text))


def find_view_by_id(view_id):
    for window in sublime.windows():
        for view in window.views():
            if view.id() == view_id:
                return view
    return None


def update_active_view_history(view):
    if not is_supported_view(view):
        return

    window = view.window()
    if window is None:
        return

    window_id = window.id()
    current_view_id, previous_view_id = ACTIVE_VIEW_HISTORY.get(window_id, (None, None))
    if current_view_id == view.id():
        return

    ACTIVE_VIEW_HISTORY[window_id] = (view.id(), current_view_id or previous_view_id)


def get_recent_active_peer(window, exclude_view_id):
    current_view_id, previous_view_id = ACTIVE_VIEW_HISTORY.get(window.id(), (None, None))
    candidate_ids = [current_view_id, previous_view_id]

    for candidate_id in candidate_ids:
        if candidate_id is None or candidate_id == exclude_view_id:
            continue
        candidate_view = find_view_by_id(candidate_id)
        if is_supported_view(candidate_view):
            return candidate_view

    return None


def compute_operation(operation, left_lines, right_lines):
    left_set = set(left_lines)
    right_set = set(right_lines)

    if operation == "intersection":
        return [line for line in left_lines if line in right_set]
    if operation == "union":
        return left_lines + [line for line in right_lines if line not in left_set]
    if operation == "diff_left":
        return [line for line in left_lines if line not in right_set]
    if operation == "diff_right":
        return [line for line in right_lines if line not in left_set]

    raise ValueError("Unsupported operation: {}".format(operation))


def build_result_content(operation, left_source, right_source):
    return "\n".join(compute_operation(operation, left_source.lines, right_source.lines))


def build_result_title(operation):
    title_map = {
        "intersection": "Intersection",
        "union": "Union",
        "diff_left": "Difference A - B",
        "diff_right": "Difference B - A",
    }
    return title_map[operation]


def is_reusable_empty_view(view):
    return bool(
        view
        and not view.file_name()
        and not view.name()
        and view.size() == 0
        and not view.is_dirty()
    )


def configure_result_view(view, title, content):
    view.set_name(title)
    view.set_scratch(True)
    view.settings().set("setops_result_view", True)
    view.settings().set("word_wrap", False)
    view.assign_syntax("Packages/Text/Plain text.tmLanguage")
    view.run_command("setops_replace_view_content", {"text": content})
    view.set_read_only(True)
    return view


def create_result_view(window, title, content, group=0, reuse_empty=False):
    window.focus_group(group)

    result_view = None
    if reuse_empty:
        group_views = window.views_in_group(group)
        if group_views:
            candidate_view = group_views[-1]
            if is_reusable_empty_view(candidate_view):
                result_view = candidate_view

    if result_view is None:
        result_view = window.new_file()

    return configure_result_view(result_view, title, content)


def open_single_result_in_new_window(window, title, content):
    previous_window_ids = {existing_window.id() for existing_window in sublime.windows()}
    sublime.run_command("new_window")

    def attach_result_view(attempt=0):
        target_window = None
        for existing_window in sublime.windows():
            if existing_window.id() not in previous_window_ids:
                target_window = existing_window
                break

        if target_window is None:
            if attempt < 20:
                sublime.set_timeout(lambda: attach_result_view(attempt + 1), 50)
                return
            target_window = sublime.active_window() or window

        result_view = create_result_view(target_window, title, content, group=0, reuse_empty=True)
        target_window.focus_group(0)
        target_window.focus_view(result_view)

    sublime.set_timeout(attach_result_view, 50)


def open_diff_results_in_new_window(window, left_source, right_source):
    previous_window_ids = {existing_window.id() for existing_window in sublime.windows()}
    sublime.run_command("new_window")

    def attach_result_views(attempt=0):
        target_window = None
        for existing_window in sublime.windows():
            if existing_window.id() not in previous_window_ids:
                target_window = existing_window
                break

        if target_window is None:
            if attempt < 20:
                sublime.set_timeout(lambda: attach_result_views(attempt + 1), 50)
                return
            target_window = sublime.active_window() or window

        target_window.set_layout(
            {
                "cols": [0.0, 0.5, 1.0],
                "rows": [0.0, 1.0],
                "cells": [[0, 0, 1, 1], [1, 0, 2, 1]],
            }
        )

        left_view = create_result_view(
            target_window,
            "{} (A-B)".format(left_source.display_name),
            build_result_content("diff_left", left_source, right_source),
            group=0,
            reuse_empty=True,
        )
        right_view = create_result_view(
            target_window,
            "{} (B-A)".format(right_source.display_name),
            build_result_content("diff_right", left_source, right_source),
            group=1,
        )
        target_window.focus_group(0)
        target_window.focus_view(left_view)

    sublime.set_timeout(attach_result_views, 50)


def execute_operation(window, left_source, right_source, operation):
    if left_source.kind == right_source.kind and left_source.identifier == right_source.identifier:
        sublime.error_message("Choose two different files or views.")
        return

    if operation == "diff":
        open_diff_results_in_new_window(window, left_source, right_source)
        return

    open_single_result_in_new_window(
        window,
        build_result_title(operation),
        build_result_content(operation, left_source, right_source),
    )


def execute_operation_from_paths(window, left_path, right_path, operation):
    try:
        execute_operation(
            window,
            build_source_from_path(left_path),
            build_source_from_path(right_path),
            operation,
        )
    except (OSError, ValueError) as error:
        sublime.error_message("SetOps could not read the selected files:\n\n{}".format(error))


def operation_quick_panel_items():
    return [[label] for _, label in OPERATIONS]


def show_operation_picker(window, left_view, right_view):
    items = operation_quick_panel_items()

    def on_done(index):
        if index == -1:
            return
        operation = OPERATIONS[index][0]
        execute_operation(
            window,
            build_source_from_view(left_view),
            build_source_from_view(right_view),
            operation,
        )

    window.show_quick_panel(items, on_done)


class SetopsReplaceViewContentCommand(sublime_plugin.TextCommand):
    def run(self, edit, text):
        self.view.set_read_only(False)
        self.view.replace(edit, sublime.Region(0, self.view.size()), text)
        self.view.sel().clear()
        self.view.sel().add(sublime.Region(0, 0))
        self.view.show(0)


class SetopsOperationWithCommand(sublime_plugin.TextCommand):
    def run(self, edit):
        window = self.view.window()
        if window is None or not is_supported_view(self.view):
            sublime.error_message("The selected tab cannot be used by SetOps.")
            return

        other_views = [view for view in collect_candidate_views(window) if view.id() != self.view.id()]
        if not other_views:
            sublime.error_message("Open at least two files to use SetOps.")
            return

        items = [[format_view_name(view), view.file_name() or "(unsaved buffer)"] for view in other_views]

        def on_done(index):
            if index == -1:
                return
            show_operation_picker(window, self.view, other_views[index])

        window.show_quick_panel(items, on_done)

    def is_enabled(self):
        window = self.view.window()
        return bool(window and is_supported_view(self.view) and len(collect_candidate_views(window)) >= 2)


class SetopsOperationWithActiveTabCommand(sublime_plugin.TextCommand):
    def run(self, edit):
        window = self.view.window()
        if window is None or not is_supported_view(self.view):
            sublime.error_message("The selected tab cannot be used by SetOps.")
            return

        active_view = window.active_view()
        if not is_supported_view(active_view) or active_view.id() == self.view.id():
            active_view = get_recent_active_peer(window, self.view.id())

        if not is_supported_view(active_view) or active_view.id() == self.view.id():
            sublime.error_message("SetOps could not determine a different active tab.")
            return

        show_operation_picker(window, self.view, active_view)

    def is_enabled(self):
        window = self.view.window()
        if window is None or not is_supported_view(self.view):
            return False

        active_view = window.active_view()
        if is_supported_view(active_view) and active_view.id() != self.view.id():
            return True

        return is_supported_view(get_recent_active_peer(window, self.view.id()))


class SetopsChooseFilesCommand(sublime_plugin.WindowCommand):
    def run(self):
        self.views = collect_candidate_views(self.window)
        self.left_view = None

        if len(self.views) < 2:
            sublime.error_message("Open at least two files to use SetOps.")
            return

        self.show_left_picker()

    def is_enabled(self):
        return len(collect_candidate_views(self.window)) >= 2

    def show_left_picker(self):
        items = [[format_view_name(view), view.file_name() or "(unsaved buffer)"] for view in self.views]

        def on_done(index):
            if index == -1:
                return
            self.left_view = self.views[index]
            self.show_right_picker()

        self.window.show_quick_panel(items, on_done)

    def show_right_picker(self):
        other_views = [view for view in self.views if view.id() != self.left_view.id()]
        items = [[format_view_name(view), view.file_name() or "(unsaved buffer)"] for view in other_views]

        def on_done(index):
            if index == -1:
                return
            show_operation_picker(self.window, self.left_view, other_views[index])

        self.window.show_quick_panel(items, on_done)


class SetopsRunFromSidebarCommand(sublime_plugin.WindowCommand):
    def run(self, paths):
        file_paths = [path for path in paths if os.path.isfile(path)]

        if len(file_paths) != 2:
            sublime.error_message("Select exactly two files in the sidebar.")
            return

        items = operation_quick_panel_items()

        def on_done(index):
            if index == -1:
                return
            operation = OPERATIONS[index][0]
            execute_operation_from_paths(self.window, file_paths[0], file_paths[1], operation)

        self.window.show_quick_panel(items, on_done)

    def is_enabled(self, paths):
        return len([path for path in paths if os.path.isfile(path)]) == 2


class SetopsViewTrackingListener(sublime_plugin.EventListener):
    def on_activated(self, view):
        update_active_view_history(view)
