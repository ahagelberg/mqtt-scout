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

    def add_message(self, topic, payload, retain=False, dirty_set=None):
        with self._lock:
            path = self._add_message_unlocked(topic, payload, retain)
            if dirty_set is not None:
                dirty_set.add(path)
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
        row = {
            "node": node,
            "depth": depth,
            "is_last": is_last_sibling,
            "segment": node.segment,
            "path": node.path(),
            "message_count": node.message_count,
            "retained_message_count": node.retained_message_count,
            "expanded": node.expanded,
            "has_children": bool(node.children),
            "highlight_until": node.highlight_until,
            "ancestors_last": ancestors_last,
        }
        rows.append(row)
        if not node.expanded:
            return
        children = sorted(node.children.items())
        new_ancestors_last = ancestors_last + [is_last_sibling]
        for i, (_, child) in enumerate(children):
            self._flatten(child, depth + 1, i == len(children) - 1, rows, new_ancestors_last)

    def get_node_by_row_index(self, index):
        rows = self.get_display_rows()
        if 0 <= index < len(rows):
            return rows[index]["node"]
        return None
    
    def get_parent_row_index(self, row_index):
        """Find the row index of the parent node, or -1 if not found."""
        rows = self.get_display_rows()
        if row_index <= 0 or row_index >= len(rows):
            return -1
        
        current_node = rows[row_index]["node"]
        parent_node = current_node.parent
        
        # If no parent or it's the root, not found
        if not parent_node or parent_node is self._root:
            return -1
        
        # Find parent by iterating backwards from current position
        parent_depth = rows[row_index]["depth"] - 1
        for i in range(row_index - 1, -1, -1):
            if rows[i]["depth"] == parent_depth and rows[i]["node"] is parent_node:
                return i
        return -1

    def expand(self, row_index):
        node = self.get_node_by_row_index(row_index)
        if node and node.children:
            with self._lock:
                node.expanded = True

    def collapse(self, row_index):
        node = self.get_node_by_row_index(row_index)
        if node:
            with self._lock:
                node.expanded = False

    def toggle_expand(self, row_index):
        node = self.get_node_by_row_index(row_index)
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
