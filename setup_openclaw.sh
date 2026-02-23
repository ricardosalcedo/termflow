#!/usr/bin/env bash
# Setup script: configures OpenClaw to route through the AI Monitor proxy.
# Usage: ./setup_openclaw.sh

set -e

OPENCLAW_DIR="$HOME/.openclaw"
CONFIG="$OPENCLAW_DIR/openclaw.json"
PROXY_PORT=9222

echo "🧠 AI Monitor — OpenClaw Setup"
echo ""

# Check for existing config
if [ -f "$CONFIG" ]; then
    echo "⚠️  Found existing config at $CONFIG"
    echo "   A backup will be saved as openclaw.json.bak"
    cp "$CONFIG" "$CONFIG.bak"
fi

mkdir -p "$OPENCLAW_DIR"

# Check for API key
if [ -z "$ANTHROPIC_API_KEY" ]; then
    echo "Enter your Anthropic API key (or press enter to use env var later):"
    read -r -s api_key
    if [ -z "$api_key" ]; then
        api_key="\${ANTHROPIC_API_KEY}"
        echo "   Will use \$ANTHROPIC_API_KEY env var at runtime."
    fi
else
    api_key="\${ANTHROPIC_API_KEY}"
    echo "✓ Using ANTHROPIC_API_KEY from environment."
fi

cat > "$CONFIG" << EOF
{
  "models": {
    "mode": "merge",
    "providers": {
      "anthropic-monitored": {
        "baseUrl": "http://localhost:${PROXY_PORT}",
        "apiKey": "${api_key}",
        "api": "anthropic",
        "models": [
          {
            "id": "claude-sonnet-4-20250514",
            "name": "Claude Sonnet (monitored)",
            "reasoning": false,
            "input": ["text", "image"],
            "contextWindow": 200000,
            "maxTokens": 16384
          }
        ]
      }
    }
  },
  "agents": {
    "defaults": {
      "model": { "primary": "anthropic-monitored/claude-sonnet-4-20250514" }
    }
  }
}
EOF

echo ""
echo "✓ Config written to $CONFIG"
echo ""
echo "To start monitoring, run these in separate terminals:"
echo ""
echo "  Terminal 1:  python3 ai_monitor.py        # dashboard"
echo "  Terminal 2:  python3 ai_proxy.py           # proxy on :$PROXY_PORT"
echo "  Terminal 3:  openclaw                      # use openclaw normally"
echo ""
echo "To revert:  cp $CONFIG.bak $CONFIG"
