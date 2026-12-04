#!/usr/bin/env python3
"""Tests for the MCP generation in scripts/sync.py. Standard library only.

Run: python3 scripts/test_sync.py
"""

from __future__ import annotations

import unittest

import sync

FIXED = {"mcpServers": {"x": {"type": "http", "url": "https://example.com/mcp"}}}
PLACEHOLDER = {"mcpServers": {"lume": {"type": "http", "url": "https://${user_config.lume_address}/mcp"}}}


class CodexMcp(unittest.TestCase):
    def convert(self, mcp):
        errors: list[str] = []
        return sync.codex_mcp(mcp, "p", errors), errors

    def test_a_fixed_url_becomes_streamable_http(self):
        out, errors = self.convert(FIXED)
        self.assertEqual(errors, [])
        self.assertEqual(out["mcpServers"]["x"], {"type": "streamable-http", "url": "https://example.com/mcp"})
        self.assertEqual(out["$schema"], sync.CODEX_MCP_SCHEMA)

    def test_a_placeholder_url_writes_nothing(self):
        out, errors = self.convert(PLACEHOLDER)
        self.assertIsNone(out)
        self.assertEqual(errors, [])

    def test_one_placeholder_server_among_fixed_ones_writes_nothing(self):
        out, _ = self.convert({"mcpServers": {**FIXED["mcpServers"], **PLACEHOLDER["mcpServers"]}})
        self.assertIsNone(out)

    def test_the_unwrapped_form_is_accepted(self):
        out, errors = self.convert(FIXED["mcpServers"])
        self.assertEqual(errors, [])
        self.assertIn("x", out["mcpServers"])

    def test_an_unknown_transport_is_an_error(self):
        out, errors = self.convert({"mcpServers": {"x": {"type": "carrier-pigeon"}}})
        self.assertIsNone(out)
        self.assertTrue(any("unsupported type" in e for e in errors))

    def test_no_servers_is_an_error(self):
        _, errors = self.convert({"mcpServers": {}})
        self.assertTrue(any("at least one server" in e for e in errors))


class Repository(unittest.TestCase):
    def test_every_plugin_mcp_json_is_in_step(self):
        for claude in sync.PLUGINS.glob("*/.mcp.json"):
            errors: list[str] = []
            converted = sync.codex_mcp(sync.json.loads(claude.read_text(encoding="utf-8")), claude.parent.name, errors)
            self.assertEqual(errors, [])
            codex = claude.parent / "mcp.json"
            if converted is None:
                self.assertFalse(codex.exists(), f"{codex} must not exist")
            else:
                self.assertEqual(codex.read_text(encoding="utf-8"), sync.render(converted))

    def test_an_orphan_mcp_json_fails_check(self):
        # A plugin whose .mcp.json holds a placeholder must have no mcp.json.
        plugin = sync.PLUGINS / "lume-security-platform"
        codex = plugin / "mcp.json"
        self.assertFalse(codex.exists())
        codex.write_text("{}\n", encoding="utf-8")
        try:
            import subprocess, sys
            run = subprocess.run([sys.executable, str(sync.ROOT / "scripts" / "sync.py"), "--check"], capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("must not exist", run.stderr)
        finally:
            codex.unlink()


if __name__ == "__main__":
    unittest.main()
