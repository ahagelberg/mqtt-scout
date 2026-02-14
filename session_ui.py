"""
Session list and session form UI (curses): pick connection, new, edit, delete.
Dialog-style form with Tab/arrow navigation and Save/Discard buttons.
"""
import curses

from session_store import Session, load_sessions, save_sessions
from ui.layout import init_colors, COLOR_PAIR_DEFAULT, COLOR_PAIR_BORDER, COLOR_PAIR_SELECTION

SESSION_LIST_HINT = " Enter:Connect  N:New  E:Edit  D:Delete  F10:Quit "
ESCAPE_SEQUENCE_TIMEOUT_MS = 50
DIALOG_MIN_WIDTH = 50
DIALOG_FIELD_WIDTH = 36
BUTTON_SAVE = " Save "
BUTTON_DISCARD = " Discard "
FORM_HINT = " Tab/Up/Down:Move  Enter:Save or Discard "


def _get_key_no_escape_quit(stdscr):
    ch = stdscr.getch()
    if ch == 27:
        stdscr.timeout(ESCAPE_SEQUENCE_TIMEOUT_MS)
        next_ch = stdscr.getch()
        if next_ch == -1:
            stdscr.timeout(-1)
            return 27
        while next_ch != -1:
            next_ch = stdscr.getch()
        stdscr.timeout(-1)
        return -1
    return ch


