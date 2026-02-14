"""
Thin wrapper around paho-mqtt: connect, subscribe '#', push messages to a bounded queue.
When queue is at or over limit, new messages are discarded.
"""
import queue
import threading
import logging

import paho.mqtt.client as mqtt

logging.basicConfig(filename='/tmp/mqtt-scout.log', level=logging.WARNING)
MAX_MESSAGE_QUEUE_SIZE = 50000


class MQTTClient:
    def __init__(self, message_queue):
        self._client = None
        self._queue = message_queue
        self._connected = threading.Event()
        self._stop = threading.Event()

    def connect(self, host, port=1883, username=None, password=None, use_tls=False):
        self._stop.clear()
        self._client = mqtt.Client(client_id="mqtt-scout")
        if username is not None:
            self._client.username_pw_set(username, password)
        if use_tls:
            self._client.tls_set()
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message
        self._client.on_disconnect = self._on_disconnect
        try:
            self._client.connect(host, port=port)
        except Exception:
            self._connected.clear()
            raise
        self._client.loop_start()

    def _on_connect(self, client, userdata, flags, rc):
        logging.info(f"_on_connect called with rc={rc}")
        if rc == 0:
            logging.info("Connection successful, subscribing to #")
            self._client.subscribe("#", qos=0)
            self._connected.set()
        else:
            logging.error(f"Connection failed with code {rc}")
            self._connected.clear()

    def _on_message(self, client, userdata, msg):
        if self._stop.is_set():
            return
        payload = msg.payload
        try:
            self._queue.put_nowait((msg.topic, payload, msg.retain))
        except queue.Full:
            logging.warning("Message queue full, discarding message")
            pass

    def _on_disconnect(self, client, userdata, rc):
        logging.info(f"_on_disconnect called with rc={rc}")
        self._connected.clear()

    def disconnect(self):
        self._stop.set()
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
            self._client = None

    def is_connected(self):
        return self._connected.is_set() if self._client else False

    def publish(self, topic, payload=None, qos=0, retain=False):
        if self._client and self._connected.is_set():
            self._client.publish(topic, payload=payload, qos=qos, retain=retain)


def create_message_queue():
    return queue.Queue(maxsize=MAX_MESSAGE_QUEUE_SIZE)
