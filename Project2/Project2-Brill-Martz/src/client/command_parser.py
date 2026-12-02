"""Command parser for the bulletin board client.

Parses raw user input into (command, args) tuples, validates argument counts,
and raises descriptive errors for missing or malformed inputs.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from typing import List, Optional


# ---------------------------------------------------------------------------
# Command definitions
# ---------------------------------------------------------------------------

# Maps the command keyword (lowercase, without %) to (min_args, max_args, usage)
# where args are the positional tokens after the keyword.  -1 means unlimited.
_COMMANDS: dict[str, tuple[int, int, str]] = {
    "connect":      (1, 2, "%connect <host> [port]"),
    "join":         (0, 0, "%join"),
    "post":         (2, -1, '%post "<subject>" <content>'),
    "users":        (0, 0, "%users"),
    "leave":        (0, 0, "%leave"),
    "message":      (1, 1, "%message <message-id>"),
    "help":         (0, 0, "%help"),
    "groups":       (0, 0, "%groups"),
    "groupjoin":    (1, 1, "%groupjoin <group-id-or-name>"),
    "grouppost":    (3, -1, '%grouppost <group-id-or-name> "<subject>" <content>'),
    "groupusers":   (1, 1, "%groupusers <group-id-or-name>"),
    "groupleave":   (1, 1, "%groupleave <group-id-or-name>"),
    "groupmessage": (2, 2, "%groupmessage <group-id-or-name> <message-id>"),
    "exit":         (0, 0, "%exit"),
}


@dataclass
class ParsedCommand:
    """A successfully parsed user command."""
    name: str           # e.g. "post"
    args: List[str]     # positional tokens after the command keyword


class CommandError(ValueError):
    """Raised when input does not match any known command or is missing arguments."""


def parse(raw: str) -> ParsedCommand:
    """Parse a raw input line into a ParsedCommand.

    Rules:
    - Input must start with '%'.
    - The first token (lowercased) is the command keyword.
    - Quoted tokens can contain spaces. For commands with a free-form content
      tail, the remaining tokens are joined with spaces. Quote multi-word post
      subjects to distinguish them from message content:
        %post "A multi-word subject" rest of line is content
        %grouppost general "A multi-word subject" rest of line is content

    Raises:
        CommandError: for unknown commands or wrong argument counts.
    """
    stripped = raw.strip()
    if not stripped.startswith("%"):
        raise CommandError("Commands must start with '%'")

    command_parts = stripped.split(None, 1)
    keyword = command_parts[0][1:].lower()  # strip '%', lowercase
    remainder = command_parts[1] if len(command_parts) == 2 else ""

    spec = _COMMANDS.get(keyword)
    if spec is None:
        raise CommandError(
            f"Unknown command '%{keyword}'.  "
            f"Available: {', '.join('%' + k for k in _COMMANDS)}"
        )

    min_args, max_args, usage = spec
    if max_args == -1:
        # Parse only the positional fields before the raw content tail. Keeping
        # that tail untouched preserves apostrophes and other user-entered text.
        fixed_count = min_args - 1   # all but the last free-form field
        leading = []
        cursor = 0
        for _ in range(fixed_count):
            token, cursor = _read_argument(remainder, cursor)
            if token is None:
                raise CommandError(f"Too few arguments.  Usage: {usage}")
            leading.append(token)
        tail = remainder[cursor:].strip()
        if not tail:
            raise CommandError(f"Too few arguments.  Usage: {usage}")
        args = leading + [tail]
    else:
        try:
            tokens = shlex.split(stripped, posix=True)
        except ValueError as exc:
            raise CommandError(f"Invalid quoting: {exc}") from exc
        args = tokens[1:]
        if len(args) < min_args:
            raise CommandError(f"Too few arguments.  Usage: {usage}")
        if len(args) > max_args:
            raise CommandError(f"Too many arguments.  Usage: {usage}")

    return ParsedCommand(name=keyword, args=args)


def _read_argument(text: str, start: int) -> tuple[str | None, int]:
    """Read one positional argument, allowing a quoted value to contain spaces."""
    cursor = start
    while cursor < len(text) and text[cursor].isspace():
        cursor += 1
    if cursor == len(text):
        return None, cursor

    quote = text[cursor] if text[cursor] in {"'", '"'} else None
    if quote is None:
        end = cursor
        while end < len(text) and not text[end].isspace():
            end += 1
        return text[cursor:end], end

    end = cursor + 1
    value = []
    while end < len(text):
        character = text[end]
        if character == quote:
            return "".join(value), end + 1
        if character == "\\" and end + 1 < len(text) and text[end + 1] == quote:
            value.append(quote)
            end += 2
            continue
        value.append(character)
        end += 1
    raise CommandError("Invalid quoting: unterminated quoted argument")
