"""
In-memory tree of MQTT topics. Thread-safe for one writer (processing thread) and one reader (render thread)
when used with an external lock. Each node: segment, full path, message count, last payload, last update time,
expanded/collapsed state. Supports flattening to display rows with expand/collapse.
"""
import threading
import time

HIGHLIGHT_DURATION_MS = 800
ELLIPSIS_CHAR = "\u2026"


class TopicNode:
    def __init__(self, segment, parent=None):
        self.segment = segment
        self.parent = parent
        self.children = {}
        self.message_count = 0
        self.retained_message_count = 0
        self.last_payload = None
        self.last_update_time = None
        self.expanded = False
        self.highlight_until = 0.0
        self._path = None

    def path(self):
        if self._path is not None:
            return self._path
        if self.parent is None:
            self._path = self.segment or ""
            return self._path
        p = self.parent.path()
        self._path = p + "/" + self.segment if p else self.segment
        return self._path

    def descendant_count(self):
        count = len(self.children)
        for child in self.children.values():
            count += child.descendant_count()
        return count


class TopicTree:
    def __init__(self):
        self._root = TopicNode("")
        self._lock = threading.Lock()

    def lock(self):
        return self._lock

    def add_message(self, topic, payload, retain=False):
        with self._lock:
            path = self._add_message_unlocked(topic, payload, retain)
            return path

    def _add_message_unlocked(self, topic, payload, retain=False):
        parts = [p for p in topic.split("/") if p]
        node = self._root

        # Update root stats
        node.message_count += 1
        if retain:
            node.retained_message_count += 1

        # Traverse to the target node, updating parent stats
        for seg in parts:
            if seg not in node.children:
                node.children[seg] = TopicNode(seg, parent=node)
            node = node.children[seg]
            node.message_count += 1
            if retain:
                node.retained_message_count += 1

        # Set payload and timestamp only on the final node
        node.last_payload = payload
        node.last_update_time = time.monotonic()
        
        until = time.monotonic() + (HIGHLIGHT_DURATION_MS / 1000.0)
        node.highlight_until = until
        return node.path()

    def get_display_rows(self, hold_lock=False):
        def do_flatten():
            rows = []
            self._flatten(self._root, 0, False, rows, [])
            return rows
        if hold_lock:
            return do_flatten()
        with self._lock:
            return do_flatten()

    def _flatten(self, node, depth, is_last_sibling, rows, ancestors_last):
        if node is self._root:
            for i, (seg, child) in enumerate(sorted(node.children.items())):
                last = i == len(node.children) - 1
                self._flatten(child, 0, last, rows, [])
            return

        children_msg_count = sum(c.message_count for c in node.children.values())
        own_message_count = node.message_count - children_msg_count
        row = {
            "depth": depth,
            "is_last": is_last_sibling,
            "segment": node.segment,
            "path": node.path(),
            "message_count": node.message_count,
            "own_message_count": own_message_count,
            "retained_message_count": node.retained_message_count,
            "expanded": node.expanded,
            "has_children": bool(node.children),
            "highlight_until": node.highlight_until,
            "ancestors_last": ancestors_last,
            "last_payload": node.last_payload,
            "last_update_time": node.last_update_time,
            "descendant_count": node.descendant_count(),
        }
        rows.append(row)
        if not node.expanded:
            return
        children = sorted(node.children.items())
        new_ancestors_last = ancestors_last + [is_last_sibling]
        for i, (_, child) in enumerate(children):
            self._flatten(child, depth + 1, i == len(children) - 1, rows, new_ancestors_last)

    def _get_node_by_path(self, path):
        parts = [p for p in path.split("/") if p]
        node = self._root
        for seg in parts:
            if seg not in node.children:
                return None
            node = node.children[seg]
        return node

    def get_parent_row_index(self, row_index, rows):
        """Find the row index of the parent node, or -1 if not found."""
        if not rows or row_index <= 0 or row_index >= len(rows):
            return -1

        current_depth = rows[row_index]["depth"]
        if current_depth == 0:
            return -1  # Root-level nodes have no visible parent

        # The parent is the first node found when searching backwards with a lesser depth.
        for i in range(row_index - 1, -1, -1):
            if rows[i]["depth"] < current_depth:
                return i
        return -1

    def expand(self, path):
        node = self._get_node_by_path(path)
        if node and node.children:
            with self._lock:
                node.expanded = True

    def collapse(self, path):
        node = self._get_node_by_path(path)
        if node:
            with self._lock:
                node.expanded = False

    def toggle_expand(self, path):
        node = self._get_node_by_path(path)
        if not node:
            return
        with self._lock:
            if node.children:
                node.expanded = not node.expanded

    def set_highlight(self, topic, duration_ms=None):
        if duration_ms is None:
            duration_ms = HIGHLIGHT_DURATION_MS
        with self._lock:
            parts = [p for p in topic.split("/") if p]
            node = self._root
            until = time.monotonic() + (duration_ms / 1000.0)
            for seg in parts:
                if seg not in node.children:
                    return
                node = node.children[seg]
                node.highlight_until = until
