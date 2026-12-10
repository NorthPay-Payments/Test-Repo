"""Send one request to the API under test, on this machine only (written by Team 3, not by a model).

The Tester copies this file into the sandbox as ``tests/tester_http.py``, so generated tests can
send headers (NP-102's ``Idempotency-Key``) without importing ``http.client``: generated tests may
never import network modules, and the project's own helper may not take headers.

    from tester_http import send
    status, headers, body = send(self.port, "POST", "/payments", {"amount": 10},
                                 headers={"Idempotency-Key": "key-1"})

The host is always 127.0.0.1. ``body`` is the decoded JSON reply, or the text when it is not JSON.
``headers`` maps lower-case header names to values.
"""

import http.client as _http_client
import json as _json
import re as _re

_HOST = "127.0.0.1"
_TIMEOUT = 10
_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
_PATH = _re.compile(r"/[\x21-\x7e]*")  # an origin-form path: printable, no spaces or line breaks
_HEADER_NAME = _re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]+")  # an RFC 9110 token
_MAX_HEADERS = 20
_MAX_HEADER_VALUE = 8192


def send(port, method, path, payload=None, headers=None):
    """Send one request to 127.0.0.1:port; returns (status, headers, body)."""
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("port must be the test server's port number (self.port)")
    if method not in _METHODS:
        raise ValueError(f"method must be one of {sorted(_METHODS)}")
    if not isinstance(path, str) or not _PATH.fullmatch(path) or path.startswith("//"):
        raise ValueError("path must start with a single / and have no spaces or line breaks")
    sent = {}
    if headers is not None:
        if not isinstance(headers, dict) or len(headers) > _MAX_HEADERS:
            raise ValueError(f"headers must be a dict of at most {_MAX_HEADERS} names and values")
        for name, value in headers.items():
            if not isinstance(name, str) or not _HEADER_NAME.fullmatch(name):
                raise ValueError(f"invalid header name: {name!r}")
            if name.lower() == "host":
                raise ValueError("the Host header is fixed")
            if not isinstance(value, str) or len(value) > _MAX_HEADER_VALUE or any(c in value for c in "\r\n\0"):
                raise ValueError(f"header {name} must be a string without line breaks")
            sent[name] = value
    body = None
    if payload is not None:
        body = _json.dumps(payload)
        sent.setdefault("Content-Type", "application/json")
    connection = _http_client.HTTPConnection(_HOST, port, timeout=_TIMEOUT)
    try:
        connection.request(method, path, body=body, headers=sent)
        response = connection.getresponse()
        raw = response.read()
        reply_headers = {name.lower(): value for name, value in response.getheaders()}
        status = response.status
    finally:
        connection.close()
    text = raw.decode("utf-8", errors="replace")
    try:
        data = _json.loads(text) if text else None
    except ValueError:
        data = text
    return status, reply_headers, data
