from __future__ import annotations
"""
AI Proxy — Transparent proxy that intercepts LLM API calls,
extracts metrics, and forwards them to the AI Monitor dashboard.

Supports: OpenAI, Anthropic, and Ollama-compatible APIs.
Auto-detects provider from headers/path and forwards to the real endpoint.
"""

import json
import time
import threading
import urllib.request
import urllib.error
from http.server import HTTPServer, BaseHTTPRequestHandler

MONITOR_URL = "http://localhost:9111"
PROXY_PORT = 9222

# Target endpoints — proxy auto-detects based on headers
TARGETS = {
    "anthropic": "https://api.anthropic.com",
    "openai": "https://api.openai.com",
    "ollama": "http://127.0.0.1:11434",
}


def _send_to_monitor(event: dict):
    try:
        req = urllib.request.Request(
            MONITOR_URL, json.dumps(event).encode(),
            {"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=1)
    except Exception:
        pass


def _detect_provider(headers: dict, path: str) -> str:
    if "x-api-key" in headers or "anthropic-version" in headers:
        return "anthropic"
    if "/v1/messages" in path:
        return "anthropic"
    # Ollama uses /v1/chat/completions but with local-style keys or no auth
    auth = headers.get("authorization", "")
    if "ollama" in auth.lower() or not auth:
        return "ollama"
    return "openai"


def _estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 chars per token."""
    return max(1, len(str(text)) // 4)


def _extract_anthropic(req_body: dict, resp_body: dict, elapsed_ms: int):
    model = resp_body.get("model", req_body.get("model", "unknown"))
    _send_to_monitor({"type": "model", "name": model, "provider": "Anthropic"})

    usage = resp_body.get("usage", {})
    pt = usage.get("input_tokens", 0)
    ct = usage.get("output_tokens", 0)
    cost = (pt * 3 / 1_000_000) + (ct * 15 / 1_000_000)
    _send_to_monitor({"type": "tokens", "prompt": pt, "completion": ct, "cost": cost})
    _send_to_monitor({"type": "context", "tokens": pt + ct, "max": req_body.get("max_tokens", 128000) + pt})

    for block in resp_body.get("content", []):
        if block.get("type") == "tool_use":
            _send_to_monitor({"type": "tool_call", "tool": block.get("name", "?"), "status": "ok", "duration_ms": elapsed_ms})

    text_parts = [b.get("text", "") for b in resp_body.get("content", []) if b.get("type") == "text"]
    if text_parts:
        _send_to_monitor({"type": "message", "role": "assistant", "content": text_parts[0][:80]})

    for msg in reversed(req_body.get("messages", [])):
        if msg.get("role") == "user":
            c = msg.get("content", "")
            if isinstance(c, list):
                c = next((b.get("text", "") for b in c if b.get("type") == "text"), "")
            _send_to_monitor({"type": "message", "role": "user", "content": str(c)[:80]})
            break


def _extract_openai(req_body: dict, resp_body: dict, elapsed_ms: int):
    """Works for both OpenAI and Ollama (OpenAI-compatible)."""
    model = resp_body.get("model", req_body.get("model", "unknown"))
    provider = "Ollama (local)" if ":" in model or resp_body.get("object") == "chat.completion" and not resp_body.get("system_fingerprint") else "OpenAI"
    _send_to_monitor({"type": "model", "name": model, "provider": provider})

    usage = resp_body.get("usage", {})
    pt = usage.get("prompt_tokens", 0)
    ct = usage.get("completion_tokens", 0)

    # Ollama sometimes doesn't return usage — estimate from content
    if pt == 0 and ct == 0:
        for msg in req_body.get("messages", []):
            pt += _estimate_tokens(msg.get("content", ""))
        choices = resp_body.get("choices", [])
        if choices:
            ct = _estimate_tokens(choices[0].get("message", {}).get("content", ""))

    cost = (pt * 3 / 1_000_000) + (ct * 15 / 1_000_000) if provider != "Ollama (local)" else 0.0
    _send_to_monitor({"type": "tokens", "prompt": pt, "completion": ct, "cost": cost})
    _send_to_monitor({"type": "context", "tokens": pt + ct, "max": req_body.get("max_tokens", 131072) + pt})

    choices = resp_body.get("choices", [])
    if choices:
        msg = choices[0].get("message", {})
        for tc in msg.get("tool_calls", []):
            fn = tc.get("function", {})
            _send_to_monitor({"type": "tool_call", "tool": fn.get("name", "?"), "status": "ok", "duration_ms": elapsed_ms})
        if msg.get("content"):
            _send_to_monitor({"type": "message", "role": "assistant", "content": msg["content"][:80]})

    for msg in reversed(req_body.get("messages", [])):
        if msg.get("role") == "user":
            c = msg.get("content", "")
            if isinstance(c, list):
                c = str(c[0]) if c else ""
            _send_to_monitor({"type": "message", "role": "user", "content": str(c)[:80]})
            break


class ProxyHandler(BaseHTTPRequestHandler):
    def _handle(self, method="POST"):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length else b""

        headers_dict = {k.lower(): v for k, v in self.headers.items()}
        provider = _detect_provider(headers_dict, self.path)
        target_base = TARGETS[provider]
        target_url = target_base + self.path

        fwd_headers = {}
        for k, v in self.headers.items():
            if k.lower() not in ("host", "content-length", "transfer-encoding"):
                fwd_headers[k] = v
        fwd_headers["Host"] = target_base.split("//")[-1].split("/")[0]

        req_body = {}
        try:
            req_body = json.loads(body) if body else {}
        except json.JSONDecodeError:
            pass

        start = time.time()
        try:
            req = urllib.request.Request(target_url, body if body else None, fwd_headers, method=method)
            with urllib.request.urlopen(req, timeout=300) as resp:
                resp_data = resp.read()
                elapsed_ms = int((time.time() - start) * 1000)

                self.send_response(resp.status)
                for k, v in resp.getheaders():
                    if k.lower() not in ("transfer-encoding", "content-length", "connection"):
                        self.send_header(k, v)
                self.send_header("Content-Length", str(len(resp_data)))
                self.end_headers()
                self.wfile.write(resp_data)

                # Extract metrics in background
                try:
                    resp_body = json.loads(resp_data)
                    extract = _extract_anthropic if provider == "anthropic" else _extract_openai
                    threading.Thread(target=extract, args=(req_body, resp_body, elapsed_ms), daemon=True).start()
                except (json.JSONDecodeError, UnicodeDecodeError):
                    pass

        except urllib.error.HTTPError as e:
            resp_data = e.read()
            self.send_response(e.code)
            for k, v in e.headers.items():
                if k.lower() not in ("transfer-encoding", "content-length", "connection"):
                    self.send_header(k, v)
            self.send_header("Content-Length", str(len(resp_data)))
            self.end_headers()
            self.wfile.write(resp_data)
        except Exception as e:
            err = json.dumps({"error": str(e)}).encode()
            self.send_response(502)
            self.send_header("Content-Length", str(len(err)))
            self.end_headers()
            self.wfile.write(err)

    def do_POST(self):
        self._handle("POST")

    def do_GET(self):
        self._handle("GET")

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"🔀 AI Proxy listening on http://localhost:{PROXY_PORT}")
    print(f"   Forwarding metrics to monitor at {MONITOR_URL}")
    print(f"   Auto-detects: Anthropic, OpenAI, Ollama")
    print(f"   Ctrl+C to stop.\n")
    server = HTTPServer(("127.0.0.1", PROXY_PORT), ProxyHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nProxy stopped.")
