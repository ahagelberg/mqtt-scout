"""
Load and save MQTT connection sessions to ~/.config/mqtt-scout/sessions.json.
File is created with mode 0o600 (user-only access).
"""
import json
import os
import uuid

CONFIG_DIR_ENV = "MQTT_SCOUT_CONFIG_DIR"
DEFAULT_CONFIG_DIR = os.path.expanduser("~/.config/mqtt-scout")
SESSIONS_FILENAME = "sessions.json"
SESSION_FILE_MODE = 0o600


def _config_dir():
    return os.environ.get(CONFIG_DIR_ENV, DEFAULT_CONFIG_DIR)


def _sessions_path():
    return os.path.join(_config_dir(), SESSIONS_FILENAME)


def _ensure_config_dir():
    path = _config_dir()
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def load_sessions():
    path = _sessions_path()
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return []
    if not isinstance(data, list):
        return []
    return [dict_to_session(item) for item in data if isinstance(item, dict)]


def save_sessions(sessions, include_passwords=True):
    _ensure_config_dir()
    path = _sessions_path()
    data = [session_to_dict(s, include_password=include_passwords) for s in sessions]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    try:
        os.chmod(path, SESSION_FILE_MODE)
    except OSError:
        pass


class Session:
    def __init__(self, id_=None, name="", host="", port=1883, username="", password=None):
        self.id = id_ or str(uuid.uuid4())
        self.name = name
        self.host = host
        self.port = int(port)
        self.username = username or ""
        self.password = password

    def copy(self):
        return Session(
            id_=self.id,
            name=self.name,
            host=self.host,
            port=self.port,
            username=self.username,
            password=self.password,
        )


def session_to_dict(session, include_password=True):
    d = {
        "id": session.id,
        "name": session.name,
        "host": session.host,
        "port": session.port,
        "username": session.username,
    }
    if include_password and session.password is not None:
        d["password"] = session.password
    return d


def dict_to_session(d):
    return Session(
        id_=d.get("id"),
        name=d.get("name", ""),
        host=d.get("host", ""),
        port=d.get("port", 1883),
        username=d.get("username", "") or "",
        password=d.get("password"),
    )
