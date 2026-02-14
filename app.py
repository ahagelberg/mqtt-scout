"""
Main application: session selection/connect, render loop (capped FPS), input handling,
processing thread, incremental redraw.
"""
import threading
import time
import logging

import curses

from mqtt_client import MQTTClient, create_message_queue
from message_processor import run_processing_loop
from topic_tree import TopicTree
from session_ui import run_session_list
from ui.layout import (
    init_colors,
    content_height,
    tree_panel_rows,
    draw_title_bar,
    draw_tree_panel,
    draw_right_panel,
    get_shortcut_hints,
    FRAME_DURATION_SEC,
    COLOR_PAIR_DEFAULT,
    COLOR_PAIR_HIGHLIGHT,
    FOCUS_TREE,
    FOCUS_DETAILS,
    FOCUS_PUBLISH,
    PUBLISH_FIELD_TOPIC,
    PUBLISH_FIELD_PAYLOAD,
    PUBLISH_FIELD_BUTTON,
    DETAILS_MODE_RAW,
    DETAILS_MODE_JSON,
    tree_panel_width,
    CONTENT_TOP_ROW,
)

# Set up logging - only log warnings and errors for performance
logging.basicConfig(filename='/tmp/mqtt-scout.log', level=logging.WARNING, format='%(asctime)s - %(levelname)s - %(message)s')

HALF_PAGE_FRACTION = 0.5
KEY_CTRL_P = 16
KEY_TAB = 9
KEY_BACKTAB = 353