def prompt_password(stdscr, prompt="Password: "):
    rows, cols = stdscr.getmaxyx()
    y = max(0, rows // 2 - 1)
    x = max(0, (cols - len(prompt) - 40) // 2)
    stdscr.clear()
    init_colors()
    stdscr.addstr(y, x, prompt, curses.color_pair(COLOR_PAIR_DEFAULT))
    curses.noecho()
    curses.curs_set(1)
    try:
        buf = []
        px = x + len(prompt)
        while True:
            ch = stdscr.getch()
            if ch in (ord("\n"), ord("\r")):
                break
            if ch == curses.KEY_BACKSPACE or ch == 127:
                if buf:
                    buf.pop()
                    stdscr.addstr(y, px + len(buf), " ")
                    stdscr.move(y, px + len(buf))
            elif 32 <= ch < 256:
                buf.append(chr(ch))
                stdscr.addch(y, px + len(buf) - 1, ord("*"))
        return "".join(buf)
    finally:
        curses.noecho()
        curses.curs_set(0)


def run_session_form(stdscr, session=None):
    if session is None:
        session = Session()
    init_colors()
    stdscr.keypad(True)
    rows, cols = stdscr.getmaxyx()
    dlg_w = min(DIALOG_MIN_WIDTH + DIALOG_FIELD_WIDTH, cols - 4)
    dlg_h = 14
    dlg_y = max(0, (rows - dlg_h) // 2)
    dlg_x = max(0, (cols - dlg_w) // 2)
    field_w = min(DIALOG_FIELD_WIDTH, dlg_w - 14)
    labels = ("Name:", "Host:", "Port:", "Username:", "Password:", "Store pwd? (y/n):")
    values = [
        session.name,
        session.host,
        str(session.port),
        session.username,
        session.password or "",
        "y" if session.password else "n",
    ]
    cursor_pos = [len(values[0]), len(values[1]), len(values[2]), len(values[3]), len(values[4]), len(values[5])]
    hidden = [False, False, False, False, True, False]
    max_label_len = max(len(l) for l in labels)
    field_start_x = 2 + max_label_len + 1
    actual_field_w = min(field_w, dlg_w - 2 - field_start_x)
    max_len = [actual_field_w, actual_field_w, 6, actual_field_w, actual_field_w, 3]
    focus = 0
    num_fields = 6
    save_btn_x = dlg_x + 2
    discard_btn_x = dlg_x + dlg_w - 2 - len(BUTTON_DISCARD)
    btn_y = dlg_y + dlg_h - 2

    def clamp_pos():
        if focus < num_fields:
            cursor_pos[focus] = max(0, min(cursor_pos[focus], len(values[focus])))

    def draw_dialog():
        stdscr.clear()
        for r in range(dlg_h):
            stdscr.addstr(dlg_y + r, dlg_x, " " * dlg_w, curses.color_pair(COLOR_PAIR_BORDER))
        stdscr.addstr(dlg_y, dlg_x, "\u250c" + "\u2500" * (dlg_w - 2) + "\u2510", curses.color_pair(COLOR_PAIR_BORDER))
        title_text = " New / Edit connection "
        pad = (dlg_w - 2 - len(title_text)) // 2
        stdscr.addstr(dlg_y + 1, dlg_x, "\u2502" + " " * (dlg_w - 2) + "\u2502", curses.color_pair(COLOR_PAIR_BORDER))
        stdscr.addstr(dlg_y + 1, dlg_x + 1 + max(0, pad), title_text, curses.color_pair(COLOR_PAIR_DEFAULT))
        stdscr.addstr(dlg_y + 2, dlg_x, "\u2502" + " " * (dlg_w - 2) + "\u2502", curses.color_pair(COLOR_PAIR_BORDER))
        for i in range(num_fields):
            y = dlg_y + 3 + i
            stdscr.addstr(y, dlg_x, "\u2502 ", curses.color_pair(COLOR_PAIR_BORDER))
            stdscr.addstr(y, dlg_x + 2, labels[i], curses.color_pair(COLOR_PAIR_DEFAULT))
            fx = dlg_x + field_start_x
            attr = curses.color_pair(COLOR_PAIR_SELECTION) if focus == i else curses.color_pair(COLOR_PAIR_DEFAULT)
            display = (values[i][:actual_field_w] + " " * actual_field_w)[:actual_field_w]
            if hidden[i] and values[i]:
                display = "*" * min(len(values[i]), actual_field_w) + " " * (actual_field_w - min(len(values[i]), actual_field_w))
                display = display[:actual_field_w]
            stdscr.addstr(y, fx, display, attr)
            stdscr.addstr(y, dlg_x + dlg_w - 2, " \u2502", curses.color_pair(COLOR_PAIR_BORDER))
        stdscr.addstr(dlg_y + 3 + num_fields, dlg_x, "\u2502" + " " * (dlg_w - 2) + "\u2502", curses.color_pair(COLOR_PAIR_BORDER))
        save_attr = curses.color_pair(COLOR_PAIR_SELECTION) if focus == num_fields else curses.color_pair(COLOR_PAIR_DEFAULT)
        discard_attr = curses.color_pair(COLOR_PAIR_SELECTION) if focus == num_fields + 1 else curses.color_pair(COLOR_PAIR_DEFAULT)
        stdscr.addstr(btn_y, dlg_x, "\u2502" + " " * (dlg_w - 2) + "\u2502", curses.color_pair(COLOR_PAIR_BORDER))
        stdscr.addstr(btn_y, save_btn_x, BUTTON_SAVE, save_attr)
        stdscr.addstr(btn_y, discard_btn_x, BUTTON_DISCARD, discard_attr)
        stdscr.addstr(dlg_y + dlg_h - 1, dlg_x, "\u2514" + "\u2500" * (dlg_w - 2) + "\u2518", curses.color_pair(COLOR_PAIR_BORDER))
        hint_y = dlg_y + dlg_h
        if hint_y < rows:
            stdscr.addstr(hint_y, dlg_x, FORM_HINT[:dlg_w], curses.color_pair(COLOR_PAIR_DEFAULT))
        if focus < num_fields:
            fx = dlg_x + field_start_x
            curses.curs_set(1)
            stdscr.move(dlg_y + 3 + focus, fx + min(cursor_pos[focus], len(values[focus])))
        else:
            curses.curs_set(0)
        stdscr.refresh()

    while True:
        clamp_pos()
        draw_dialog()
        ch = _get_key_no_escape_quit(stdscr)
        if ch == -1:
            continue
        if focus < num_fields:
            if ch == curses.KEY_DOWN:
                focus = min(focus + 1, num_fields + 1)
            elif ch == curses.KEY_UP:
                focus = max(0, focus - 1)
            elif ch == ord("\t"):
                focus = min(focus + 1, num_fields + 1)
            elif ch == 353:
                focus = max(0, focus - 1)
            elif ch in (ord("\n"), ord("\r")):
                if focus < num_fields - 1:
                    focus += 1
                else:
                    focus = num_fields
            elif ch == 27 or ch == ord("q") or ch == ord("Q"):
                return None
                if cursor_pos[focus] > 0:
                    values[focus] = values[focus][: cursor_pos[focus] - 1] + values[focus][cursor_pos[focus]:]
                    cursor_pos[focus] -= 1
            elif ch == curses.KEY_LEFT and cursor_pos[focus] > 0:
                cursor_pos[focus] -= 1
            elif ch == curses.KEY_RIGHT and cursor_pos[focus] < len(values[focus]):
                cursor_pos[focus] += 1
            elif 32 <= ch < 256:
                if len(values[focus]) < max_len[focus]:
                    values[focus] = values[focus][:cursor_pos[focus]] + chr(ch) + values[focus][cursor_pos[focus]:]
                    cursor_pos[focus] += 1
        else:
            if ch in (ord("\t"), curses.KEY_RIGHT):
                focus = num_fields + 1 if focus == num_fields else num_fields
            elif ch == 353 or ch == curses.KEY_LEFT:
                focus = num_fields if focus == num_fields + 1 else num_fields
            elif ch in (curses.KEY_UP, curses.KEY_DOWN):
                focus = num_fields - 1
            elif ch in (ord("\n"), ord("\r")):
                if focus == num_fields:
                    session.name = values[0]
                    session.host = values[1]
                    try:
                        session.port = int(values[2]) if values[2] else 1883
                    except ValueError:
                        session.port = 1883
                    session.username = values[3]
                    session.password = values[4] if values[4] else None
                    if values[5].strip().lower() not in ("y", "yes"):
                        session.password = None
                    if session.host:
                        stdscr.clear()
                        return session
                else:
                    stdscr.clear()
                    return None
            elif ch == 27 or ch == ord("q") or ch == ord("Q"):
                return None
    return None


def run_session_list(stdscr):
    init_colors()
    stdscr.keypad(True)
    sessions = load_sessions()
    selected = 0
    stdscr.timeout(-1)
    while True:
        stdscr.clear()
        rows, cols = stdscr.getmaxyx()
        title = " MQTT Scout - Select connection "
        stdscr.addstr(0, max(0, (cols - len(title)) // 2), title, curses.color_pair(COLOR_PAIR_DEFAULT))
        list_start = 2
        items = []
        for i, s in enumerate(sessions):
            label = (s.name or s.host or "Unnamed") + " (" + s.host + ")"
            items.append(("session", s, label))
        items.append(("new", None, "New connection..."))
        for i, (kind, obj, label) in enumerate(items):
            attr = curses.color_pair(COLOR_PAIR_SELECTION) if i == selected else curses.color_pair(COLOR_PAIR_DEFAULT)
            try:
                stdscr.addstr(list_start + i, 2, label[: cols - 4], attr)
            except curses.error:
                pass
        hint_y = rows - 1
        try:
            stdscr.addstr(hint_y, 0, SESSION_LIST_HINT[:cols], curses.color_pair(COLOR_PAIR_DEFAULT))
        except curses.error:
            pass
        stdscr.refresh()
        ch = _get_key_no_escape_quit(stdscr)
        if ch == -1:
            continue
        if ch == curses.KEY_UP and selected > 0:
            selected -= 1
        elif ch == curses.KEY_DOWN and selected < len(items) - 1:
            selected += 1
        elif ch in (ord("\n"), ord("\r")):
            kind, obj, _ = items[selected]
            if kind == "new":
                new_s = run_session_form(stdscr, None)
                if new_s and new_s.host:
                    sessions.append(new_s)
                    save_sessions(sessions)
                    selected = len(sessions) - 1
            else:
                session = obj
                if session.username and session.password is None:
                    session.password = prompt_password(stdscr, "Password for " + (session.name or session.host) + ": ")
                return (session.host, session.port, session.username, session.password)
        elif ch == ord("n") or ch == ord("N"):
            new_s = run_session_form(stdscr, None)
            if new_s and new_s.host:
                sessions.append(new_s)
                save_sessions(sessions)
                selected = len(sessions) - 1
        elif ch == ord("e") or ch == ord("E"):
            if items[selected][0] == "session":
                session = items[selected][1]
                edited = run_session_form(stdscr, session.copy())
                if edited and edited.host:
                    sessions[selected] = edited
                    save_sessions(sessions)
        elif ch == ord("d") or ch == ord("D"):
            if items[selected][0] == "session":
                sessions.pop(selected)
                save_sessions(sessions)
                if selected >= len(sessions):
                    selected = max(0, len(sessions) - 1)
        elif ch == 27 or ch == curses.KEY_F10 or ch == ord("q") or ch == ord("Q"):
            return None
    return None
