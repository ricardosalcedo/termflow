from __future__ import annotations
"""
OpenClaw → AI Monitor bridge.

Wraps `openclaw agent --local` calls, parses the JSON output,
and pushes metrics to the AI Monitor dashboard.

Usage:
  Terminal 1: python3 ai_monitor.py
  Terminal 2: python3 openclaw_bridge.py "your message here"

Or interactive mode:
  python3 openclaw_bridge.py
"""

import json
import sys
import subprocess
import time
import urllib.request

MONITOR_URL = "http://localhost:9111"


def send(event: dict):
    try:
        req = urllib.request.Request(
            MONITOR_URL, json.dumps(event).encode(),
            {"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=1)
    except Exception:
        pass


def run_agent(message: str, agent: str = "main"):
    send({"type": "message", "role": "user", "content": message[:80]})

    start = time.time()
    result = subprocess.run(
        ["openclaw", "agent", "--local", "--agent", agent, "--message", message, "--json"],
        capture_output=True, text=True, timeout=600,
    )
    elapsed_ms = int((time.time() - start) * 1000)

    if result.returncode != 0:
        print(f"Error: {result.stdout}\n{result.stderr}", file=sys.stderr)
        return None

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        print(f"Failed to parse output: {result.stdout[:200]}", file=sys.stderr)
        return None

    meta = data.get("meta", {})
    agent_meta = meta.get("agentMeta", {})

    # Model info
    model = agent_meta.get("model", "unknown")
    provider = agent_meta.get("provider", "unknown")
    send({"type": "model", "name": model, "provider": provider})

    # Token usage
    usage = agent_meta.get("usage", {})
    prompt_tok = usage.get("input", 0) + usage.get("cacheRead", 0)
    completion_tok = usage.get("output", 0)
    total = usage.get("total", 0)
    cache_write = usage.get("cacheWrite", 0)

    # Bedrock pricing estimate (Haiku 4.5: $0.80/M input, $4/M output)
    cost = (prompt_tok * 0.8 / 1_000_000) + (completion_tok * 4.0 / 1_000_000)
    send({"type": "tokens", "prompt": prompt_tok, "completion": completion_tok, "cost": cost})

    # Context window
    prompt_tokens = agent_meta.get("promptTokens", total)
    send({"type": "context", "tokens": prompt_tokens, "max": 200000})

    # Duration as a "tool call"
    send({"type": "tool_call", "tool": "bedrock.converse", "status": "ok", "duration_ms": elapsed_ms})

    # Response text
    payloads = data.get("payloads", [])
    reply = payloads[0].get("text", "") if payloads else ""
    send({"type": "message", "role": "assistant", "content": reply[:80]})

    # Cache info
    if cache_write > 0:
        send({"type": "tool_call", "tool": f"cache.write ({cache_write} tok)", "status": "ok", "duration_ms": 0})
    cache_read = usage.get("cacheRead", 0)
    if cache_read > 0:
        send({"type": "tool_call", "tool": f"cache.read ({cache_read} tok)", "status": "ok", "duration_ms": 0})

    return reply


def main():
    if len(sys.argv) > 1:
        # Single message mode
        msg = " ".join(sys.argv[1:])
        reply = run_agent(msg)
        if reply:
            print(reply)
    else:
        # Interactive mode
        print("🧠 OpenClaw Monitor Bridge (interactive)")
        print("   Metrics → localhost:9111")
        print("   Type 'quit' to exit\n")
        while True:
            try:
                msg = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not msg or msg.lower() in ("quit", "exit"):
                break
            reply = run_agent(msg)
            if reply:
                print(f"\n🦞 {reply}\n")


if __name__ == "__main__":
    main()
