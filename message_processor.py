"""
Processing thread: reads from the message queue, updates the topic tree, and adds
changed topics to a dirty set. All updates are done under the tree's lock.
"""
import threading
import queue
import logging

logging.basicConfig(filename='/tmp/mqtt-scout.log', level=logging.WARNING)

def run_processing_loop(msg_queue, topic_tree, dirty_set, stop_event):
    logging.info("Starting message processing loop")
    while not stop_event.is_set():
        try:
            item = msg_queue.get(timeout=0.1)
        except queue.Empty:
            continue
        if item is None:
            break
        topic, payload, retain = item[0], item[1], item[2] if len(item) > 2 else False
        # add_message already acquires the lock, so we don't need to acquire it here
        topic_tree.add_message(topic, payload, retain=retain, dirty_set=dirty_set)
