"""
Layout and drawing: frames, tree panel, detail panel, publish form, status line, shortcut bar.
All curses calls and layout/color constants in one place.
"""
import curses
import json
import time

from topic_tree import ELLIPSIS_CHAR

# Panel focus constants
FOCUS_TREE = "tree"
FOCUS_DETAILS = "details"
FOCUS_PUBLISH = "publish"

# Publish panel field focus
PUBLISH_FIELD_TOPIC = 0
PUBLISH_FIELD_PAYLOAD = 1
PUBLISH_FIELD_BUTTON = 2

# Details view mode
DETAILS_MODE_RAW = "raw"
DETAILS_MODE_JSON = "json"

TREE_PANEL_WIDTH_RATIO = 0.4
STATUS_LINE_ROW_OFFSET_FROM_BOTTOM = 2
SHORTCUT_BAR_ROW_OFFSET_FROM_BOTTOM = 1
TITLE_BAR_HEIGHT = 1
CONTENT_TOP_ROW = TITLE_BAR_HEIGHT
RENDER_FPS = 20
FRAME_DURATION_SEC = 1.0 / RENDER_FPS

COLOR_PAIR_DEFAULT = 1
COLOR_PAIR_DIM = 2
COLOR_PAIR_HIGHLIGHT = 3
COLOR_PAIR_BORDER = 4
COLOR_PAIR_ERROR = 5
COLOR_PAIR_SHORTCUT_BG = 6
COLOR_PAIR_STATUS = 7
COLOR_PAIR_SELECTION = 8
COLOR_PAIR_TREE_HIGHLIGHT = 9

BOX_TOP_LEFT = "\u250c"
BOX_TOP_RIGHT = "\u2510"
BOX_BOTTOM_LEFT = "\u2514"
BOX_BOTTOM_RIGHT = "\u2518"
BOX_H = "\u2500"
BOX_V = "\u2502"
ROUND_TOP_LEFT = "\u256d"
ROUND_TOP_RIGHT = "\u256e"
ROUND_BOTTOM_LEFT = "\u2570"
ROUND_BOTTOM_RIGHT = "\u256f"
USE_ROUNDED_CORNERS = True
TREE_BRANCH = "\u251c"
TREE_LAST = "\u2514"
TREE_V = "\u2502"
TREE_INDENT = "  "


def _truncate_middle(text, max_width):
    if max_width <= 0 or len(text) <= max_width:
        return text
    if max_width <= len(ELLIPSIS_CHAR):
        return text[:max_width]
    half = (max_width - len(ELLIPSIS_CHAR)) // 2
    return text[:half] + ELLIPSIS_CHAR + text[-(max_width - half - len(ELLIPSIS_CHAR)):]


def _wrap_text(text, max_width):
    """Wrap text to fit within max_width. Returns list of lines."""
    if not text:
        return []
    lines = []
    for paragraph in text.split('\n'):
        while len(paragraph) > max_width:
            # Find the last space before max_width
            space_pos = paragraph.rfind(' ', 0, max_width)
            if space_pos <= 0:
                # No space found, break at max_width
                lines.append(paragraph[:max_width])
                paragraph = paragraph[max_width:]
            else:
                # Break at space
                lines.append(paragraph[:space_pos])
                paragraph = paragraph[space_pos+1:]
        if paragraph:
            lines.append(paragraph)
    return lines


def init_colors():
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(COLOR_PAIR_DEFAULT, 252, -1)
    curses.init_pair(COLOR_PAIR_DIM, 245, -1)
    curses.init_pair(COLOR_PAIR_HIGHLIGHT, 51, -1)
    curses.init_pair(COLOR_PAIR_BORDER, 246, -1)
    curses.init_pair(COLOR_PAIR_ERROR, 203, -1)
    curses.init_pair(COLOR_PAIR_SHORTCUT_BG, 252, 238)
    curses.init_pair(COLOR_PAIR_STATUS, 252, -1)
    curses.init_pair(COLOR_PAIR_SELECTION, 0, 51)
    curses.init_pair(COLOR_PAIR_TREE_HIGHLIGHT, 51, -1)


