from __future__ import annotations
"""
Reactive Terminal - A declarative, component-based terminal UI library.
Components define what to render. The engine diffs and repaints in place.
"""

import sys
import time
import signal
import shutil
from dataclasses import dataclass, field
from typing import Callable, Any, Union


@dataclass
class State:
    """Observable state container. Triggers re-render on change."""
    _data: dict = field(default_factory=dict)
    _on_change: Callable = field(default=lambda: None)

    def __getitem__(self, key):
        return self._data.get(key)

    def __setitem__(self, key, value):
        if self._data.get(key) != value:
            self._data[key] = value
            self._on_change()

    def get(self, key, default=None):
        return self._data.get(key, default)


class Component:
    """Base component. Subclass and implement render()."""
    def render(self, state: State, width: int) -> list[str]:
        return []


class Text(Component):
    def __init__(self, content: str | Callable[[State], str], style: str = ""):
        self.content = content
        self.style = style

    def render(self, state, width):
        text = self.content(state) if callable(self.content) else self.content
        styled = _apply_style(text, self.style)
        return [styled]


class HStack(Component):
    def __init__(self, children: list[Component], gap: int = 2):
        self.children = children
        self.gap = gap

    def render(self, state, width):
        parts = []
        for child in self.children:
            lines = child.render(state, width)
            parts.append(lines[0] if lines else "")
        return [(" " * self.gap).join(parts)]


class VStack(Component):
    def __init__(self, children: list[Component]):
        self.children = children

    def render(self, state, width):
        lines = []
        for child in self.children:
            lines.extend(child.render(state, width))
        return lines


class Bar(Component):
    def __init__(self, label: str, value_fn: Callable[[State], float], max_val: float = 100, bar_width: int = 30):
        self.label = label
        self.value_fn = value_fn
        self.max_val = max_val
        self.bar_width = bar_width

    def render(self, state, width):
        val = self.value_fn(state)
        filled = int((val / self.max_val) * self.bar_width)
        bar = f"\033[42m{' ' * filled}\033[0m{' ' * (self.bar_width - filled)}"
        return [f"  {self.label:<12} [{bar}] {val:.1f}%"]


class Divider(Component):
    def render(self, state, width):
        return ["\033[90m" + "─" * width + "\033[0m"]


class ConditionalList(Component):
    """Renders a dynamic list of components from a function."""
    def __init__(self, builder: Callable[[State], list[Component]]):
        self.builder = builder

    def render(self, state, width):
        lines = []
        for child in self.builder(state):
            lines.extend(child.render(state, width))
        return lines


# --- Styles ---

STYLES = {
    "bold": "\033[1m",
    "dim": "\033[2m",
    "green": "\033[32m",
    "red": "\033[31m",
    "yellow": "\033[33m",
    "cyan": "\033[36m",
    "magenta": "\033[35m",
}

def _apply_style(text, style):
    if not style:
        return text
    codes = "".join(STYLES.get(s, "") for s in style.split())
    return f"{codes}{text}\033[0m" if codes else text


# --- Engine ---

class App:
    def __init__(self, root: Component):
        self.root = root
        self.state = State()
        self.state._on_change = self._request_render
        self._prev_lines: list[str] = []
        self._render_requested = False
        self._running = False

    def _request_render(self):
        self._render_requested = True

    def _render(self):
        width = shutil.get_terminal_size().columns
        new_lines = self.root.render(self.state, width)

        # Move cursor up to overwrite previous frame
        if self._prev_lines:
            sys.stdout.write(f"\033[{len(self._prev_lines)}A\033[J")

        sys.stdout.write("\n".join(new_lines) + "\n")
        sys.stdout.flush()
        self._prev_lines = new_lines
        self._render_requested = False

    def run(self, update_fn: Callable[["App"], None], interval: float = 0.5):
        """Main loop: calls update_fn repeatedly, re-renders on state change."""
        self._running = True
        signal.signal(signal.SIGINT, lambda *_: self.stop())

        self._render()  # initial paint
        while self._running:
            update_fn(self)
            if self._render_requested:
                self._render()
            time.sleep(interval)

        # cleanup
        sys.stdout.write("\033[?25h")  # show cursor
        print("\n\033[0mStopped.")

    def stop(self):
        self._running = False
