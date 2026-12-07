#!/usr/bin/env python3
"""Keep the Copilot and Codex files in step with the Claude ones.

Written by hand:

  .claude-plugin/marketplace.json                the catalog
  plugins/<plugin>/.claude-plugin/plugin.json    one manifest per plugin
  plugins/<plugin>/.mcp.json                     MCP servers, only in a plugin
                                                 that carries one

Generated from them by this script:

  .github/plugin/marketplace.json                GitHub Copilot catalog
  .agents/plugins/marketplace.json               Codex catalog
  plugins/<plugin>/.codex-plugin/plugin.json     Codex manifest
  plugins/<plugin>/mcp.json                      Codex MCP servers, only for a
                                                 plugin with no placeholder
                                                 anywhere in .mcp.json

Run `python3 scripts/sync.py` after editing a hand-written file.
`python3 scripts/sync.py --check` writes nothing and fails if a generated
file is out of date or a plugin breaks the layout in plugins/README.md.

Standard library only.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / ".claude-plugin" / "marketplace.json"
COPILOT_CATALOG = ROOT / ".github" / "plugin" / "marketplace.json"
CODEX_CATALOG = ROOT / ".agents" / "plugins" / "marketplace.json"
PLUGINS = ROOT / "plugins"

NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SEMVER = re.compile(r"^\d+\.\d+\.\d+([-+][0-9A-Za-z.-]+)?$")
# Claude Code refuses these as plugin names.
RESERVED_PREFIXES = ("claude-", "anthropic-")
# Copied from the Claude manifest into the Codex one. Any other key already
# in the Codex manifest (for example `interface`, which the OpenAI directory
# listing needs) is kept as it is.
SHARED_KEYS = ("name", "version", "description", "author", "homepage", "repository", "license", "keywords")
DEFAULT_CODEX_CATEGORY = "Productivity"
# A server entry holding one of these is filled in by Claude Code, from an
# install setting or from the plugin's own path. Codex has no way to take that
# value, so a plugin with a placeholder in any server gets no mcp.json: its
# README tells Codex users to add the server by hand.
PLACEHOLDERS = ("${user_config.", "${CLAUDE_PLUGIN_ROOT}")
CODEX_MCP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
# Claude Code says `http`; the portable MCP format says `streamable-http`.
CODEX_TRANSPORTS = {"http": "streamable-http", "sse": "sse", "stdio": "stdio"}


def load(path: Path, errors: list[str]):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        errors.append(f"{path.relative_to(ROOT)}: missing")
    except json.JSONDecodeError as exc:
        errors.append(f"{path.relative_to(ROOT)}: not valid JSON ({exc})")
    return None


def render(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def skill_name(skill_md: Path) -> str | None:
    """The `name:` in a SKILL.md front matter block, or None."""
    lines = skill_md.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        match = re.match(r"^name:\s*(.+?)\s*$", line)
        if match:
            return match.group(1).strip("\"'")
    return None


def check_plugin(entry: dict, errors: list[str]) -> dict | None:
    """Check one catalog entry and its folder. Returns the Claude manifest."""
    name = entry.get("name")
    if not isinstance(name, str) or not NAME.match(name):
        errors.append(f"catalog: plugin name {name!r} must be lowercase words joined by hyphens")
        return None
    if name.startswith(RESERVED_PREFIXES):
        errors.append(f"{name}: a plugin name may not start with 'claude-' or 'anthropic-'")
    if entry.get("source") != f"./plugins/{name}":
        errors.append(f"{name}: catalog source must be './plugins/{name}', found {entry.get('source')!r}")
    if not entry.get("description"):
        errors.append(f"{name}: catalog entry needs a description")

    folder = PLUGINS / name
    if not folder.is_dir():
        errors.append(f"{name}: plugins/{name}/ does not exist")
        return None
    manifest = load(folder / ".claude-plugin" / "plugin.json", errors)
    if manifest is None:
        return None
    if manifest.get("name") != name:
        errors.append(f"{name}: plugin.json name is {manifest.get('name')!r}; it must equal the catalog name")
    if not SEMVER.match(str(manifest.get("version", ""))):
        errors.append(f"{name}: plugin.json needs a version like 1.2.3")
    for key in ("description", "author", "license"):
        if not manifest.get(key):
            errors.append(f"{name}: plugin.json needs {key}")

    skills = sorted((folder / "skills").glob("*/SKILL.md"))
    if not skills:
        errors.append(f"{name}: no skills/<skill>/SKILL.md found")
    for skill_md in skills:
        declared = skill_name(skill_md)
        if declared != skill_md.parent.name:
            errors.append(
                f"{skill_md.relative_to(ROOT)}: front matter name is {declared!r}; "
                f"it must equal the folder name {skill_md.parent.name!r}"
            )
    return manifest


def codex_manifest(manifest: dict, existing: dict | None) -> dict:
    out = {key: manifest[key] for key in SHARED_KEYS if key in manifest}
    out["skills"] = "./skills/"
    for key, value in (existing or {}).items():
        if key not in SHARED_KEYS and key != "skills":
            out[key] = value
    return out


def codex_mcp(mcp, name: str, errors: list[str]) -> tuple[dict | None, str | None]:
    """The Codex mcp.json for a plugin's Claude .mcp.json, as (file, note).

    Every server is checked, whatever the others hold, so the result does not
    depend on their order. Returns (None, None) when the file is unusable (the
    reasons are added to errors), and (None, note) when it is fine but no
    Codex file can be written: a server holds a placeholder. The note says
    which servers.
    """
    servers = mcp.get("mcpServers") if isinstance(mcp, dict) else None
    if not isinstance(servers, dict):
        errors.append(f"{name}: .mcp.json must be a JSON object holding an object named mcpServers")
        return None, None
    if not servers:
        errors.append(f"{name}: .mcp.json must hold at least one server")
        return None, None
    problems = len(errors)
    out_servers: dict = {}
    placeholder_servers: list[str] = []
    for server, conf in servers.items():
        if not isinstance(conf, dict):
            errors.append(f"{name}: .mcp.json server {server!r} must be an object")
            continue
        transport = conf.get("type", "stdio" if "command" in conf else "")
        if transport not in CODEX_TRANSPORTS:
            errors.append(f"{name}: .mcp.json server {server!r} has unsupported type {transport!r}")
            continue
        if any(marker in json.dumps(conf) for marker in PLACEHOLDERS):
            placeholder_servers.append(server)
            continue
        out_servers[server] = {**conf, "type": CODEX_TRANSPORTS[transport]}
    if len(errors) > problems:
        return None, None
    if placeholder_servers:
        listed = ", ".join(repr(s) for s in sorted(placeholder_servers))
        return None, f"server {listed} holds a placeholder (${{user_config.}} or ${{CLAUDE_PLUGIN_ROOT}}) that Codex cannot fill in"
    return {"$schema": CODEX_MCP_SCHEMA, "mcpServers": out_servers}, None


def codex_catalog(catalog: dict) -> dict:
    return {
        "name": catalog.get("name"),
        "interface": {"displayName": catalog.get("owner", {}).get("name", catalog.get("name"))},
        "plugins": [
            {
                "name": entry.get("name"),
                "source": {"source": "local", "path": entry.get("source")},
                "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                "category": str(entry.get("category") or DEFAULT_CODEX_CATEGORY).title(),
            }
            for entry in catalog.get("plugins", [])
        ],
    }


def main(argv: list[str] | None = None) -> int:
    check_only = "--check" in (sys.argv[1:] if argv is None else argv)
    errors: list[str] = []
    notes: list[str] = []

    catalog = load(CATALOG, errors)
    if catalog is None:
        print("\n".join(errors), file=sys.stderr)
        return 1
    entries = catalog.get("plugins")
    if not isinstance(entries, list):
        print(".claude-plugin/marketplace.json: plugins must be a list", file=sys.stderr)
        return 1

    generated: dict[Path, str] = {
        COPILOT_CATALOG: render(catalog),
        CODEX_CATALOG: render(codex_catalog(catalog)),
    }

    listed: set[str] = set()
    for entry in entries:
        name = entry.get("name") if isinstance(entry, dict) else None
        if name in listed:
            errors.append(f"catalog: {name} is listed twice")
            continue
        manifest = check_plugin(entry, errors) if isinstance(entry, dict) else None
        if isinstance(name, str):
            listed.add(name)
        if manifest is not None and isinstance(name, str):
            target = PLUGINS / name / ".codex-plugin" / "plugin.json"
            existing = load(target, []) if target.exists() else None
            generated[target] = render(codex_manifest(manifest, existing))
            claude_mcp = PLUGINS / name / ".mcp.json"
            codex_mcp_file = PLUGINS / name / "mcp.json"
            converted = None
            cause = "it has no .mcp.json"
            if claude_mcp.exists():
                problems = len(errors)
                mcp = load(claude_mcp, errors)
                if len(errors) > problems:
                    cause = "its .mcp.json could not be read"
                else:
                    converted, note = codex_mcp(mcp, name, errors)
                    cause = note or "its .mcp.json has errors, listed above"
                    if note:
                        notes.append(f"note: {name} goes to Codex with no server: {note}")
            if converted is not None:
                generated[codex_mcp_file] = render(converted)
            elif codex_mcp_file.exists():
                errors.append(f"plugins/{name}/mcp.json must not exist: it is generated from .mcp.json, and {cause}")

    on_disk = {p.name for p in PLUGINS.iterdir() if p.is_dir()} if PLUGINS.is_dir() else set()
    for name in sorted(on_disk - listed):
        errors.append(f"plugins/{name}/ is not listed in .claude-plugin/marketplace.json")

    stale = [p for p, text in generated.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
    if check_only:
        errors.extend(f"{p.relative_to(ROOT)}: out of date; run python3 scripts/sync.py" for p in stale)
    elif not errors:
        for path in stale:
            path.parent.mkdir(parents=True, exist_ok=True)
            _ = path.write_text(generated[path], encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT)}")

    for note in notes:
        print(note)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"OK: {len(listed)} plugin(s), catalogs in step")
    return 0


if __name__ == "__main__":
    sys.exit(main())