def draw_title_bar(stdscr, title, version):
    """Draws the title bar at the top of the screen."""
    rows, cols = stdscr.getmaxyx()
    if rows < TITLE_BAR_HEIGHT:
        return

    title_text = f" {title} v{version} "
    try:
        stdscr.attron(curses.color_pair(COLOR_PAIR_HIGHLIGHT))
        stdscr.addstr(0, 0, " " * cols)
        stdscr.addstr(0, 0, title_text)
        stdscr.attroff(curses.color_pair(COLOR_PAIR_HIGHLIGHT))
    except curses.error:
        pass


def content_height(stdscr):
    rows, _ = stdscr.getmaxyx()
    return max(0, rows - STATUS_LINE_ROW_OFFSET_FROM_BOTTOM - TITLE_BAR_HEIGHT)


def status_line_row(stdscr):
    rows, _ = stdscr.getmaxyx()
    return max(0, rows - STATUS_LINE_ROW_OFFSET_FROM_BOTTOM)


def shortcut_bar_row(stdscr):
    rows, _ = stdscr.getmaxyx()
    return max(0, rows - SHORTCUT_BAR_ROW_OFFSET_FROM_BOTTOM)


def tree_panel_width(stdscr):
    _, cols = stdscr.getmaxyx()
    return max(1, int(cols * TREE_PANEL_WIDTH_RATIO))


def tree_panel_content_width(stdscr):
    return max(0, tree_panel_width(stdscr) - 2)


def tree_panel_rows(stdscr):
    return content_height(stdscr)


def draw_box(win, y, x, height, width, attr=None, rounded=False):
    if attr is None:
        attr = curses.color_pair(COLOR_PAIR_BORDER)
    if rounded and USE_ROUNDED_CORNERS:
        tl, tr, bl, br = ROUND_TOP_LEFT, ROUND_TOP_RIGHT, ROUND_BOTTOM_LEFT, ROUND_BOTTOM_RIGHT
    else:
        tl, tr, bl, br = BOX_TOP_LEFT, BOX_TOP_RIGHT, BOX_BOTTOM_LEFT, BOX_BOTTOM_RIGHT
    try:
        win.addstr(y, x, tl, attr)
        if width > 2:
            win.addstr(y, x + 1, BOX_H * (width - 2), attr)
        win.addstr(y, x + width - 1, tr, attr)
        for row in range(y + 1, y + height - 1):
            win.addch(row, x, BOX_V, attr)
            if width > 2:
                win.addch(row, x + width - 1, BOX_V, attr)
        win.addstr(y + height - 1, x, bl, attr)
        if width > 2:
            win.addstr(y + height - 1, x + 1, BOX_H * (width - 2), attr)
        win.addstr(y + height - 1, x + width - 1, br, attr)
    except curses.error:
        pass


def _tree_row_prefix_fixed(depth, is_last, ancestors_last):
    out = ""
    for i in range(depth):
        out += TREE_V if not ancestors_last[i] else " "
    out += TREE_BRANCH if not is_last else TREE_LAST
    out += " "
    return out


