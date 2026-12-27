# Read a Chinese tool description from a split MCP response

A tool catalog can arrive as server-sent events (SSE) with a bare `text/event-stream` header. An HTTP library that guesses Latin-1 can turn a valid Chinese description into unreadable text. Even a correct UTF-8 decoder can fail if it treats each network chunk as a complete string. The [response reader](../weflow/forge_bridge/mcp_events.py) keeps partial UTF-8 characters and line endings between reads.

## Try one byte at a time

Run this Python example from the repository root. The bytes are synthetic. No connection or credentials are required.

```python
import json
from weflow.forge_bridge.mcp_events import MCPResponseError, decode_mcp_response

label = "查找已复核的短片版本"
reply = {"jsonrpc": "2.0", "id": 1, "result": {"description": label}}
wire = ("data: " + json.dumps(reply, ensure_ascii=False) + "\r\n\r\n").encode("utf-8")
print(label in wire.decode("latin-1"))
chunks = (wire[i:i + 1] for i in range(len(wire)))
print(decode_mcp_response(chunks, 1)["description"])
try:
    decode_mcp_response(wire, "1")
except MCPResponseError as error:
    print(error)
```

The output is

```text
False
查找已复核的短片版本
Missing response for request ID
```

The first check shows what the wrong encoding loses. The second reads the same bytes with every Chinese character split across chunks. In the third, only the requested ID changed. A string ID and an integer ID identify different requests.

## Decode a captured response

Run the standalone command on a finite, decompressed response body. Keep HTTP headers and credentials out of the input. The command writes the complete matching result to standard output, so treat it as sensitive when using real captures.

```sh
python -I -B -S weflow/forge_bridge/mcp_events.py --request-id 1 < reply.sse
python -I -B -S weflow/forge_bridge/mcp_events.py --request-id '"review-1"' --content-type application/json < reply.json
```

The ID argument is a JSON literal. A successful decode exits with 0. Invalid UTF-8, malformed JSON, an unfinished SSE frame, missing or duplicate matches and JSON-RPC errors exit with 1. The reader ignores comments, progress notifications and responses to other IDs. An SSE event ends at a blank line. Several `data:` lines in one event are joined with a newline.

## Use an existing HTTP client

Pass the open binary response to `read_mcp_response(response, request_id)`. It uses the status, headers and `read(size)` interface of an urllib response. The caller owns the connection, deadlines and cleanup. For another library, pass raw chunks to `decode_mcp_response(chunks, request_id, content_type=media_type)`. Both functions consume a finite response through EOF to catch ambiguous replies. The default byte limit is 4 MiB. Bound the connection lifetime separately.

The [video endpoint probe](../weflow/c_end_studio/series_video.py) still checks HTTP reachability only. The [tests](../tests/test_mcp_events.py) exercise the public [MCP server](../weflow/mcp_server.py) catalog handler with a local stream. The decoder preserves tool annotations and application-level `isError` values. The caller still has to enforce its own [read-only policy](../weflow/forge_bridge/mcp_readonly_registry.py) and check the tool result before acting.
