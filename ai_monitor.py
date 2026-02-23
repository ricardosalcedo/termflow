from __future__ import annotations
"""
AI Dev Tools Monitor — Reactive Terminal dashboard for tracking
token usage, tool calls, context size, and model activity in real-time.

Exposes a simple API that any AI CLI tool can push events to.
"""

import json
import time
import threading
import os
from http.server import HTTPServer, BaseHTTPRequestHandler
from reactive_terminal import App, VStack, HStack, Text, Bar, Divider, ConditionalList, State


# --- Ingestion server (receives events from AI tools) ---

_app_ref = None

class EventHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if _app_ref:
            _ingest(body, _app_ref)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):
        pass  # silence logs


def _ingest(event: dict, app: App):
    s = app.state
    kind = event.get("type", "")

    if kind == "tokens":
        s["prompt_tokens"] = s.get("prompt_tokens", 0) + event.get("prompt", 0)
        s["completion_tokens"] = s.get("completion_tokens", 0) + event.get("completion", 0)
        s["total_tokens"] = s.get("prompt_tokens", 0) + s.get("completion_tokens", 0)
        s["cost_usd"] = s.get("cost_usd", 0.0) + event.get("cost", 0.0)
        s["requests"] = s.get("requests", 0) + 1

    elif kind == "tool_call":
        tool = event.get("tool", "unknown")
        calls = s.get("tool_calls", {})
        calls[tool] = calls.get(tool, 0) + 1
        s["tool_calls"] = calls
        dur = event.get("duration_ms", 0)
        s["last_tool"] = f"{tool} ({dur}ms)"
        log = s.get("activity", [])
        s["activity"] = ([f"[{time.strftime('%H:%M:%S')}] 🔧 {tool} → {event.get('status','ok')} ({dur}ms)"] + log)[:8]

    elif kind == "context":
        s["context_tokens"] = event.get("tokens", 0)
        s["context_max"] = event.get("max", 128000)

    elif kind == "model":
        s["model"] = event.get("name", "unknown")
        s["provider"] = event.get("provider", "")

    elif kind == "message":
        role = event.get("role", "?")
        preview = event.get("content", "")[:60]
        log = s.get("activity", [])
        icon = {"user": "👤", "assistant": "🤖", "system": "⚙️"}.get(role, "💬")
        s["activity"] = ([f"[{time.strftime('%H:%M:%S')}] {icon} {role}: {preview}"] + log)[:8]


# --- UI ---

def _fmt_tokens(n):
    if n >= 1_000_000: return f"{n/1_000_000:.1f}M"
    if n >= 1_000: return f"{n/1_000:.1f}K"
    return str(n)

ui = VStack([
    Text("  🧠 AI Dev Tools Monitor", style="bold cyan"),
    Text(lambda s: f"  Model: {s.get('model','waiting...')}  |  Provider: {s.get('provider','—')}", style="dim"),
    Divider(),

    # Token usage
    Text("  Token Usage", style="bold"),
    HStack([
        Text(lambda s: f"  Prompt: {_fmt_tokens(s.get('prompt_tokens',0))}", style="green"),
        Text(lambda s: f"Completion: {_fmt_tokens(s.get('completion_tokens',0))}", style="yellow"),
        Text(lambda s: f"Total: {_fmt_tokens(s.get('total_tokens',0))}", style="bold"),
        Text(lambda s: f"Cost: ${s.get('cost_usd',0):.4f}", style="magenta"),
    ]),
    Divider(),

    # Context window
    Text("  Context Window", style="bold"),
    Bar("Used", lambda s: (s.get("context_tokens", 0) / max(s.get("context_max", 128000), 1)) * 100),
    Text(lambda s: f"  {_fmt_tokens(s.get('context_tokens',0))} / {_fmt_tokens(s.get('context_max',128000))} tokens", style="dim"),
    Divider(),

    # Tool calls
    Text("  Tool Calls", style="bold"),
    Text(lambda s: f"  Last: {s.get('last_tool','—')}", style="dim"),
    ConditionalList(lambda s: [
        Text(f"    {tool:<24} ×{count}", style="cyan")
        for tool, count in sorted((s.get("tool_calls") or {}).items(), key=lambda x: -x[1])
    ][:6]),
    Divider(),

    # Activity log
    Text("  Activity", style="bold yellow"),
    ConditionalList(lambda s: [
        Text(f"  {line}", style="dim") for line in (s.get("activity") or ["  waiting for events..."])
    ]),
    Divider(),
    Text(lambda s: f"  Requests: {s.get('requests',0)}  |  Listening on :9111  |  Ctrl+C to exit", style="dim"),
])


# --- Simulated AI session (for demo purposes) ---

def _simulate(port):
    """Simulates what a real AI tool would send to the monitor."""
    import urllib.request
    time.sleep(1)
    url = f"http://localhost:{port}"

    def send(data):
        req = urllib.request.Request(url, json.dumps(data).encode(), {"Content-Type": "application/json"})
        try: urllib.request.urlopen(req)
        except: pass

    send({"type": "model", "name": "claude-sonnet-4-20250514", "provider": "Anthropic"})
    send({"type": "context", "tokens": 1200, "max": 128000})
    time.sleep(0.5)

    send({"type": "message", "role": "user", "content": "Help me refactor the auth module to use JWT tokens"})
    send({"type": "tokens", "prompt": 1200, "completion": 0, "cost": 0.0036})
    time.sleep(1)

    send({"type": "tool_call", "tool": "code.search_symbols", "status": "ok", "duration_ms": 120})
    send({"type": "context", "tokens": 4800, "max": 128000})
    time.sleep(0.8)

    send({"type": "tool_call", "tool": "fs_read", "status": "ok", "duration_ms": 15})
    send({"type": "context", "tokens": 8200, "max": 128000})
    time.sleep(0.5)

    send({"type": "tool_call", "tool": "grep", "status": "ok", "duration_ms": 45})
    send({"type": "context", "tokens": 12400, "max": 128000})
    time.sleep(1)

    send({"type": "message", "role": "assistant", "content": "I found the auth module. Here's my plan to refactor it..."})
    send({"type": "tokens", "prompt": 12400, "completion": 2800, "cost": 0.054})
    time.sleep(1.5)

    send({"type": "tool_call", "tool": "fs_write", "status": "ok", "duration_ms": 8})
    send({"type": "context", "tokens": 18600, "max": 128000})
    time.sleep(0.5)

    send({"type": "tool_call", "tool": "fs_write", "status": "ok", "duration_ms": 6})
    send({"type": "tool_call", "tool": "execute_bash", "status": "ok", "duration_ms": 3200})
    send({"type": "context", "tokens": 24100, "max": 128000})
    send({"type": "tokens", "prompt": 24100, "completion": 5400, "cost": 0.104})
    time.sleep(1)

    send({"type": "message", "role": "assistant", "content": "Refactoring complete. Tests pass. Here's what changed..."})
    send({"type": "tokens", "prompt": 24100, "completion": 8200, "cost": 0.12})
    send({"type": "context", "tokens": 32300, "max": 128000})

    # Keep it alive
    for i in range(20):
        time.sleep(2)
        send({"type": "context", "tokens": 32300 + i * 200, "max": 128000})


if __name__ == "__main__":
    import sys
    port = 9111
    demo = "--demo" in sys.argv

    app = App(ui)
    _app_ref = app

    server = HTTPServer(("127.0.0.1", port), EventHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    if demo:
        threading.Thread(target=_simulate, args=(port,), daemon=True).start()

    app.run(lambda a: None, interval=0.3)
