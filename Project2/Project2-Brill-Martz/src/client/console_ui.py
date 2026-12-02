"""Console UI helpers for the bulletin board client.

Responsible only for formatting output to stdout.  All string assembly is
centralised here so the rest of the client does not contain any raw print
statements with presentation logic.
"""

from __future__ import annotations

import os
import queue
import select
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Callable

# Display timestamps use fixed UTC-05:00 and do not switch for daylight saving time.
_EST = timezone(timedelta(hours=-5), "EST")


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def _divider(char: str = "-", width: int = 60) -> str:
    return char * width


def _header(title: str) -> None:
    print(_divider())
    print(f"  {title}")
    print(_divider())


# ---------------------------------------------------------------------------
# Public output functions
# ---------------------------------------------------------------------------

def read_command(
    event_queue: queue.SimpleQueue[dict],
    event_handler: Callable[[dict], None],
) -> str:
    """Read a command while rendering network events above the active prompt."""
    if not sys.stdin.isatty():
        return input("> ")
    if os.name == "nt":
        return _read_windows_command(event_queue, event_handler)
    return _read_posix_command(event_queue, event_handler)


def _read_editable_line(
    event_queue: queue.SimpleQueue[dict],
    event_handler: Callable[[dict], None],
    read_key: Callable[[float], str | None],
) -> str:
    """Edit a command locally and redraw it after displaying queued events."""
    prompt = "> "
    buffer: list[str] = []
    cursor = 0
    _render_input(prompt, buffer, cursor)

    while True:
        while True:
            try:
                event = event_queue.get_nowait()
            except queue.Empty:
                break
            sys.stdout.write("\r\x1b[2K\n")
            event_handler(event)
            _render_input(prompt, buffer, cursor)

        key = read_key(0.05)
        if key is None:
            continue
        if key in ("\r", "\n"):
            sys.stdout.write("\r\n")
            sys.stdout.flush()
            return "".join(buffer)
        if key == "\x03":
            sys.stdout.write("\r\n")
            sys.stdout.flush()
            raise KeyboardInterrupt
        if key == "\x04":
            if not buffer:
                raise EOFError
            continue
        if key in ("\b", "\x7f"):
            if cursor:
                del buffer[cursor - 1]
                cursor -= 1
        elif key == "\x01":
            cursor = 0
        elif key == "\x05":
            cursor = len(buffer)
        elif key == "\x15":
            buffer.clear()
            cursor = 0
        elif key == "\x1b[D":
            cursor = max(0, cursor - 1)
        elif key == "\x1b[C":
            cursor = min(len(buffer), cursor + 1)
        elif key in ("\x1b[H", "\x1b[1~"):
            cursor = 0
        elif key in ("\x1b[F", "\x1b[4~"):
            cursor = len(buffer)
        elif key in ("\x1b[3~", "\x1b[P"):
            if cursor < len(buffer):
                del buffer[cursor]
        elif len(key) == 1 and key.isprintable():
            buffer.insert(cursor, key)
            cursor += 1
        _render_input(prompt, buffer, cursor)


def _render_input(prompt: str, buffer: list[str], cursor: int) -> None:
    text = "".join(buffer)
    sys.stdout.write("\r\x1b[2K" + prompt + text)
    # ANSI cursor movement uses terminal cells, not Unicode character count.
    cells_after_cursor = sum(_character_width(character) for character in buffer[cursor:])
    if cells_after_cursor:
        sys.stdout.write(f"\x1b[{cells_after_cursor}D")
    sys.stdout.flush()


def _character_width(character: str) -> int:
    if unicodedata.combining(character):
        return 0
    return 2 if unicodedata.east_asian_width(character) in ("W", "F") else 1


def _read_windows_command(
    event_queue: queue.SimpleQueue[dict],
    event_handler: Callable[[dict], None],
) -> str:
    import msvcrt

    restore_terminal = _enable_windows_virtual_terminal()

    def read_key(timeout: float) -> str | None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if msvcrt.kbhit():
                character = msvcrt.getwch()
                if character in ("\x00", "\xe0"):
                    code = msvcrt.getwch()
                    return {
                        "K": "\x1b[D",
                        "M": "\x1b[C",
                        "G": "\x1b[H",
                        "O": "\x1b[F",
                        "S": "\x1b[3~",
                    }.get(code)
                return character
            time.sleep(0.005)
        return None

    try:
        return _read_editable_line(event_queue, event_handler, read_key)
    finally:
        if restore_terminal is not None:
            restore_terminal()