def run_connected_ui(stdscr, mqtt_client, msg_queue, topic_tree, dirty_set, stop_event, app_version):
    logging.info("Entering run_connected_ui")
    try:
        init_colors()
        stdscr.keypad(True)
        stdscr.clear()
        stdscr.refresh()
    except Exception as e:
        logging.error(f"Error in init: {e}", exc_info=True)
        return f"Init error: {e}"
    
    # Tree panel state
    selected_row = 0
    scroll_offset = 0
    
    # Panel focus
    focus_panel = FOCUS_TREE
    details_view_mode = DETAILS_MODE_RAW
    
    # Publish panel state
    publish_topic = ""
    publish_payload = ""
    cursor_pos_topic = 0
    cursor_pos_payload = 0
    publish_focus_field = PUBLISH_FIELD_TOPIC
    
    status_message = "Connected"
    last_render_time = 0.0
    last_connection_check = 0.0
    error_message = None
    frame_count = 0
    
    while not stop_event.is_set():
        try:
            frame_start = time.monotonic()
            if frame_start - last_render_time < FRAME_DURATION_SEC:
                time.sleep(max(0, FRAME_DURATION_SEC - (frame_start - last_render_time)))
                frame_start = time.monotonic()
            
            # Check connection status periodically
            if frame_start - last_connection_check > 1.0:
                if not mqtt_client.is_connected():
                    logging.warning("Connection lost")
                    status_message = "DISCONNECTED"
                    break
                last_connection_check = frame_start
            
            stdscr.timeout(max(1, int(1000 * FRAME_DURATION_SEC)))
            tree_content_rows = max(0, tree_panel_rows(stdscr) - 2)
            ch = stdscr.getch()
            
            # Get display rows once per frame to avoid multiple lock acquisitions
            with topic_tree.lock():
                display_rows = topic_tree.get_display_rows(hold_lock=True)
            
            if ch != -1:
                if ch == 27 or ch == curses.KEY_F10:
                    break
                
                # Tab switches between panels
                if ch == KEY_TAB:
                    if focus_panel == FOCUS_TREE:
                        focus_panel = FOCUS_DETAILS
                    elif focus_panel == FOCUS_DETAILS:
                        focus_panel = FOCUS_PUBLISH
                        publish_focus_field = PUBLISH_FIELD_TOPIC
                    else:  # FOCUS_PUBLISH
                        focus_panel = FOCUS_TREE
                elif ch == KEY_BACKTAB:
                    if focus_panel == FOCUS_TREE:
                        focus_panel = FOCUS_PUBLISH
                        publish_focus_field = PUBLISH_FIELD_BUTTON
                    elif focus_panel == FOCUS_DETAILS:
                        focus_panel = FOCUS_TREE
                    else:  # FOCUS_PUBLISH
                        focus_panel = FOCUS_DETAILS
                
                # Ctrl+P publishes from any panel
                elif ch == KEY_CTRL_P and publish_topic.strip():
                    mqtt_client.publish(publish_topic.strip(), publish_payload)
                    status_message = "Published to " + publish_topic.strip()
                
                # Tree panel navigation
                elif focus_panel == FOCUS_TREE:
                    if ch == curses.KEY_UP and selected_row > 0:
                        selected_row -= 1
                        if selected_row < scroll_offset:
                            scroll_offset = max(0, scroll_offset - max(1, int(tree_content_rows * HALF_PAGE_FRACTION)))
                    elif ch == curses.KEY_DOWN:
                        if selected_row < len(display_rows) - 1:
                            selected_row += 1
                            if selected_row >= scroll_offset + tree_content_rows:
                                scroll_offset = min(
                                    max(0, len(display_rows) - tree_content_rows),
                                    scroll_offset + max(1, int(tree_content_rows * HALF_PAGE_FRACTION)),
                                )
                    elif ch == curses.KEY_ENTER or ch == ord("\n") or ch == ord("\r"):
                        selected_node = topic_tree.get_node_by_row_index(selected_row)
                        # If current node is expanded and has children, collapse it
                        if selected_node and selected_node.children and selected_node.expanded:
                            topic_tree.collapse(selected_row)
                        else:
                            # Otherwise, expand it
                            topic_tree.expand(selected_row)
                    elif ch == curses.KEY_RIGHT:
                        topic_tree.expand(selected_row)
                    elif ch == curses.KEY_LEFT:
                        display_rows = topic_tree.get_display_rows()
                        selected_node = topic_tree.get_node_by_row_index(selected_row)
                        # If current node is expanded and has children, collapse it
                        if selected_node and selected_node.children and selected_node.expanded:
                            topic_tree.collapse(selected_row)
                        else:
                            # Otherwise, move to parent and collapse it
                            parent_row = topic_tree.get_parent_row_index(selected_row)
                            if parent_row >= 0:
                                selected_row = parent_row
                                topic_tree.collapse(parent_row)
                                if selected_row < scroll_offset:
                                    scroll_offset = max(0, scroll_offset - max(1, int(tree_content_rows * HALF_PAGE_FRACTION)))
                
                # Details panel
                elif focus_panel == FOCUS_DETAILS:
                    if ch == ord("j") or ch == ord("J"):
                        details_view_mode = DETAILS_MODE_JSON if details_view_mode == DETAILS_MODE_RAW else DETAILS_MODE_RAW
                
                # Publish panel
                elif focus_panel == FOCUS_PUBLISH:
                    if ch == curses.KEY_UP:
                        publish_focus_field = (publish_focus_field - 1) % 3
                    elif ch == curses.KEY_DOWN:
                        publish_focus_field = (publish_focus_field + 1) % 3
                    elif publish_focus_field == PUBLISH_FIELD_TOPIC:
                        # Topic field editing
                        if ch == curses.KEY_BACKSPACE or ch == 127:
                            if cursor_pos_topic > 0:
                                publish_topic = publish_topic[: cursor_pos_topic - 1] + publish_topic[cursor_pos_topic:]
                                cursor_pos_topic -= 1
                        elif ch == curses.KEY_LEFT and cursor_pos_topic > 0:
                            cursor_pos_topic -= 1
                        elif ch == curses.KEY_RIGHT and cursor_pos_topic < len(publish_topic):
                            cursor_pos_topic += 1
                        elif 32 <= ch < 256:
                            publish_topic = publish_topic[:cursor_pos_topic] + chr(ch) + publish_topic[cursor_pos_topic:]
                            cursor_pos_topic += 1
                    elif publish_focus_field == PUBLISH_FIELD_PAYLOAD:
                        # Payload field editing
                        if ch == curses.KEY_BACKSPACE or ch == 127:
                            if cursor_pos_payload > 0:
                                publish_payload = publish_payload[: cursor_pos_payload - 1] + publish_payload[cursor_pos_payload:]
                                cursor_pos_payload -= 1
                        elif ch == curses.KEY_LEFT and cursor_pos_payload > 0:
                            cursor_pos_payload -= 1
                        elif ch == curses.KEY_RIGHT and cursor_pos_payload < len(publish_payload):
                            cursor_pos_payload += 1
                        elif 32 <= ch < 256 or ch == ord("\n"):
                            c = chr(ch) if 32 <= ch < 256 else "\n"
                            publish_payload = publish_payload[:cursor_pos_payload] + c + publish_payload[cursor_pos_payload:]
                            cursor_pos_payload += 1
                    elif publish_focus_field == PUBLISH_FIELD_BUTTON:
                        # Publish button
                        if ch in (ord("\n"), ord("\r"), ord(" ")) and publish_topic.strip():
                            mqtt_client.publish(publish_topic.strip(), publish_payload)
                            status_message = "Published to " + publish_topic.strip()
            
            # Update dirty set and skip re-locking since we already have display_rows
            dirty_snapshot = set(dirty_set)
            dirty_set.clear()
            if selected_row >= len(display_rows) and display_rows:
                selected_row = len(display_rows) - 1
            scroll_offset = min(scroll_offset, max(0, len(display_rows) - tree_content_rows))
            
            draw_title_bar(stdscr, "MQTT Scout", app_version)

            try:
                draw_tree_panel(stdscr, topic_tree, scroll_offset, selected_row, focus_panel == FOCUS_TREE, dirty_snapshot)
            except Exception as e:
                logging.error(f"Error in draw_tree_panel: {e}", exc_info=True)
                raise
            
            try:
                draw_right_panel(
                    stdscr,
                    topic_tree,
                    selected_row,
                    publish_topic,
                    publish_payload,
                    focus_panel,
                    publish_focus_field,
                    cursor_pos_topic,
                    cursor_pos_payload,
                    details_view_mode,
                    status_message,
                    get_shortcut_hints(focus_panel),
                )
            except Exception as e:
                logging.error(f"Error in draw_right_panel: {e}", exc_info=True)
                raise
            
            # Manage cursor visibility and position
            if focus_panel == FOCUS_PUBLISH and publish_focus_field in (PUBLISH_FIELD_TOPIC, PUBLISH_FIELD_PAYLOAD):
                curses.curs_set(1)
                tree_w = tree_panel_width(stdscr)
                details_h = content_height(stdscr) // 2
                
                if publish_focus_field == PUBLISH_FIELD_TOPIC:
                    y = CONTENT_TOP_ROW + details_h + 2
                    x = tree_w + 1 + min(cursor_pos_topic, len(publish_topic))
                    stdscr.move(y, x)
                elif publish_focus_field == PUBLISH_FIELD_PAYLOAD:
                    y = CONTENT_TOP_ROW + details_h + 4
                    x = tree_w + 1 + min(cursor_pos_payload, len(publish_payload))
                    stdscr.move(y, x)
            else:
                curses.curs_set(0)

            try:
                stdscr.refresh()
            except Exception as e:
                logging.error(f"Error in stdscr.refresh: {e}", exc_info=True)
                raise
            
            last_render_time = time.monotonic()
            frame_count += 1
        except Exception as e:
            logging.error(f"Frame {frame_count} exception: {e}", exc_info=True)
            error_message = str(e)
            break
    
    return error_message


