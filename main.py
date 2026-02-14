"""
Entrypoint: argparse, locale, curses.wrapper.
"""
import argparse
import getpass
import locale
import sys

import curses

from app import main as app_main

DEFAULT_PORT = 1883


def parse_args():
    p = argparse.ArgumentParser(description="MQTT Scout - terminal MQTT explorer")
    p.add_argument("--host", "-H", help="MQTT broker host to connect to")
    p.add_argument("--port", "-p", type=int, default=DEFAULT_PORT, help="MQTT broker port")
    p.add_argument("--username", "-u", help="Username for broker authentication")
    p.add_argument("--password", "-P", help="Password (omit to be prompted if required)")
    return p.parse_args()


if __name__ == "__main__":
    locale.setlocale(locale.LC_ALL, "")
    args = parse_args()
    if args.host and args.username and args.password is None:
        try:
            args.password = getpass.getpass("Password: ")
        except (EOFError, KeyboardInterrupt):
            args.password = ""

    def run(stdscr):
        app_main(
            stdscr,
            connect_host=args.host,
            connect_port=args.port,
            connect_username=args.username,
            connect_password=args.password,
        )

    curses.wrapper(run)