def draw_tree_panel(stdscr, topic_tree, scroll_offset, selected_row, focus_on_tree, dirty_set=None):
    rows = tree_panel_rows(stdscr)
    width = tree_panel_content_width(stdscr)
    if width <= 0 or rows <= 0:
        return
    with topic_tree.lock():
        display_rows = topic_tree.get_display_rows(hold_lock=True)
    visible_dirty = set()
    if dirty_set is not None:
        with topic_tree.lock():
            visible_dirty = set(dirty_set)
    now = time.monotonic()
    start_y = CONTENT_TOP_ROW + 1
    start_x = 1
    max_visible = rows - 2
    for i in range(max_visible):
        row_idx = scroll_offset + i
        if row_idx >= len(display_rows):
            try:
                stdscr.move(start_y + i, start_x)
                stdscr.clrtoeol()
            except curses.error:
                pass
            continue
        row_data = display_rows[row_idx]
        depth = row_data["depth"]
        is_last = row_data["is_last"]
        segment = row_data["segment"]
        expanded = row_data["expanded"]
        node = row_data["node"]

        display_count = 0
        if expanded:
            children_msg_count = sum(c.message_count for c in node.children.values())
            own_message_count = node.message_count - children_msg_count
            display_count = own_message_count
        else:
            display_count = node.message_count

        text = segment
        if display_count > 0:
            text = segment + " (" + str(display_count) + ")"

        ancestors_last = []
        for k in range(depth):
            found = False
            for j in range(row_idx - 1, -1, -1):
                if display_rows[j]["depth"] == k:
                    ancestors_last.append(display_rows[j]["is_last"])
                    found = True
                    break
            if not found:
                ancestors_last.append(True)
        prefix = _tree_row_prefix_fixed(depth, is_last, ancestors_last)
        full_line = prefix + text
        display_text = _truncate_middle(full_line, width)
        is_selected = (row_idx == selected_row)
        is_highlight = row_data["highlight_until"] > now
        if is_selected and focus_on_tree:
            attr = curses.color_pair(COLOR_PAIR_SELECTION)
        elif is_highlight:
            attr = curses.color_pair(COLOR_PAIR_TREE_HIGHLIGHT) | curses.A_BOLD
        else:
            attr = curses.color_pair(COLOR_PAIR_DEFAULT)
        try:
            stdscr.addstr(start_y + i, start_x, display_text, attr)
            stdscr.clrtoeol()
        except curses.error:
            pass
    tree_h = rows
    tree_w = tree_panel_width(stdscr)
    draw_box(stdscr, CONTENT_TOP_ROW, 0, tree_h, tree_w, rounded=True)


def draw_right_panel(stdscr, topic_tree, selected_row, publish_topic, publish_payload,
                     focus_panel, publish_focus_field, cursor_pos_topic, cursor_pos_payload, 
                     details_view_mode, status_message, shortcut_hints):
    rows = content_height(stdscr)
    cols = stdscr.getmaxyx()[1]
    tree_w = tree_panel_width(stdscr)
    right_x = tree_w
    right_w = cols - tree_w
    if right_w <= 0:
        return
    
    # Vertical border between tree and right panels
    attr_border = curses.color_pair(COLOR_PAIR_BORDER)
    try:
        for r in range(CONTENT_TOP_ROW, rows):
            stdscr.addch(r, right_x, BOX_V, attr_border)
    except curses.error:
        pass
    
    # Calculate panel heights (approximately 50/50)
    details_height = rows // 2
    publish_height = rows - details_height
    
    # Draw Details Panel
    _draw_details_panel(stdscr, topic_tree, selected_row, details_view_mode, right_x, CONTENT_TOP_ROW, right_w, details_height, focus_panel == FOCUS_DETAILS)
    
    # Draw Publish Panel
    _draw_publish_panel(stdscr, publish_topic, publish_payload, cursor_pos_topic, cursor_pos_payload,
                       publish_focus_field, right_x, CONTENT_TOP_ROW + details_height, right_w, publish_height, focus_panel == FOCUS_PUBLISH)
    
    # Draw status and shortcut bar
    status_row = status_line_row(stdscr)
    status_cols = stdscr.getmaxyx()[1]
    try:
        stdscr.addstr(status_row, 0, " " * status_cols, curses.color_pair(COLOR_PAIR_STATUS))
        stdscr.addstr(status_row, 0, _truncate_middle(status_message or "", status_cols), curses.color_pair(COLOR_PAIR_STATUS))
    except curses.error:
        pass
    bar_row = shortcut_bar_row(stdscr)
    try:
        stdscr.addstr(bar_row, 0, " " * status_cols, curses.color_pair(COLOR_PAIR_SHORTCUT_BG))
        stdscr.addstr(bar_row, 0, _truncate_middle(shortcut_hints, status_cols), curses.color_pair(COLOR_PAIR_SHORTCUT_BG))
    except curses.error:
        pass
    
    # Manage cursor visibility (moved to app.py)
    # The cursor is now set in the main loop before refresh
    pass