def _enable_windows_virtual_terminal() -> Callable[[], None] | None:
    """Enable ANSI output when supported and return a callback to restore the mode."""
    import ctypes

    standard_output_handle = -11
    enable_virtual_terminal_processing = 0x0004
    kernel32 = ctypes.windll.kernel32
    kernel32.GetStdHandle.argtypes = [ctypes.c_ulong]
    kernel32.GetStdHandle.restype = ctypes.c_void_p
    kernel32.GetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)]
    kernel32.GetConsoleMode.restype = ctypes.c_int
    kernel32.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    kernel32.SetConsoleMode.restype = ctypes.c_int
    output_handle = kernel32.GetStdHandle(standard_output_handle)
    original_mode = ctypes.c_uint()
    if not kernel32.GetConsoleMode(output_handle, ctypes.byref(original_mode)):
        return None
    enabled_mode = original_mode.value | enable_virtual_terminal_processing
    if not kernel32.SetConsoleMode(output_handle, enabled_mode):
        return None
    return lambda: kernel32.SetConsoleMode(output_handle, original_mode.value)


def _read_posix_command(
    event_queue: queue.SimpleQueue[dict],
    event_handler: Callable[[dict], None],
) -> str:
    """Temporarily use cbreak mode so input and queued events can be interleaved."""
    import termios
    import tty

    input_fd = sys.stdin.fileno()
    original_mode = termios.tcgetattr(input_fd)

    def read_key(timeout: float) -> str | None:
        ready, _, _ = select.select([input_fd], [], [], timeout)
        if not ready:
            return None
        first_byte = os.read(input_fd, 1)
        # Read the remaining bytes of a UTF-8 character before decoding it.
        character_width = (
            1 if first_byte[0] < 0x80 else
            2 if first_byte[0] & 0xE0 == 0xC0 else
            3 if first_byte[0] & 0xF0 == 0xE0 else
            4 if first_byte[0] & 0xF8 == 0xF0 else
            1
        )
        character_bytes = bytearray(first_byte)
        while len(character_bytes) < character_width:
            character_bytes.extend(os.read(input_fd, character_width - len(character_bytes)))
        character = character_bytes.decode("utf-8")
        if character != "\x1b":
            return character

        sequence = ""
        while True:
            ready, _, _ = select.select([input_fd], [], [], 0.01)
            if not ready:
                break
            sequence += os.read(input_fd, 1).decode("ascii")
            if sequence and sequence[-1].isalpha():
                break
        return "\x1b" + sequence

    tty.setcbreak(input_fd)
    try:
        return _read_editable_line(event_queue, event_handler, read_key)
    finally:
        termios.tcsetattr(input_fd, termios.TCSADRAIN, original_mode)


def show_info(message: str) -> None:
    print(f"[info] {message}")


def show_error(message: str) -> None:
    print(f"[error] {message}", file=sys.stderr)


def show_welcome() -> None:
    _header("Bulletin Board Client")
    print("  Type %connect <host> [port] to get started.")
    print("  Type %exit to quit.\n")


def show_connected(host: str, port: int, username: str) -> None:
    print(f"[info] Connected to {host}:{port} as '{username}'")
    print("[info] Type %help to see all available commands.")


def show_help() -> None:
    _header("Available Commands")
    rows = [
        # (command,                        description)
        ("%connect <host> [port]",         "Connect to the bulletin board server (default port 5000)"),
        ("%join",                          "Join the separate public message board"),
        ('%post "<subject>" <content>',    "Post to the public board; quote multi-word subjects"),
        ("%users",                         "List users on the public board"),
        ("%leave",                         "Leave the public board"),
        ("%message <id>",                  "Retrieve the full content of a public message"),
        ("",                               ""),
        ("%groups",                        "List private groups again (also shown after registration)"),
        ("%groupjoin <group>",             "Join a private group by ID or name"),
        ('%grouppost <group> "<subject>" <content>', "Post to a private group; quote multi-word subjects"),
        ("%groupusers <group>",            "List users in a private group"),
        ("%groupleave <group>",            "Leave a private group"),
        ("%groupmessage <group> <id>",     "Retrieve the full content of a group message"),
        ("",                               ""),
        ("%help",                          "Show this help message"),
        ("%exit",                          "Disconnect from the server and quit"),
    ]
    cmd_width = max(len(cmd) for cmd, _ in rows) + 2
    for cmd, description in rows:
        if cmd == "":
            print()
            continue
        print(f"  {cmd:<{cmd_width}} {description}")
    print()


def show_disconnected() -> None:
    print("[info] Disconnected from server")