def main(stdscr, connect_host=None, connect_port=1883, connect_username=None, connect_password=None):
    logging.info(f"=== Starting main ===")
    curses.curs_set(0)
    init_colors()
    
    try:
        with open(".version", "r") as f:
            app_version = f.read().strip()
    except FileNotFoundError:
        app_version = "0.0.0"

    while True:
        if not connect_host:
            conn = run_session_list(stdscr)
            if conn is None:
                return
            connect_host, connect_port, connect_username, connect_password = conn
        
        msg_queue = create_message_queue()
        topic_tree = TopicTree()
        dirty_set = set()
        stop_event = threading.Event()
        proc_thread = threading.Thread(
            target=run_processing_loop,
            args=(msg_queue, topic_tree, dirty_set, stop_event),
            daemon=True,
        )
        proc_thread.start()
        mqtt_client = MQTTClient(msg_queue)
        disconnect_reason = None
        try:
            mqtt_client.connect(
                connect_host,
                port=connect_port,
                username=connect_username,
                password=connect_password,
            )
            # Wait for connection to be established (with timeout)
            init_colors()
            stdscr.clear()
            rows, cols = stdscr.getmaxyx()
            status_msg = f"Connecting to {connect_host}:{connect_port}..."
            stdscr.addstr(rows // 2, max(0, (cols - len(status_msg)) // 2), status_msg, curses.color_pair(COLOR_PAIR_HIGHLIGHT))
            stdscr.refresh()
            
            if mqtt_client._connected.wait(timeout=5.0):
                ui_error = run_connected_ui(stdscr, mqtt_client, msg_queue, topic_tree, dirty_set, stop_event, app_version)
                if ui_error:
                    disconnect_reason = f"UI error: {ui_error}"
                elif not mqtt_client.is_connected():
                    disconnect_reason = "Connection lost"
            else:
                disconnect_reason = "Connection timeout"
        except Exception as e:
            disconnect_reason = f"Connection error: {str(e)}"
        finally:
            stop_event.set()
            mqtt_client.disconnect()
        
        # Show disconnect message if applicable
        if disconnect_reason:
            curses.curs_set(1)
            stdscr.clear()
            rows, cols = stdscr.getmaxyx()
            msg = f"Disconnected: {disconnect_reason}"
            stdscr.addstr(rows // 2, max(0, (cols - len(msg)) // 2), msg)
            stdscr.addstr(rows // 2 + 2, max(0, (cols - 30) // 2), "Press any key to continue...")
            stdscr.refresh()
            stdscr.getch()
            curses.curs_set(0)
        
        connect_host = None  # Reset to show session list again


if __name__ == "__main__":
    import sys
    connect_host = sys.argv[1] if len(sys.argv) > 1 else None
    curses.wrapper(lambda s: main(s, connect_host=connect_host))