def _format_json_display(value_str, max_width):
    """Format a value as pretty-printed JSON if possible, otherwise return raw"""
    try:
        # Try to parse as JSON
        parsed = json.loads(value_str)
        json_str = json.dumps(parsed, indent=2)
        return _wrap_text(json_str, max_width)
    except (json.JSONDecodeError, ValueError):
        # If not valid JSON, return wrapped raw text
        return _wrap_text(value_str, max_width)


def _draw_details_panel(stdscr, topic_tree, selected_row, details_view_mode, x, y, width, height, is_focused):
    """Draw the details panel showing selected topic info"""
    if height < 3 or width < 3:
        return
    
    # Draw border (highlighted if focused)
    border_attr = curses.color_pair(COLOR_PAIR_HIGHLIGHT) if is_focused else curses.color_pair(COLOR_PAIR_BORDER)
    draw_box(stdscr, y, x, height, width, attr=border_attr, rounded=False)
    
    # Draw title
    title = " Details (J:JSON) " if details_view_mode == DETAILS_MODE_JSON else " Details "
    try:
        stdscr.addstr(y, x + 1, title[:width-2], border_attr)
    except curses.error:
        pass
    
    # Display content
    info_y = y + 1
    info_x = x + 1
    info_w = width - 2
    
    selected_node = topic_tree.get_node_by_row_index(selected_row) if topic_tree else None
    if selected_node:
        topic_line = "Topic: " + _truncate_middle(selected_node.path(), info_w - 8)
        try:
            stdscr.addstr(info_y, info_x, _truncate_middle(topic_line, info_w), curses.color_pair(COLOR_PAIR_DEFAULT))
        except curses.error:
            pass
        info_y += 1
        
        # Display total message counts (including children)
        if info_y < y + height - 2:
            count_line = f"Messages: {selected_node.message_count}"
            if selected_node.retained_message_count > 0:
                count_line += f" (Retained: {selected_node.retained_message_count})"
            try:
                stdscr.addstr(info_y, info_x, _truncate_middle(count_line, info_w), curses.color_pair(COLOR_PAIR_DEFAULT))
            except curses.error:
                pass
            info_y += 1
        
        # Display sub-topic count
        sub_topic_count = selected_node.descendant_count()
        if sub_topic_count > 0 and info_y < y + height - 2:
            sub_topic_line = f"Sub-topics: {sub_topic_count}"
            try:
                stdscr.addstr(info_y, info_x, _truncate_middle(sub_topic_line, info_w), curses.color_pair(COLOR_PAIR_DEFAULT))
            except curses.error:
                pass
            info_y += 1

        # Only display value if THIS node (not parent/child) has received a message with a payload
        children_msg_count = sum(c.message_count for c in selected_node.children.values())
        own_message_count = selected_node.message_count - children_msg_count
        has_direct_value = selected_node.last_payload is not None and own_message_count > 0
        if has_direct_value and info_y < y + height - 2:
            # Draw Value label with highlight if focused
            value_label_attr = curses.color_pair(COLOR_PAIR_HIGHLIGHT) if is_focused else curses.color_pair(COLOR_PAIR_DEFAULT)
            try:
                stdscr.addstr(info_y, info_x, "Value:", value_label_attr)
            except curses.error:
                pass
            info_y += 1
            
            # Display value with wrapping or JSON formatting
            try:
                val = selected_node.last_payload.decode("utf-8", errors="replace")
            except (AttributeError, TypeError):
                val = str(selected_node.last_payload)[:500]
            
            # Format based on view mode
            if details_view_mode == DETAILS_MODE_JSON:
                wrapped_lines = _format_json_display(val, info_w)
            else:
                wrapped_lines = _wrap_text(val, info_w)
            
            max_lines = (y + height - 2) - info_y
            for i in range(min(len(wrapped_lines), max_lines)):
                if info_y < y + height - 2:
                    try:
                        stdscr.addstr(info_y, info_x, wrapped_lines[i][:info_w], curses.color_pair(COLOR_PAIR_DIM))
                    except curses.error:
                        pass
                    info_y += 1
    else:
        try:
            stdscr.addstr(info_y, info_x, "Select a topic", curses.color_pair(COLOR_PAIR_DIM))
        except curses.error:
            pass



