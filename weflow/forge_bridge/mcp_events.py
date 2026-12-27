"""Decode a finite MCP HTTP response from bytes. No network or tool execution."""
from __future__ import annotations

import argparse
import codecs
import io
import json
import sys


MAX_BYTES = 4 * 1024 * 1024


class MCPResponseError(ValueError):
    """A malformed, missing, ambiguous or failed response. Never include its body."""


def _utf8(chunks, limit):
    # Retain partial code points and CRLF pairs across transport reads.
    decoder = io.IncrementalNewlineDecoder(codecs.getincrementaldecoder("utf-8")(), True)
    first = True
    if isinstance(chunks, (bytes, bytearray)):
        chunks = (chunks,)
    try:
        for chunk in chunks:
            if not isinstance(chunk, (bytes, bytearray)):
                raise MCPResponseError("Expected raw bytes")
            limit -= len(chunk)
            if limit < 0:
                raise MCPResponseError("Response exceeds byte limit")
            text = decoder.decode(chunk)
            if first and text:
                text = text.removeprefix("\ufeff")
                first = False
            if text:
                yield text
        yield decoder.decode(b"", final=True)
    except UnicodeDecodeError:
        raise MCPResponseError("Invalid UTF-8") from None


def _events(texts):
    partial, data = [], []
    for text in texts:
        lines = text.split("\n")
        for fragment in lines[:-1]:
            partial.append(fragment)
            line = "".join(partial)
            partial.clear()
            if not line:
                payload = "\n".join(data)
                data.clear()
                if payload and payload != "[DONE]":
                    yield payload
            else:
                field, _, value = line.partition(":")
                if field == "data":
                    data.append(value.removeprefix(" "))
        if lines[-1]:
            partial.append(lines[-1])
    if data or partial:
        raise MCPResponseError("Incomplete SSE event")


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise MCPResponseError("Duplicate JSON field")
    return obj


def _invalid_number(_):
    raise MCPResponseError("Invalid JSON number")


def _messages(payloads):
    for payload in payloads:
        try:
            item = json.loads(payload, object_pairs_hook=_unique, parse_constant=_invalid_number)
            # Escaped unpaired surrogates and overflowing floats cannot round-trip.
            json.dumps(item, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, RecursionError):
            raise MCPResponseError("Invalid JSON payload") from None
        for message in item if isinstance(item, list) else (item,):
            if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
                raise MCPResponseError("Invalid JSON-RPC message")
            if "method" not in message:
                yield message


def decode_mcp_response(chunks, request_id, *, content_type="text/event-stream", max_bytes=MAX_BYTES):
    """Read one finite body and return the unique matching JSON-RPC result object."""
    if type(request_id) not in (str, int) or type(max_bytes) is not int or max_bytes < 1:
        raise MCPResponseError("Invalid request ID or byte limit")
    media_type = content_type.partition(";")[0].strip().lower() if isinstance(content_type, str) else ""
    texts = _utf8(chunks, max_bytes)
    if media_type == "text/event-stream":
        payloads = _events(texts)
    elif media_type == "application/json":
        payloads = ("".join(texts),)
    else:
        raise MCPResponseError("Unsupported content type")

    result = None
    for message in _messages(payloads):
        observed = message.get("id")
        if type(observed) is not type(request_id) or observed != request_id:
            continue  # Progress, log notifications and other requests.
        if result is not None:
            raise MCPResponseError("Duplicate response for request ID")
        if "error" in message or not isinstance(message.get("result"), dict):
            raise MCPResponseError("MCP request failed")
        result = message["result"]
    if result is None:
        raise MCPResponseError("Missing response for request ID")
    return result


def read_mcp_response(response, request_id, *, max_bytes=MAX_BYTES):
    """Consume a finite urllib-style HTTP response. The caller owns timeout and close."""
    if not 200 <= response.status < 300:
        raise MCPResponseError("Unsuccessful HTTP response")
    media = response.headers.get("Content-Type") or response.headers.get("content-type")
    chunks = iter(lambda: response.read(8192), b"")
    return decode_mcp_response(chunks, request_id, content_type=media, max_bytes=max_bytes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request-id", type=json.loads, required=True, help="JSON integer or quoted string")
    parser.add_argument("--content-type", default="text/event-stream")
    args = parser.parse_args()
    try:
        chunks = iter(lambda: sys.stdin.buffer.read(8192), b"")
        result = decode_mcp_response(chunks, args.request_id, content_type=args.content_type)
    except MCPResponseError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
