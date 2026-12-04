#!/usr/bin/env python3
"""Keep the Copilot and Codex files in step with the Claude ones.

Two files are written by hand:

  .claude-plugin/marketplace.json                the catalog
  plugins/<plugin>/.claude-plugin/plugin.json    one manifest per plugin

Three are generated from them by this script:

  .github/plugin/marketplace.json                GitHub Copilot catalog
  .agents/plugins/marketplace.json               Codex catalog
  plugins/<plugin>/.codex-plugin/plugin.json     Codex manifest
  plugins/<plugin>/mcp.json                      Codex MCP servers, only for a
                                                 plugin that has a .mcp.json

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
# `${user_config.KEY}` in a Claude `.mcp.json` becomes the `{KEY}` placeholder
# Codex asks the person to fill in. Codex also wants a concrete URL beside the
# templates, so each KEY needs an example value here.
USER_CONFIG_REF = re.compile(r"\$\{user_config\.([A-Za-z_][A-Za-z0-9_]*)\}")
USER_CONFIG_EXAMPLES = {"lume_address": "yourcompany.lumesecurity.com"}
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


def codex_mcp(mcp: dict, manifest: dict, name: str, errors: list[str]) -> dict | None:
    """The Codex mcp.json for a plugin's Claude .mcp.json, or None if unusable."""
    # Claude Code also accepts the server map without the `mcpServers` wrapper.
    servers = mcp.get("mcpServers", mcp)
    if not isinstance(servers, dict) or not servers:
        errors.append(f"{name}: .mcp.json must hold at least one server")
        return None
    declared = set(manifest.get("userConfig") or {})
    out_servers: dict = {}
    for server, conf in servers.items():
        if not isinstance(conf, dict):
            errors.append(f"{name}: .mcp.json server {server!r} must be an object")
            continue
        transport = conf.get("type", "stdio" if "command" in conf else "")
        if transport not in CODEX_TRANSPORTS:
            errors.append(f"{name}: .mcp.json server {server!r} has unsupported type {transport!r}")
            continue
        out = {**conf, "type": CODEX_TRANSPORTS[transport]}
        keys: list[str] = []
        for field in ("url", "headers", "args", "env"):
            keys += USER_CONFIG_REF.findall(json.dumps(conf.get(field, "")))
        for key in sorted(set(keys)):
            if key not in declared:
                errors.append(f"{name}: .mcp.json uses ${{user_config.{key}}} but plugin.json has no userConfig.{key}")
        url = conf.get("url")
        if isinstance(url, str) and USER_CONFIG_REF.search(url):
            missing = [k for k in USER_CONFIG_REF.findall(url) if k not in USER_CONFIG_EXAMPLES]
            if missing:
                errors.append(f"{name}: add an example value for {missing} to USER_CONFIG_EXAMPLES in scripts/sync.py")
                continue
            out["url"] = USER_CONFIG_REF.sub(lambda m: USER_CONFIG_EXAMPLES[m.group(1)], url)
            template = USER_CONFIG_REF.sub(lambda m: "{" + m.group(1) + "}", url)
            out["extensions"] = {"com.openai": {"urlTemplates": [template]}}
        out_servers[server] = out
    return {"$schema": CODEX_MCP_SCHEMA, "mcpServers": out_servers}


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


def main() -> int:
    check_only = "--check" in sys.argv[1:]
    errors: list[str] = []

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
            if claude_mcp.exists():
                mcp = load(claude_mcp, errors)
                converted = codex_mcp(mcp, manifest, name, errors) if isinstance(mcp, dict) else None
                if converted is not None:
                    generated[codex_mcp_file] = render(converted)
            elif codex_mcp_file.exists():
                errors.append(f"plugins/{name}/mcp.json is generated from .mcp.json, which is missing")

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

    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"OK: {len(listed)} plugin(s), catalogs in step")
    return 0


if __name__ == "__main__":
    sys.exit(main())
