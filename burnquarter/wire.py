"""Turns the server's binary packets into the lines of docs/messages.md, and command lines
into packets.

A packet is a 4-byte little-endian length and a payload. A server payload holds the messages
of one tick; a client payload is one command. schema.txt lists the layout of every message.
"""
from __future__ import annotations

import json
import os
import struct

MAX_PAYLOAD = 1 << 20
_FIRST_SIZED = 0x20  # Server messages from this opcode on say how long they are.


def read_lines(stream):
    """Yields every message of a binary file object (sock.makefile("rb")) until it ends."""
    while True:
        header = stream.read(4)
        if len(header) < 4:
            return
        size = int.from_bytes(header, "little")
        if size > MAX_PAYLOAD:
            raise ValueError(f"not a packet: {header!r} (does the server speak another protocol version?)")
        payload = stream.read(size)
        if len(payload) < size:
            return
        yield from lines(payload)


def lines(payload: bytes):
    """Yields the messages of one server payload as text lines."""
    at = 0
    while at < len(payload):
        op, at = payload[at], at + 1
        end = None
        if op >= _FIRST_SIZED:
            size, at = _uv(payload, at)
            end = at + size
        if op not in _SERVER:
            if end is None:
                raise ValueError(f"unknown message {op}")
            at = end  # A message this kit does not know yet.
            continue
        keyword, fields = _SERVER[op]
        if keyword == "POS":
            texts, at = _positions(payload, at)
            yield from texts
            continue
        words = [keyword]
        at = _read(fields, payload, at, words)
        if end is not None and at != end:
            raise ValueError(f"{keyword} does not fit its layout")
        yield " ".join(words) + "\n"


def packet(line: str) -> bytes:
    """The packet of one command line, such as "MOVE 1.5 2 101 102"."""
    keyword, *words = line.split()
    if keyword not in _COMMANDS:
        raise ValueError(f"unknown command: {line}")
    op, fields = _COMMANDS[keyword]
    try:
        payload = _write(fields, words)
    except (ValueError, OverflowError) as problem:
        raise ValueError(f"malformed command: {line}") from problem
    return struct.pack("<IB", len(payload) + 1, op) + payload


# ── reading ──

def _uv(data: bytes, at: int):
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, at
        shift += 7


def _zigzag(data: bytes, at: int):
    value, at = _uv(data, at)
    return (value >> 1) ^ -(value & 1), at


_FLOAT = struct.Struct("<f")
_POSITION = struct.Struct("<hh")


def _positions(data, at):
    count, at = _uv(data, at)
    texts, ident = [], 0
    for _ in range(count):
        step, at = _zigzag(data, at)
        ident += step
        x, z = _POSITION.unpack_from(data, at)
        at += 4
        texts.append(f"POS {ident} {x / 100:.2f} {z / 100:.2f}\n")
    return texts, at


def _read(fields, data, at, words) -> int:
    """Appends the text of the fields to words and returns where they end."""
    for typ, inner, optional in fields:
        if typ == "u":
            value, at = _uv(data, at)
            if value or not optional:
                words.append(str(value))
        elif typ == "f":
            words.append(f"{_FLOAT.unpack_from(data, at)[0]:.7g}")
            at += 4
        elif typ == "i":
            value, at = _zigzag(data, at)
            words.append(str(value))
        elif typ in ("b", "u8"):
            words.append(str(data[at]))
            at += 1
        elif typ == "{":
            word, hidden, more = inner[data[at]]
            if not hidden:
                words.append(word)
            at = _read(more, data, at + 1, words)
        elif typ in ("s", "q"):
            size, at = _uv(data, at)
            text = data[at:at + size].decode("utf-8")
            at += size
            words.append(text if typ == "s" else json.dumps(text, ensure_ascii=False).replace(" ", "\\u0020"))
        else:  # A list.
            count, at = _uv(data, at)
            if typ == "#[":
                words.append(str(count))
            for _ in range(count):
                entry = []
                at = _read(inner, data, at, entry)
                words.extend([":".join(entry)] if typ == "<" else entry)
    return at


# ── writing (what commands use) ──

def _put_uv(value: int) -> bytes:
    if not 0 <= value < 1 << 32:
        raise ValueError(value)
    out = bytearray()
    while value >= 0x80:
        out.append(value & 0x7F | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _write(fields, words):
    """The bytes of the words. A ValueError when they are not these fields."""
    if not fields:
        if words:
            raise ValueError(words)
        return b""
    (typ, inner, optional), rest = fields[0], fields[1:]
    if typ == "{":
        for i, (word, hidden, more) in enumerate(inner):
            if hidden or words[:1] == [word]:
                try:
                    return bytes([i]) + _write(more + rest, words if hidden else words[1:])
                except ValueError:
                    pass
        raise ValueError(words)
    if typ == "[":  # Units, always at the end.
        return _put_uv(len(words)) + b"".join(_put_uv(int(word)) for word in words)
    if not words:
        if not optional:
            raise ValueError("a field is missing")
        words = ["0"]
    word = words[0]
    if typ == "u":
        value = _put_uv(int(word))
    elif typ == "i":
        value = _put_uv(int(word) * 2 if int(word) >= 0 else -int(word) * 2 - 1)
    elif typ == "f":
        value = _FLOAT.pack(float(word))
    elif typ == "b":
        value = bytes([("0", "1").index(word)])
    else:
        value = _put_uv(len(word.encode("utf-8"))) + word.encode("utf-8")
    return value + _write(rest, words[1:])


# ── schema.txt ──

def _parse_fields(text: str, at: int, closing: str):
    """Fields as (type, inner, optional) up to a closing character, and where that is."""
    fields = []
    while True:
        while text[at:at + 1] == " ":
            at += 1
        if at == len(text) or text[at] in closing:
            return fields, at
        at = text.index(":", at) + 1  # The name is for people.
        for opening, end in (("#[", "]"), ("[", "]"), ("<", ">")):
            if text.startswith(opening, at):
                inner, at = _parse_fields(text, at + len(opening), end)
                fields.append((opening, inner, False))
                at += 1
                break
        else:
            if text[at] == "{":
                options = []
                while text[at] != "}":
                    start = at = at + 1
                    while text[at] not in " |}":
                        at += 1
                    word = text[start:at]
                    inner, at = _parse_fields(text, at, "|}")
                    options.append((word.lstrip("~"), word.startswith("~"), inner))
                fields.append(("{", options, False))
                at += 1
                continue
            start = at
            while at < len(text) and text[at] not in " |}]>":
                at += 1
            fields.append((text[start:at].rstrip("?"), None, text[at - 1] == "?"))


def _load_schema():
    sections = {"[server]": {}, "[client]": {}}
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.txt"), encoding="utf-8") as f:
        for line in f.read().splitlines():
            if line in sections:
                section = sections[line]
            elif line and not line.startswith("#"):
                op, keyword, *rest = line.split(" ", 2)
                section[int(op)] = (keyword, _parse_fields(rest[0] if rest else "", 0, "")[0])
    return sections["[server]"], {keyword: (op, fields) for op, (keyword, fields) in sections["[client]"].items()}


_SERVER, _COMMANDS = _load_schema()
