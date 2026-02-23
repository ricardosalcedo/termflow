# ⚡ reactive-terminal

Declarative, component-based terminal UI — like React, but for your terminal. Zero dependencies, pure Python.

Built-in **AI Dev Tools Monitor** that gives you real-time visibility into token usage, cost, context window, and tool calls from any AI CLI tool.

```
  🧠 AI Dev Tools Monitor
  Model: claude-haiku-4-5  |  Provider: amazon-bedrock
────────────────────────────────────────────────────────────────
  Token Usage
  Prompt: 166.6K    Completion: 40    Total: 166.7K    Cost: $0.0010
────────────────────────────────────────────────────────────────
  Context Window
  Used         [█████████████████████████     ] 83.3%
  166.7K / 200.0K tokens
────────────────────────────────────────────────────────────────
  Tool Calls
  Last: bedrock.converse (27158ms)
    cache.read (166626 tok)      ×1
    bedrock.converse             ×1
────────────────────────────────────────────────────────────────
  Activity
  [22:55:01] 🤖 assistant: Hey there. ⚡
  [22:55:01] 👤 user: say hello in 3 words
────────────────────────────────────────────────────────────────
```

## Why

Every AI CLI tool is a black box. Tokens burn, context fills up, tool calls fire — and you can't see any of it. This fixes that.

## Install

```bash
git clone https://github.com/YOUR_USER/reactive-terminal.git
cd reactive-terminal
```

No dependencies. Python 3.8+.

## Quick Start

### 1. Demo — see the reactive engine in action

```bash
python3 demo.py
```

Live-updating system monitor dashboard. Ctrl+C to stop.

### 2. AI Monitor + Proxy — monitor any AI tool

```bash
# Terminal 1: dashboard
python3 ai_monitor.py

# Terminal 2: proxy
python3 ai_proxy.py

# Point your AI tool's base URL to http://localhost:9222
```

The proxy auto-detects OpenAI, Anthropic, and Ollama requests. It forwards everything transparently and extracts metrics to the dashboard.

### 3. AI Monitor + OpenClaw Bridge — monitor Bedrock calls

```bash
# Terminal 1: dashboard
python3 ai_monitor.py

# Terminal 2: use the bridge
python3 openclaw_bridge.py "your prompt here"

# Or interactive mode:
python3 openclaw_bridge.py
```

The bridge wraps `openclaw agent --local --json` and pushes the structured metadata (tokens, cache, model, latency) to the dashboard. Works with AWS Bedrock's SigV4 signing.

### 4. Push events directly from any tool

POST JSON to `http://localhost:9111`:

```bash
curl -X POST http://localhost:9111 \
  -H "Content-Type: application/json" \
  -d '{"type":"tokens","prompt":1200,"completion":800,"cost":0.006}'
```

Event types: `model`, `tokens`, `context`, `tool_call`, `message`.

## Architecture

```
┌─────────────┐         ┌──────────────┐         ┌─────────────┐
│  AI CLI Tool │ ──────▶ │   AI Proxy   │ ──────▶ │  LLM API    │
│             │ ◀────── │  :9222       │ ◀────── │             │
└─────────────┘         └──────┬───────┘         └─────────────┘
                               │
       ┌───────────────┐       │ metrics
       │ OpenClaw      │───────┤
       │ Bridge        │       │
       └───────────────┘       ▼
                        ┌──────────────┐
  POST events ────────▶ │  AI Monitor  │
                        │  :9111       │
                        └──────────────┘
```

Three ways in:
- **Proxy** — zero-config, intercepts HTTP traffic between tool and API
- **Bridge** — wraps CLI tools that output structured JSON (OpenClaw, etc.)
- **Direct push** — POST events from your own code

## Component API

Build your own terminal dashboards:

```python
from reactive_terminal import App, VStack, Text, Bar, Divider, State

ui = VStack([
    Text("My Dashboard", style="bold cyan"),
    Divider(),
    Bar("CPU", lambda s: s.get("cpu", 0)),
    Text(lambda s: f"Value: {s['val']}", style="green"),
])

app = App(ui)

def update(app):
    app.state["cpu"] = get_cpu()  # triggers re-render

app.run(update, interval=0.5)
```

**Components:** `Text`, `HStack`, `VStack`, `Bar`, `Divider`, `ConditionalList`

**Styles:** `bold`, `dim`, `green`, `red`, `yellow`, `cyan`, `magenta`

**State:** Observable dict — assign a key and the UI re-renders automatically.

## Project Structure

```
reactive_terminal.py   — Core library (components, state, render engine)
ai_monitor.py          — AI Dev Tools Monitor dashboard
ai_proxy.py            — Transparent LLM API proxy with metric extraction
openclaw_bridge.py     — OpenClaw/Bedrock bridge
demo.py                — Live system monitor demo
setup_openclaw.sh      — OpenClaw config helper
```

## Roadmap

- [ ] Input handling (keyboard events, interactive components)
- [ ] Async support (asyncio loop)
- [ ] Line-level diffing (only repaint changed lines)
- [ ] Component lifecycle hooks (mount/unmount/effects)
- [ ] Web UI mode (serve dashboard in browser)
- [ ] Session recording and replay
- [ ] pip installable package

## Contributing

PRs welcome. Keep it zero-dependency. If it needs `pip install`, think twice.

## License

MIT
