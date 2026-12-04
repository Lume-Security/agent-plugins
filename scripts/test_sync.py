#!/usr/bin/env python3
"""Tests for the MCP generation in scripts/sync.py. Standard library only.

Run: python3 scripts/test_sync.py
"""

from __future__ import annotations

import unittest
from pathlib import Path

import sync

MANIFEST = {"userConfig": {"lume_address": {"type": "string"}}}
CLAUDE = {"mcpServers": {"lume": {"type": "http", "url": "https://${user_config.lume_address}/mcp"}}}


class CodexMcp(unittest.TestCase):
    def convert(self, mcp, manifest=MANIFEST):
        errors: list[str] = []
        return sync.codex_mcp(mcp, manifest, "p", errors), errors

    def test_http_becomes_streamable_http_with_a_url_template(self):
        out, errors = self.convert(CLAUDE)
        self.assertEqual(errors, [])
        server = out["mcpServers"]["lume"]
        self.assertEqual(server["type"], "streamable-http")
        self.assertEqual(server["url"], "https://yourcompany.lumesecurity.com/mcp")
        self.assertEqual(server["extensions"]["com.openai"]["urlTemplates"], ["https://{lume_address}/mcp"])
        self.assertEqual(out["$schema"], sync.CODEX_MCP_SCHEMA)

    def test_a_plain_url_passes_through(self):
        out, errors = self.convert({"mcpServers": {"x": {"type": "http", "url": "https://example.com/mcp"}}})
        self.assertEqual(errors, [])
        self.assertEqual(out["mcpServers"]["x"], {"type": "streamable-http", "url": "https://example.com/mcp"})

    def test_the_unwrapped_form_is_accepted(self):
        out, errors = self.convert(CLAUDE["mcpServers"])
        self.assertEqual(errors, [])
        self.assertIn("lume", out["mcpServers"])

    def test_undeclared_user_config_is_an_error(self):
        _, errors = self.convert(CLAUDE, {})
        self.assertTrue(any("userConfig.lume_address" in e for e in errors))

    def test_a_key_without_an_example_is_an_error(self):
        mcp = {"mcpServers": {"x": {"type": "http", "url": "https://${user_config.other}/mcp"}}}
        _, errors = self.convert(mcp, {"userConfig": {"other": {}}})
        self.assertTrue(any("USER_CONFIG_EXAMPLES" in e for e in errors))

    def test_an_unknown_transport_is_an_error(self):
        _, errors = self.convert({"mcpServers": {"x": {"type": "carrier-pigeon"}}})
        self.assertTrue(any("unsupported type" in e for e in errors))

    def test_no_servers_is_an_error(self):
        _, errors = self.convert({"mcpServers": {}})
        self.assertTrue(any("at least one server" in e for e in errors))


class Repository(unittest.TestCase):
    def test_committed_mcp_json_is_in_step(self):
        for claude in sync.PLUGINS.glob("*/.mcp.json"):
            manifest = sync.json.loads((claude.parent / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
            errors: list[str] = []
            want = sync.render(sync.codex_mcp(sync.json.loads(claude.read_text(encoding="utf-8")), manifest, claude.parent.name, errors))
            self.assertEqual(errors, [])
            self.assertEqual((claude.parent / "mcp.json").read_text(encoding="utf-8"), want)


if __name__ == "__main__":
    unittest.main()
