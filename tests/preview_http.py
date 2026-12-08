"""Exercise the real preview HTTP handler without opening a listening socket."""

import io
import json
import socket
from socketserver import BaseServer
from typing import Any, cast

from dev.server import PreviewSettings, create_handler


class RequestStream:
    def __init__(self, request: bytes) -> None:
        self.input = io.BytesIO(request)
        self.output = bytearray()

    def makefile(self, mode: str, buffering: int = -1) -> io.BytesIO:
        return self.input

    def sendall(self, data: bytes) -> None:
        self.output.extend(data)


def preview_response(
    method: str,
    path: str,
    body: object = None,
    *,
    headers: dict[str, str] | None = None,
    settings: PreviewSettings = PreviewSettings(),
) -> tuple[int, dict[str, str], bytes]:
    data = b"" if body is None else json.dumps(body).encode()
    fields = {"Content-Type": "application/json", "Content-Length": str(len(data))}
    fields.update(headers or {})
    head = f"{method} {path} HTTP/1.0\r\n" + "".join(
        f"{key}: {value}\r\n" for key, value in fields.items()
    )
    stream = RequestStream(head.encode() + b"\r\n" + data)

    create_handler(settings)(cast(socket.socket, stream), ("127.0.0.1", 0), cast(BaseServer, None))
    response_head, response_body = bytes(stream.output).split(b"\r\n\r\n", 1)
    lines = response_head.decode().split("\r\n")
    response_headers = dict(line.split(": ", 1) for line in lines[1:])
    return int(lines[0].split(" ")[1]), response_headers, response_body


def preview_request(
    method: str,
    path: str,
    body: object = None,
    *,
    headers: dict[str, str] | None = None,
    settings: PreviewSettings = PreviewSettings(),
) -> tuple[int, dict[str, Any]]:
    status, _, data = preview_response(method, path, body, headers=headers, settings=settings)
    return status, json.loads(data)
