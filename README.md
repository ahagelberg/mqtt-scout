# MQTT Scout

Terminal-based MQTT tool heavily inspired by the excellent tool MQTT Explorer. MQTT Scout allows for visualising all topics and messages on an MQTT server using an ncurses interface in the terminal. Very useful for analysing MQTT traffic, debugging programs and systems using MQTT etc.

## Requirements

- Python 3.8+
- paho-mqtt >= 2.0
- Terminal with UTF-8 support

## Install

```bash
pip install -r requirements.txt
```

## Run

- **With session list** (no args): stored connections and New/Edit/Delete.

  ```bash
  mqtt-scout
  ```

- **Direct connect** (skip session list):

  ```bash
  mqtt-scout --host broker.example.com [--port 1883] [--username u] [--password p]
  ```

  If `--username` is set and `--password` is omitted, you are prompted for the password.

## Keys

- **Tab** – Switch focus: tree → topic info → publish
- **Ctrl+P** – Publish (topic + payload)
- **↑/↓** – Move in tree
- **←/→/Enter** – Collapse / expand node
- **F10 / Escape** – Quit

Sessions are stored in `~/.config/mqtt-scout/sessions.json` (mode 0600). You can choose whether to store the password per connection.
