"""
Demo: Live system monitor built with Reactive Terminal.
Run: python demo.py
"""

import random
import time
from reactive_terminal import App, VStack, HStack, Text, Bar, Divider, ConditionalList, State

# --- Define the UI declaratively ---

ui = VStack([
    Text("  ⚡ REACTIVE TERMINAL — System Monitor", style="bold cyan"),
    Divider(),
    HStack([
        Text(lambda s: f"  🕐 Uptime: {s.get('uptime', 0)}s", style="dim"),
        Text(lambda s: f"  Processes: {s.get('procs', 0)}", style="dim"),
    ]),
    Divider(),
    Text("  Resources", style="bold"),
    Bar("CPU", lambda s: s.get("cpu", 0)),
    Bar("Memory", lambda s: s.get("mem", 0)),
    Bar("Disk", lambda s: s.get("disk", 0)),
    Divider(),
    Text("  Recent Events", style="bold yellow"),
    ConditionalList(lambda s: [
        Text(f"    {e}", style="dim") for e in (s.get("events") or [])
    ]),
    Divider(),
    Text("  Ctrl+C to exit", style="dim"),
])

# --- State update logic (simulated) ---

SAMPLE_EVENTS = [
    "Container web-01 restarted",
    "Deployment v2.4.1 rolled out",
    "Alert: high latency on /api/users",
    "Scaling group +1 instance",
    "Certificate renewed for *.example.com",
    "Cache hit ratio dropped to 72%",
    "Backup completed (3.2GB)",
    "New SSH session from 10.0.0.5",
]

start = time.time()

def update(app: App):
    app.state["cpu"] = max(0, min(100, app.state.get("cpu", 45) + random.uniform(-5, 5)))
    app.state["mem"] = max(0, min(100, app.state.get("mem", 62) + random.uniform(-2, 2)))
    app.state["disk"] = max(0, min(100, app.state.get("disk", 37) + random.uniform(-0.5, 0.5)))
    app.state["uptime"] = int(time.time() - start)
    app.state["procs"] = random.randint(180, 220)

    events = app.state.get("events") or []
    if random.random() < 0.3:
        events = ([f"[{time.strftime('%H:%M:%S')}] {random.choice(SAMPLE_EVENTS)}"] + events)[:5]
        app.state["events"] = events


if __name__ == "__main__":
    app = App(ui)
    app.run(update, interval=0.5)
