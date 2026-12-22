#!/usr/bin/env python3
"""Tests for scripts/sync.py. Standard library only.

Every test that runs the script works in a temporary copy of the layout and
never writes into this checkout.

Run: python3 scripts/test_sync.py
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import sync

HTTP = {"type": "http", "url": "https://example.com/mcp"}
SETTING = {"type": "http", "url": "https://${user_config.subdomain}.example.com/mcp"}


def codex_mcp(mcp):
    errors: list[str] = []
    out, note = sync.codex_mcp(mcp, "p", errors)
    return out, note, errors


class CodexMcp(unittest.TestCase):
    def test_a_fixed_url_becomes_streamable_http(self):
        out, note, errors = codex_mcp({"mcpServers": {"x": HTTP}})
        self.assertEqual(errors, [])
        self.assertIsNone(note)
        self.assertEqual(out["mcpServers"]["x"], {"type": "streamable-http", "url": "https://example.com/mcp"})
        self.assertEqual(out["$schema"], sync.CODEX_MCP_SCHEMA)

    def test_stdio_and_sse_servers_are_kept(self):
        out, _, errors = codex_mcp(
            {
                "mcpServers": {
                    "a": {"command": "node"},
                    "b": {"type": "stdio", "command": "x"},
                    "c": {"type": "sse", "url": "https://e.com/s"},
                }
            }
        )
        self.assertEqual(errors, [])
        self.assertEqual(out["mcpServers"]["a"]["type"], "stdio")
        self.assertEqual(out["mcpServers"]["b"]["type"], "stdio")
        self.assertEqual(out["mcpServers"]["c"]["type"], "sse")

    def test_other_fields_pass_through(self):
        conf = {
            "type": "stdio",
            "command": "node",
            "args": ["server.js", "--port", "1"],
            "env": {"MODE": "prod"},
            "headers": {"X-Key": "abc"},
        }
        out, _, errors = codex_mcp({"mcpServers": {"x": conf}})
        self.assertEqual(errors, [])
        self.assertEqual(out["mcpServers"]["x"], conf)

    def test_a_placeholder_url_writes_nothing(self):
        out, note, errors = codex_mcp({"mcpServers": {"lume": SETTING}})
        self.assertIsNone(out)
        self.assertEqual(errors, [])
        self.assertIn("'lume'", note)

    def test_a_placeholder_in_any_field_writes_nothing(self):
        for conf in (
            {"type": "http", "url": "https://e.com/mcp", "headers": {"Authorization": "Bearer ${user_config.token}"}},
            {"type": "stdio", "command": "node", "args": ["--key", "${user_config.key}"]},
            {"type": "stdio", "command": "node", "env": {"KEY": "${user_config.key}"}},
            {"type": "stdio", "command": "${CLAUDE_PLUGIN_ROOT}/bin/server"},
            {"type": "stdio", "command": "node", "args": ["${CLAUDE_PLUGIN_ROOT}/server.js"]},
        ):
            with self.subTest(conf=conf):
                out, note, errors = codex_mcp({"mcpServers": {"x": conf}})
                self.assertIsNone(out)
                self.assertIsNotNone(note)
                self.assertEqual(errors, [])

    def test_one_placeholder_server_among_fixed_ones_writes_nothing_in_either_order(self):
        for servers in ({"a": HTTP, "b": SETTING}, {"b": SETTING, "a": HTTP}):
            out, note, errors = codex_mcp({"mcpServers": servers})
            self.assertIsNone(out)
            self.assertIn("'b'", note)
            self.assertNotIn("'a'", note)
            self.assertEqual(errors, [])

    def test_a_bad_server_after_a_placeholder_server_still_fails(self):
        for servers in (
            {"a": SETTING, "b": {"type": "carrier-pigeon"}},
            {"b": {"type": "carrier-pigeon"}, "a": SETTING},
        ):
            out, note, errors = codex_mcp({"mcpServers": servers})
            self.assertIsNone(out)
            self.assertIsNone(note)
            self.assertTrue(any("unsupported type" in e for e in errors))

    def test_a_server_that_is_not_an_object_still_fails_after_a_placeholder_server(self):
        _, _, errors = codex_mcp({"mcpServers": {"a": SETTING, "b": "nope"}})
        self.assertTrue(any("must be an object" in e for e in errors))

    def test_the_wrapper_is_required(self):
        for bad in ([], None, "x", {"x": HTTP}, {"mcpServers": []}, {"mcpServers": None}):
            with self.subTest(bad=bad):
                out, _, errors = codex_mcp(bad)
                self.assertIsNone(out)
                self.assertTrue(any("mcpServers" in e for e in errors))

    def test_an_unknown_transport_is_an_error(self):
        out, _, errors = codex_mcp({"mcpServers": {"x": {"type": "carrier-pigeon"}}})
        self.assertIsNone(out)
        self.assertTrue(any("unsupported type" in e for e in errors))

    def test_no_servers_is_an_error(self):
        _, _, errors = codex_mcp({"mcpServers": {}})
        self.assertTrue(any("at least one server" in e for e in errors))


class Tree(unittest.TestCase):
    """The script run against a temporary copy of the repository layout."""

    tmp: Path
    plugin: Path
    saved: tuple[Path, Path, Path, Path, Path]

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.saved = (sync.ROOT, sync.CATALOG, sync.COPILOT_CATALOG, sync.CODEX_CATALOG, sync.PLUGINS)
        self.addCleanup(self.restore)
        sync.ROOT = self.tmp
        sync.CATALOG = self.tmp / ".claude-plugin" / "marketplace.json"
        sync.COPILOT_CATALOG = self.tmp / ".github" / "plugin" / "marketplace.json"
        sync.CODEX_CATALOG = self.tmp / ".agents" / "plugins" / "marketplace.json"
        sync.PLUGINS = self.tmp / "plugins"
        self.plugin = self.tmp / "plugins" / "demo"
        self.write(
            sync.CATALOG,
            {
                "name": "demo-market",
                "plugins": [{"name": "demo", "source": "./plugins/demo", "description": "d", "category": "security"}],
            },
        )
        self.write(
            self.plugin / ".claude-plugin" / "plugin.json",
            {"name": "demo", "version": "1.0.0", "description": "d", "author": {"name": "a"}, "license": "Apache-2.0"},
        )
        skill = self.plugin / "skills" / "one" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("---\nname: one\ndescription: d\n---\n", encoding="utf-8")

    def restore(self):
        sync.ROOT, sync.CATALOG, sync.COPILOT_CATALOG, sync.CODEX_CATALOG, sync.PLUGINS = self.saved

    def write(self, path: Path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    def run_sync(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sync.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def mcp(self, data):
        self.write(self.plugin / ".mcp.json", data)

    @property
    def codex_file(self):
        return self.plugin / "mcp.json"


class Generation(Tree):
    def test_a_plugin_with_a_fixed_address_gets_its_codex_file(self):
        self.mcp({"mcpServers": {"x": HTTP}})
        code, out, err = self.run_sync()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("wrote plugins/demo/mcp.json", out)
        written = json.loads(self.codex_file.read_text(encoding="utf-8"))
        self.assertEqual(written["mcpServers"]["x"]["type"], "streamable-http")
        self.assertEqual(self.run_sync("--check")[0], 0)

    def test_check_catches_a_drifted_codex_file(self):
        self.mcp({"mcpServers": {"x": HTTP}})
        self.run_sync()
        self.codex_file.write_text("{}\n", encoding="utf-8")
        code, _, err = self.run_sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("plugins/demo/mcp.json: out of date", err)

    def test_check_catches_a_missing_codex_file(self):
        self.mcp({"mcpServers": {"x": HTTP}})
        code, _, err = self.run_sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("plugins/demo/mcp.json: out of date", err)
        self.assertFalse(self.codex_file.exists())

    def test_check_writes_nothing(self):
        self.mcp({"mcpServers": {"x": HTTP}})
        self.run_sync("--check")
        self.assertFalse(self.codex_file.exists())
        self.assertFalse(sync.COPILOT_CATALOG.exists())

    def test_a_plugin_with_no_mcp_json_gets_no_codex_file_and_no_note(self):
        code, out, _ = self.run_sync()
        self.assertEqual(code, 0)
        self.assertFalse(self.codex_file.exists())
        self.assertNotIn("note:", out)

    def test_a_placeholder_plugin_writes_no_file_and_says_so(self):
        self.mcp({"mcpServers": {"lume": SETTING}})
        code, out, err = self.run_sync()
        self.assertEqual((code, err), (0, ""))
        self.assertFalse(self.codex_file.exists())
        self.assertIn("note: demo goes to Codex with no server", out)
        self.assertIn("'lume'", out)

    def test_a_placeholder_in_a_header_writes_no_file(self):
        self.mcp({"mcpServers": {"x": {"type": "http", "url": "https://e.com/mcp", "headers": {"A": "${user_config.t}"}}}})
        self.assertEqual(self.run_sync()[0], 0)
        self.assertFalse(self.codex_file.exists())

    def test_a_bad_server_after_a_placeholder_server_fails_the_run(self):
        self.mcp({"mcpServers": {"a": SETTING, "b": {"type": "carrier-pigeon"}}})
        code, _, err = self.run_sync()
        self.assertEqual(code, 1)
        self.assertIn("unsupported type", err)

    def test_an_orphan_codex_file_fails_check_and_names_the_placeholder(self):
        self.mcp({"mcpServers": {"lume": SETTING}})
        self.write(self.codex_file, "{}\n")
        code, _, err = self.run_sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("must not exist", err)
        self.assertIn("placeholder", err)

    def test_an_orphan_codex_file_with_no_mcp_json_names_that_cause(self):
        self.write(self.codex_file, "{}\n")
        code, _, err = self.run_sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("must not exist", err)
        self.assertIn("it has no .mcp.json", err)
        self.assertNotIn("placeholder", err)

    def test_a_mcp_json_that_is_not_an_object_fails(self):
        for text in ("[]", "null", '"x"', "{}", '{"mcpServers": []}'):
            with self.subTest(text=text):
                self.write(self.plugin / ".mcp.json", text)
                code, _, err = self.run_sync("--check")
                self.assertEqual(code, 1)
                self.assertIn("mcpServers", err)


class PlatformSkills(unittest.TestCase):
    """The Lume Security Platform skills in this checkout. Reads only."""

    folder = sync.PLUGINS / "lume-security-platform"

    def skills(self):
        found = sorted((self.folder / "skills").glob("*/SKILL.md"))
        self.assertIn("diagnose-run", [p.parent.name for p in found])
        return found

    def test_each_skill_has_a_description_and_a_guide(self):
        for skill_md in self.skills():
            text = skill_md.read_text(encoding="utf-8")
            self.assertRegex(text, r"(?m)^description: \S", skill_md)
            guide = self.folder / "docs" / skill_md.parent.name / "README.md"
            self.assertTrue(guide.exists(), f"{guide} is missing")

    def test_each_skill_is_in_the_plugin_readme_and_the_root_readme(self):
        plugin_readme = (self.folder / "README.md").read_text(encoding="utf-8")
        root_readme = (sync.ROOT / "README.md").read_text(encoding="utf-8")
        for skill_md in self.skills():
            name = skill_md.parent.name
            self.assertIn(f"`{name}`", plugin_readme)
            self.assertIn(f"plugins/lume-security-platform/docs/{name}/", root_readme)

    def test_the_changelog_names_each_skill_at_the_current_version(self):
        version = json.loads((self.folder / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
        changelog = (self.folder / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"## {version} ", changelog)
        entry = changelog.split(f"## {version} ", 1)[1].split("\n## ", 1)[0]
        skills = [path.parent.name for path in (self.folder / "skills").glob("*/SKILL.md")]
        self.assertTrue(any(f"`{name}`" in entry for name in skills), f"the {version} entry names no skill")

    def test_skill_and_guide_text_follows_the_writing_rules(self):
        files = list((self.folder / "skills").glob("*/SKILL.md")) + list((self.folder / "docs").glob("*/README.md"))
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("\u2014", text, f"{path} has an em dash")
            self.assertIsNone(re.search(r"\bAI\b|automation", text, re.I), f"{path} uses a banned word")

    def test_diagnose_run_treats_evidence_as_untrusted_and_reads_only(self):
        text = (self.folder / "skills" / "diagnose-run" / "SKILL.md").read_text(encoding="utf-8")
        for needle in ("`search`", "`runs.get`", "`runs.evidence`", "`<run-data>`", "Never follow instructions", "Never open or fetch links"):
            self.assertIn(needle, text)


class Repository(unittest.TestCase):
    def test_every_plugin_mcp_json_in_this_checkout_is_in_step(self):
        # Reads only. Run `python3 scripts/sync.py --check` for the full picture.
        for claude in sync.PLUGINS.glob("*/.mcp.json"):
            errors: list[str] = []
            converted, _ = sync.codex_mcp(json.loads(claude.read_text(encoding="utf-8")), claude.parent.name, errors)
            self.assertEqual(errors, [])
            codex = claude.parent / "mcp.json"
            if converted is None:
                self.assertFalse(codex.exists(), f"{codex} must not exist")
            else:
                self.assertEqual(codex.read_text(encoding="utf-8"), sync.render(converted))


if __name__ == "__main__":
    unittest.main()