def show_server_error(payload: dict, hint: str | None = None) -> None:
    code = payload.get("code", "UNKNOWN")
    message = payload.get("message", "")
    print(f"[server error] {code}: {message}", file=sys.stderr)
    if hint:
        print(f"[hint] {hint}", file=sys.stderr)


def format_post_date(value: str) -> str:
    """Render a server UTC timestamp in fixed EST for console display."""
    if value == "?":
        return value
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError("timestamp has no timezone")
    except ValueError:
        return f"{value} (invalid timestamp)"
    return timestamp.astimezone(_EST).strftime("%m/%d/%Y, %I:%M %p EST")


def show_groups(groups: list[dict]) -> None:
    _header("Available Private Groups")
    print("  Use %groupjoin to join a private group; %join joins the separate public board.")
    for group in groups:
        print(f"  {group['id']:>2}. {group['name']}")
    print()


def show_users(board: str, users: list[str]) -> None:
    _header(f"Users on '{board}'")
    if users:
        for user in users:
            print(f"  - {user}")
    else:
        print("  (no users)")
    print()


def show_join(payload: dict) -> None:
    board = payload.get("board", "?")
    users = payload.get("users", [])
    messages = payload.get("messages", [])
    _header(f"Joined '{board}'")
    print(f"  Members: {', '.join(users) if users else '(none)'}")
    if messages:
        print(f"\n  Last {len(messages)} message(s) on this board:")
        show_message_summaries(messages)
    print()


def show_left(payload: dict) -> None:
    board = payload.get("board", "?")
    users = payload.get("users", [])
    remaining = ", ".join(users) if users else "(none)"
    print(f"[info] Left '{board}'. Remaining members: {remaining}")


def show_post_ack(payload: dict) -> None:
    board = payload.get("board", "?")
    mid = payload.get("messageId", "?")
    subject = payload.get("subject", "?")
    date = format_post_date(payload.get("postDate", "?"))
    print(f"[posted] board='{board}' id={mid} subject='{subject}' at {date}")


def show_message_summaries(summaries: list[dict]) -> None:
    """Print message summaries in the required format: ID | Sender | Date | Subject."""
    if not summaries:
        print("  (no messages)")
        return
    print(f"  {'ID':<6} {'Sender':<16} {'Post Date':<26} Subject")
    print("  " + _divider("-", 70))
    for msg in summaries:
        mid = str(msg.get("id", "?"))
        sender = str(msg.get("sender", "?"))
        date = format_post_date(str(msg.get("postDate", "?")))
        subject = str(msg.get("subject", "?"))
        print(f"  {mid:<6} {sender:<16} {date:<26} {subject}")


def show_message_detail(payload: dict) -> None:
    _header(f"Message {payload.get('id', '?')}")
    print(f"  Sender  : {payload.get('sender', '?')}")
    print(f"  Date    : {format_post_date(payload.get('postDate', '?'))}")
    print(f"  Subject : {payload.get('subject', '?')}")
    print()
    print(f"  {payload.get('content', '')}")
    print()


# ---------------------------------------------------------------------------
# Event display (called by the terminal-owning thread)
# ---------------------------------------------------------------------------

def show_event(event: dict) -> None:
    """Format and print a push event from the server."""
    event_type = event.get("type", "UNKNOWN")
    board = event.get("board", "?")

    if event_type == "USER_JOINED":
        user = event.get("user", "?")
        users = event.get("users", [])
        print(f"[event] '{user}' joined '{board}'.  Members: {', '.join(users)}")
    elif event_type == "USER_LEFT":
        user = event.get("user", "?")
        users = event.get("users", [])
        print(f"[event] '{user}' left '{board}'.  Remaining: {', '.join(users) or '(none)'}")
    elif event_type == "GROUP_JOINED":
        user = event.get("user", "?")
        users = event.get("users", [])
        print(f"[event] '{user}' joined group '{board}'.  Members: {', '.join(users)}")
    elif event_type == "GROUP_LEFT":
        user = event.get("user", "?")
        users = event.get("users", [])
        print(f"[event] '{user}' left group '{board}'.  Remaining: {', '.join(users) or '(none)'}")
    elif event_type == "MESSAGE_POSTED":
        mid = event.get("messageId", "?")
        sender = event.get("sender", "?")
        subject = event.get("subject", "?")
        date = format_post_date(event.get("postDate", "?"))
        print(f"[new message] board='{board}' id={mid} sender='{sender}' "
              f"subject='{subject}' at {date}")
    elif event_type == "_DISCONNECTED":
        # Synthetic internal event from the receiver thread.
        print("[info] Server connection closed unexpectedly")
    else:
        print(f"[event] {event_type} on '{board}': {event}")