def _draw_publish_panel(stdscr, publish_topic, publish_payload, cursor_pos_topic, cursor_pos_payload,
                       publish_focus_field, x, y, width, height, is_focused):
    """Draw the publish panel for sending messages"""
    if height < 5 or width < 3:
        return
    
    # Draw border (highlighted if focused)
    border_attr = curses.color_pair(COLOR_PAIR_HIGHLIGHT) if is_focused else curses.color_pair(COLOR_PAIR_BORDER)
    draw_box(stdscr, y, x, height, width, attr=border_attr, rounded=False)
    
    # Draw title
    try:
        stdscr.addstr(y, x + 1, " Publish ", border_attr)
    except curses.error:
        pass
    
    # Draw content
    info_y = y + 1
    info_x = x + 1
    info_w = width - 2
    
    # Topic field
    if info_y < y + height - 3:
        is_topic_focused = publish_focus_field == PUBLISH_FIELD_TOPIC
        topic_label_attr = curses.color_pair(COLOR_PAIR_SELECTION) if is_topic_focused else curses.color_pair(COLOR_PAIR_DEFAULT)
        topic_value_attr = curses.color_pair(COLOR_PAIR_DEFAULT)  # Always normal, label shows focus
        try:
            stdscr.addstr(info_y, info_x, "Topic:", topic_label_attr)
            stdscr.addstr(info_y + 1, info_x, _truncate_middle(publish_topic, info_w), topic_value_attr)
        except curses.error:
            pass
        info_y += 2
    
    # Payload field
    if info_y < y + height - 2:
        is_payload_focused = publish_focus_field == PUBLISH_FIELD_PAYLOAD
        payload_label_attr = curses.color_pair(COLOR_PAIR_SELECTION) if is_payload_focused else curses.color_pair(COLOR_PAIR_DEFAULT)
        payload_value_attr = curses.color_pair(COLOR_PAIR_DEFAULT)  # Always normal, label shows focus
        try:
            stdscr.addstr(info_y, info_x, "Payload:", payload_label_attr)
            stdscr.addstr(info_y + 1, info_x, _truncate_middle(publish_payload, info_w), payload_value_attr)
        except curses.error:
            pass
        info_y += 2
    
    # Publish button
    if info_y < y + height - 1:
        is_button_focused = publish_focus_field == PUBLISH_FIELD_BUTTON
        button_attr = curses.color_pair(COLOR_PAIR_SELECTION) if is_button_focused else curses.color_pair(COLOR_PAIR_DEFAULT)
        try:
            button_text = "[ PUBLISH ]"
            button_x = info_x + (info_w - len(button_text)) // 2
            stdscr.addstr(info_y, button_x, button_text, button_attr)
        except curses.error:
            pass



def get_shortcut_hints(focus_panel):
    if focus_panel == FOCUS_TREE:
        return " Tab:Next Panel  Up/Down:Navigate  Left/Right:Expand  Ctrl+P:Publish  F10:Quit "
    if focus_panel == FOCUS_DETAILS:
        return " Tab:Next Panel  J:JSON Toggle  Ctrl+P:Publish  F10:Quit "
    if focus_panel == FOCUS_PUBLISH:
        return " Tab:Next Panel  Up/Down:Field  Left/Right:Edit  Enter/Space:Publish  Ctrl+P:Publish  F10:Quit "
    return " Tab:Next Panel  Ctrl+P:Publish  F10:Quit "
