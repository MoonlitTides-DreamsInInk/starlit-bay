"""Common identifiers, errors and canonical encoding."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
class Denied(Exception):
    """No distinction between an absent object, inaccessible project or invalid reference."""


class Conflict(Exception):
    """The visible revision changed. Re-read before considering another action."""


class Uncertain(Exception):
    """A receipt was not delivered. Never replay the business action."""


def need(ok):
    if not ok:
        raise Denied()


def fresh(ok):
    if not ok:
        raise Conflict()


def uid():
    return secrets.token_hex(16)


def is_id(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{32}', value) is not None


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()
