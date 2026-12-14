#!/usr/bin/env python3
"""Scaffold, or audit, an agent-faculty repository.

  scaffold.py config --target DIR        print the values the kit resolved for DIR
  scaffold.py init   --target DIR        create every missing file (never overwrites)
  scaffold.py audit  --target DIR        compare DIR with the standard, write DIR/.scaffolding/MIGRATION-PLAN.md

Standard layout (see README.md):

  Skills/<skill>/SKILL.md          Agents/<agent>.agent.md
  apm.yml                          LICENSE  GLOSSARY.md  INSTALL.md
  .claude-plugin/{plugin,marketplace}.json
  .github/plugin/plugin.json       .codex-plugin/plugin.json
  .cursor-plugin/plugin.json       .antigravity-plugin/plugin.json

Python 3.8+, standard library only.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
TEMPLATES = KIT / "templates"
CONFIG_REL = ".scaffolding/scaffold.config.json"
TODO = "TODO(scaffold)"
SKIP_DIRS = {".git", "node_modules", ".scaffolding", ".harness", ".venv", "venv", "__pycache__"}
DEFAULT_TARGETS = ["copilot", "claude", "cursor", "codex", "gemini", "opencode",
                   "antigravity", "hermes", "grok-build", "grok-bot"]
MANIFESTS = [".claude-plugin/plugin.json", ".github/plugin/plugin.json", ".codex-plugin/plugin.json",
             ".cursor-plugin/plugin.json", ".antigravity-plugin/plugin.json"]
MARKETPLACE = ".claude-plugin/marketplace.json"
DOC_HEADINGS = {
    "GLOSSARY.md": ["## Language", "## Relationships", "## Flagged ambiguities"],
    "INSTALL.md": ["## 1. APM", "## 2. Harness plugin", "## 3. Open standard", "## Verify"],
}


# ---------------------------------------------------------------- small parsers

def read(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def read_json(path):
    text = read(path)
    if text is None:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return "INVALID"


def unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        if value[0] == '"':
            try:
                return json.loads(value)
            except ValueError:
                pass
        return value[1:-1]
    return value


def parse_simple_yaml(text):
    """Top-level `key: scalar` and `key:` + `- item` lists. Enough for apm.yml and frontmatter."""
    data, key = {}, None
    for line in (text or "").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"\s+-\s+(.*)$", line)
        if item and key:
            if not isinstance(data.get(key), list):
                data[key] = []
            data[key].append(unquote(item.group(1)))
            continue
        pair = re.match(r"([A-Za-z0-9_-]+):\s*(.*)$", line)
        if pair:
            key = pair.group(1)
            data[key] = unquote(pair.group(2)) if pair.group(2) else ""
    return data


def frontmatter(text):
    match = re.match(r"---\n(.*?)\n---", text or "", re.S)
    return parse_simple_yaml(match.group(1)) if match else None


def git(root, *args):
    try:
        out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def render(template, ctx):
    """{{key}}, {{#key}}..{{/key}} (list or truthy; {{.}} is the item), {{^key}}..{{/key}}."""
    template = re.sub(r"^[ \t]*(\{\{[#^/]\w+\}\})[ \t]*\n", r"\1", template, flags=re.M)

    def section(match):
        kind, key, body = match.groups()
        value = ctx.get(key)
        if kind == "^":
            return "" if value else render(body, ctx)
        if isinstance(value, list):
            return "".join(render(body, dict(ctx, **{".": item})) for item in value)
        return render(body, ctx) if value else ""

    template = re.sub(r"\{\{([#^])(\w+)\}\}(.*?)\{\{/\2\}\}", section, template, flags=re.S)
    return re.sub(r"\{\{([\w.]+)\}\}", lambda m: str(ctx.get(m.group(1), m.group(0))), template)


# ---------------------------------------------------------------- discovery

def discover(root):
    """Find skills and agents, split into canonical (standard path) and legacy (needs a move)."""
    found = {"skills": [], "agents": [], "legacy_skills": [], "legacy_agents": []}
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (Path(current) / d).is_symlink())
        rel = Path(current).relative_to(root)
        if "SKILL.md" in files:
            if len(rel.parts) == 2 and rel.parts[0] == "Skills":
                found["skills"].append(rel.name)
            else:
                found["legacy_skills"].append((rel.name, rel.as_posix()))
            dirs[:] = []
            continue
        if rel.name.lower() == "agents":
            for name in sorted(files):
                path = Path(current) / name
                if not name.endswith(".md") or path.is_symlink():
                    continue
                meta = frontmatter(read(path))
                if not meta or "description" not in meta:
                    continue
                if rel.as_posix() == "Agents" and name.endswith(".agent.md"):
                    found["agents"].append(name[:-len(".agent.md")])
                else:
                    agent = name[:-len(".agent.md")] if name.endswith(".agent.md") else name[:-3]
                    found["legacy_agents"].append((agent, (rel / name).as_posix()))
    return found


# ---------------------------------------------------------------- configuration

def resolve_config(root, config_path=None):
    """Layer: defaults < git < existing plugin manifest < apm.yml < scaffold.config.json."""
    cfg = {"version": "0.1.0", "license": "MIT", "category": "productivity",
           "targets": list(DEFAULT_TARGETS), "year": datetime.date.today().year,
           "clone_root": "/Users/Shared/agent/repos/clone"}
    sources = {}

    def layer(values, source):
        for key, value in values.items():
            if value not in (None, "", []):
                cfg[key] = value
                sources[key] = source

    remote = git(root, "remote", "get-url", "origin")
    match = re.search(r"[:/]([^/:]+)/([^/]+?)(?:\.git)?/?$", remote)
    if match:
        layer({"owner": match.group(1), "repo": match.group(2)}, "git remote")
    layer({"author_name": git(root, "config", "user.name")}, "git config")

    for rel in MANIFESTS:
        manifest = read_json(root / rel)
        if isinstance(manifest, dict):
            author = manifest.get("author") if isinstance(manifest.get("author"), dict) else {}
            repo_url = manifest.get("repository") or ""
            repo_match = re.search(r"github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$", repo_url)
            layer({"name": manifest.get("name"), "version": manifest.get("version"),
                   "description": manifest.get("description"), "license": manifest.get("license"),
                   "keywords": manifest.get("keywords"), "repository": repo_url,
                   "author_name": author.get("name"), "author_url": author.get("url"),
                   "owner": repo_match.group(1) if repo_match else None,
                   "repo": repo_match.group(2) if repo_match else None}, rel)
            break
    market = read_json(root / MARKETPLACE)
    if isinstance(market, dict):
        layer({"marketplace_name": market.get("name"),
               "marketplace_description": market.get("description")}, MARKETPLACE)

    apm = parse_simple_yaml(read(root / "apm.yml"))
    layer({"name": apm.get("name"), "version": apm.get("version"), "description": apm.get("description"),
           "author_name": apm.get("author"), "license": apm.get("license"),
           "targets": apm.get("targets")}, "apm.yml")

    explicit_path = Path(config_path) if config_path else root / CONFIG_REL
    explicit = read_json(explicit_path)
    if explicit == "INVALID" or (config_path and explicit is None):
        sys.exit(f"error: cannot read config {explicit_path}")
    if isinstance(explicit, dict):
        layer({k: v for k, v in explicit.items() if not k.startswith("_")}, explicit_path.name)

    unresolved = []

    def default(key, value, placeholder=False):
        if key not in cfg:
            cfg[key] = value
            sources[key] = "default"
            if placeholder:
                unresolved.append(key)

    default("repo", root.name)
    default("owner", "OWNER", placeholder=True)
    default("name", re.sub(r"[^a-z0-9]+", "-", cfg["repo"].lower()).strip("-"))
    default("title", re.sub(r"[-_]+", " ", cfg["repo"]).strip())
    default("description", f"{TODO}: one sentence saying what this faculty does.", placeholder=True)
    default("author_name", "AUTHOR", placeholder=True)
    default("author_url", f"https://github.com/{cfg['owner']}")
    default("repository", f"https://github.com/{cfg['owner']}/{cfg['repo']}")
    default("marketplace_name", cfg["owner"].lower())
    default("marketplace_description",
            f"{cfg['author_name']}'s agent faculties, as installable Claude Code plugins.")
    default("keywords", ["faculties", "skills", "agents"])
    unresolved += [k for k, v in cfg.items() if isinstance(v, str) and TODO in v and k not in unresolved]
    cfg["_sources"], cfg["_unresolved"] = sources, unresolved
    return cfg


# ---------------------------------------------------------------- expected content

def expected_manifests(cfg, skills, agents):
    base = {"name": cfg["name"], "version": cfg["version"], "description": cfg["description"]}
    full = dict(base, author={"name": cfg["author_name"], "url": cfg["author_url"]},
                repository=cfg["repository"], license=cfg["license"], keywords=cfg["keywords"])

    def with_parts(skill_value, agent_value):
        manifest = dict(full)
        if skills:
            manifest["skills"] = skill_value
        if agents and agent_value is not None:
            manifest["agents"] = agent_value
        return manifest

    return {
        ".claude-plugin/plugin.json": with_parts([f"./Skills/{s}" for s in skills],
                                                 [f"./Agents/{a}.agent.md" for a in agents]),
        ".github/plugin/plugin.json": with_parts("Skills/", "Agents/"),
        ".codex-plugin/plugin.json": with_parts("./Skills/", None),
        ".cursor-plugin/plugin.json": with_parts("./Skills/", "./Agents/"),
        ".antigravity-plugin/plugin.json": dict(base, **({"skills": ["./Skills"]} if skills else {})),
    }


def expected_marketplace(cfg):
    return {"name": cfg["marketplace_name"],
            "owner": {"name": cfg["author_name"], "url": cfg["author_url"]},
            "description": cfg["marketplace_description"],
            "plugins": [{"name": cfg["name"], "source": "./", "version": cfg["version"],
                         "description": cfg["description"], "category": cfg["category"],
                         "keywords": cfg["keywords"]}]}


def expected_apm(cfg):
    lines = [f"name: {cfg['name']}", f"version: {cfg['version']}",
             f"description: {json.dumps(cfg['description'], ensure_ascii=False)}",
             f"author: {cfg['author_name']}", f"license: {cfg['license']}", "targets:"]
    lines += [f"  - {t}" for t in cfg["targets"]] + ["includes: auto", ""]
    return "\n".join(lines)


def template_context(cfg, skills, agents):
    ctx = {k: v for k, v in cfg.items() if not k.startswith("_")}
    ctx.update(skills=skills, agents=agents, has_agents=bool(agents), has_skills=bool(skills),
               skills_sp=" ".join(skills), agents_sp=" ".join(agents),
               slug=f"{cfg['owner']}/{cfg['repo']}", agent_cell="yes" if agents else "no",
               first_skill=skills[0] if skills else "<skill>", todo=TODO,
               targets_code=", ".join(f"`{t}`" for t in cfg["targets"]))
    return ctx


def dump(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------- init

def cmd_init(args):
    root = Path(args.target).resolve()
    if not root.is_dir():
        sys.exit(f"error: {root} is not a directory")
    cfg = resolve_config(root, args.config)
    found = discover(root)
    skills = sorted(set(found["skills"]) | set(args.skill))
    agents = sorted(set(found["agents"]) | set(args.agent))
    ctx = template_context(cfg, skills, agents)
    actions = []

    def write(rel, content, regenerate=False):
        path = root / rel
        exists = path.exists()
        if exists and not (regenerate and args.sync_manifests):
            actions.append(("skip", rel))
            return
        if exists and read(path) == content:
            actions.append(("same", rel))
            return
        actions.append(("update" if exists else "create", rel))
        if not args.dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    for skill in args.skill:
        write(f"Skills/{skill}/SKILL.md", render(read(TEMPLATES / "SKILL.md.tmpl"), dict(ctx, skill=skill)))
    for agent in args.agent:
        write(f"Agents/{agent}.agent.md",
              render(read(TEMPLATES / "agent.md.tmpl"), dict(ctx, agent=agent, skill=agent)))
    for rel, manifest in expected_manifests(cfg, skills, agents).items():
        write(rel, dump(manifest), regenerate=True)
    market = expected_marketplace(cfg)
    current = read_json(root / MARKETPLACE)
    if isinstance(current, dict) and isinstance(current.get("plugins"), list):
        # Keep other plugins and hand-written listing text; refresh only the identity fields.
        entry = market["plugins"][0]
        kept = [p for p in current["plugins"] if isinstance(p, dict) and p.get("name") != cfg["name"]]
        mine = next((p for p in current["plugins"] if isinstance(p, dict) and p.get("name") == cfg["name"]), {})
        market = dict(current, name=market["name"], owner=market["owner"],
                      plugins=[dict(entry, **{k: mine[k] for k in ("description", "category", "keywords")
                                              if k in mine})] + kept)
    write(MARKETPLACE, dump(market), regenerate=True)
    write("apm.yml", expected_apm(cfg), regenerate=True)
    other_license = next((n for n in os.listdir(root) if n.lower() in ("license.md", "license.txt", "licence")), None)
    if other_license:
        actions.append(("manual", f"LICENSE (rename {other_license} to LICENSE)"))
    elif cfg["license"] == "MIT":
        write("LICENSE", render(read(TEMPLATES / "LICENSE.MIT.tmpl"), ctx))
    elif not (root / "LICENSE").exists():
        actions.append(("manual", f"LICENSE (no template for {cfg['license']}; add the text yourself)"))
    write("GLOSSARY.md", render(read(TEMPLATES / "GLOSSARY.md.tmpl"), ctx))
    write("INSTALL.md", render(read(TEMPLATES / "INSTALL.md.tmpl"), ctx))

    prefix = "(dry run) " if args.dry_run else ""
    for action, rel in actions:
        print(f"{prefix}{action:7} {rel}")
    if not skills and not found["legacy_skills"]:
        print("note: no skills found. Add one with --skill NAME, then re-run with --sync-manifests.")
    if found["legacy_skills"] or found["legacy_agents"]:
        print("note: skills/agents exist outside Skills/ and Agents/. Run `audit` for the moves.")
    if cfg["_unresolved"]:
        print(f"note: placeholder values used for: {', '.join(cfg['_unresolved'])}. "
              f"Set them in {CONFIG_REL} and re-run with --sync-manifests.")
    return 0


# ---------------------------------------------------------------- audit

def diff_json(expected, actual, prefix=""):
    """Field-level differences; keys only in `actual` are allowed."""
    out = []
    for key, want in expected.items():
        label = f"{prefix}{key}"
        if key not in actual:
            out.append(f"add `{label}`: `{json.dumps(want, ensure_ascii=False)}`")
        elif isinstance(want, dict) and isinstance(actual[key], dict):
            out += diff_json(want, actual[key], f"{label}.")
        elif actual[key] != want:
            out.append(f"change `{label}` from `{json.dumps(actual[key], ensure_ascii=False)}` "
                       f"to `{json.dumps(want, ensure_ascii=False)}`")
    return out


def audit(root, cfg):
    found = discover(root)
    moves, notes = [], []
    skills, agents = list(found["skills"]), list(found["agents"])

    top = {name.lower(): name for name in os.listdir(root)}
    for wanted in ("Skills", "Agents"):
        actual = top.get(wanted.lower())
        if actual and actual != wanted:
            moves.append((f"Rename `{actual}/` to `{wanted}/` (two steps, so it works on "
                          f"case-insensitive filesystems)",
                          f"git mv {actual} {actual}.tmp && git mv {actual}.tmp {wanted}"))
    for name, rel in found["legacy_skills"]:
        parts = Path(rel).parts
        if name in skills:
            notes.append(f"`{rel}` duplicates skill `{name}` already in `Skills/`. If it is an "
                         f"installed copy, leave or delete it; do not ship two.")
            continue
        skills.append(name)
        if len(parts) == 2 and parts[0].lower() == "skills":
            continue  # covered by the directory rename
        moves.append((f"Move skill `{name}` into `Skills/` (skip if `{rel}` is a private, "
                      f"project-local skill you do not ship)",
                      f"mkdir -p Skills && git mv {rel} Skills/{name}"))
    for name, rel in found["legacy_agents"]:
        parts = Path(rel).parts
        if name in agents:
            notes.append(f"`{rel}` duplicates agent `{name}` already in `Agents/`.")
            continue
        agents.append(name)
        if len(parts) == 2 and parts[0].lower() == "agents":
            source = f"Agents/{parts[1]}"
            if source == f"Agents/{name}.agent.md":
                continue  # only the directory case is wrong
            moves.append((f"Rename agent `{name}` to the `.agent.md` suffix",
                          f"git mv {source} Agents/{name}.agent.md"))
        else:
            moves.append((f"Move agent `{name}` into `Agents/` (skip if it is project-local)",
                          f"mkdir -p Agents && git mv {rel} Agents/{name}.agent.md"))
    skills.sort()
    agents.sort()

    files, manual = [], []  # files: (rel, status, [details])
    for rel, want in expected_manifests(cfg, skills, agents).items():
        actual = read_json(root / rel)
        if actual is None:
            files.append((rel, "MISSING", []))
        elif not isinstance(actual, dict):
            files.append((rel, "DRIFT", ["file is not a valid JSON object; regenerate it"]))
        else:
            details = diff_json(want, actual)
            files.append((rel, "DRIFT" if details else "OK", details))

    market, want = read_json(root / MARKETPLACE), expected_marketplace(cfg)
    if market is None:
        files.append((MARKETPLACE, "MISSING", []))
    elif not isinstance(market, dict):
        files.append((MARKETPLACE, "DRIFT", ["file is not a valid JSON object; regenerate it"]))
    else:
        details = diff_json({"name": want["name"], "owner": want["owner"]}, market)
        if not market.get("description"):
            details.append("add a `description` for the marketplace")
        entry = next((p for p in market.get("plugins") or []
                      if isinstance(p, dict) and p.get("name") == cfg["name"]), None)
        if entry is None:
            details.append(f"add a `plugins` entry named `{cfg['name']}`")
        else:
            details += diff_json({"source": "./", "version": cfg["version"]}, entry, "plugins[].")
            details += [f"add `plugins[].{k}`" for k in ("description", "category", "keywords") if not entry.get(k)]
        files.append((MARKETPLACE, "DRIFT" if details else "OK", details))

    apm_text = read(root / "apm.yml")
    if apm_text is None:
        files.append(("apm.yml", "MISSING", []))
    else:
        apm = parse_simple_yaml(apm_text)
        want = {"name": cfg["name"], "version": cfg["version"], "description": cfg["description"],
                "author": cfg["author_name"], "license": cfg["license"], "targets": cfg["targets"],
                "includes": "auto"}
        details = diff_json(want, apm)
        files.append(("apm.yml", "DRIFT" if details else "OK", details))

    license_text = read(root / "LICENSE")
    if license_text is None:
        alt = next((n for n in os.listdir(root) if n.lower() in ("license.md", "license.txt", "licence")), None)
        files.append(("LICENSE", "DRIFT" if alt else "MISSING", [f"rename `{alt}` to `LICENSE`"] if alt else []))
    else:
        details = []
        if cfg["license"] == "MIT" and "MIT License" not in license_text:
            details.append("manifests declare `MIT` but the text is not the MIT license; make them agree")
        files.append(("LICENSE", "DRIFT" if details else "OK", details))

    for rel, headings in DOC_HEADINGS.items():
        text = read(root / rel)
        if text is None:
            files.append((rel, "MISSING", []))
            continue
        details = [f"add a `{h}` section" for h in headings if h not in text]
        if rel == "INSTALL.md":
            slug = f"{cfg['owner']}/{cfg['repo']}"
            if slug not in text:
                details.append(f"install commands should reference `{slug}`")
            details += [f"mention skill `{s}` (`Skills/{s}`)" for s in skills if f"Skills/{s}" not in text
                        and not re.search(rf"SKILLS=.*\b{re.escape(s)}\b", text)]
            details += [f"mention agent `{a}` (`Agents/{a}.agent.md`)" for a in agents
                        if f"{a}.agent.md" not in text and not re.search(rf"AGENTS=.*\b{re.escape(a)}\b", text)]
        files.append((rel, "DRIFT" if details else "OK", details))

    canonical = set(found["skills"])
    for skill in skills:
        rel = f"Skills/{skill}/SKILL.md"
        path = root / rel if skill in canonical else root / dict(found["legacy_skills"])[skill] / "SKILL.md"
        meta = frontmatter(read(path))
        details = []
        if meta is None:
            details.append("add YAML frontmatter with `name` and `description`")
        else:
            if meta.get("name") != skill:
                details.append(f"set frontmatter `name: {skill}` (must equal the directory name; "
                               f"found `{meta.get('name')}`)")
            if not meta.get("description"):
                details.append("add a frontmatter `description`")
        files.append((rel, "DRIFT" if details else "OK", details))
    canonical = set(found["agents"])
    for agent in agents:
        rel = f"Agents/{agent}.agent.md"
        path = root / rel if agent in canonical else root / dict(found["legacy_agents"])[agent]
        meta = frontmatter(read(path)) or {}
        details = []
        if meta.get("name") != agent:
            details.append(f"set frontmatter `name: {agent}` (found `{meta.get('name')}`)")
        if not meta.get("description"):
            details.append("add a frontmatter `description`")
        files.append((rel, "DRIFT" if details else "OK", details))

    if not skills:
        manual.append("No skills found. A faculty ships at least one: "
                      "`scaffold.py init --target . --skill <name>`.")
    for rel in ["GLOSSARY.md", "INSTALL.md", "apm.yml", MARKETPLACE] + MANIFESTS + \
               [f"Skills/{s}/SKILL.md" for s in found["skills"]] + \
               [f"Agents/{a}.agent.md" for a in found["agents"]]:
        count = (read(root / rel) or "").count(TODO)
        if count:
            manual.append(f"`{rel}`: replace {count} `{TODO}` placeholder(s) with real content.")
    return {"moves": moves, "notes": notes, "files": files, "manual": manual,
            "skills": skills, "agents": agents}


def plan_markdown(root, cfg, result, kit_cmd):
    files = result["files"]
    missing = [f for f in files if f[1] == "MISSING"]
    drift = [f for f in files if f[1] == "DRIFT"]
    generated = set(MANIFESTS + [MARKETPLACE, "apm.yml"])
    clean = not (missing or drift or result["moves"] or result["manual"] or cfg["_unresolved"])
    out = [f"# Migration plan: {root.name}", "",
           f"Audited `{root}` against the agent-faculty standard on {datetime.date.today()}.", ""]
    if clean:
        out += ["**Aligned.** Every expected file is present and consistent. Nothing to do.", ""]
    else:
        out += [f"**{len(result['moves'])} move(s), {len(missing)} missing file(s), "
                f"{len(drift)} file(s) with drift, {len(result['manual'])} manual item(s).** "
                "Do the steps in order; each later step assumes the earlier ones are done.", ""]

    out += ["## Resolved values", "",
            "Every generated file is derived from these. Check them before acting on the plan.", "",
            "| Value | Resolved | From |", "|---|---|---|"]
    for key in ("name", "version", "description", "author_name", "author_url", "owner", "repo",
                "repository", "license", "keywords", "marketplace_name", "targets"):
        value = cfg[key]
        shown = ", ".join(value) if isinstance(value, list) else str(value)
        out.append(f"| `{key}` | {shown or '(empty)'} | {cfg['_sources'].get(key, 'derived')} |")
    out += ["", f"Skills: {', '.join(f'`{s}`' for s in result['skills']) or 'none'}  ",
            f"Agents: {', '.join(f'`{a}`' for a in result['agents']) or 'none'}", ""]
    if cfg["_unresolved"]:
        out += [f"**Unresolved: {', '.join(f'`{k}`' for k in cfg['_unresolved'])}.** These fell back to "
                f"placeholders. Save the corrected values first, then re-run the audit:", "",
                "```bash", f"mkdir -p .scaffolding && {kit_cmd} config --target . > {CONFIG_REL}",
                f"$EDITOR {CONFIG_REL}", "```", ""]
    elif not clean:
        out += [f"To change a value, write it to `{CONFIG_REL}` "
                f"(`{kit_cmd} config --target . > {CONFIG_REL}`), edit, and re-run the audit.", ""]

    out += ["## File status", "", "| File | Status |", "|---|---|"]
    out += [f"| `{rel}` | {status} |" for rel, status, _ in files] + [""]
    if clean:
        return "\n".join(out)

    step = 0

    def heading(title):
        nonlocal step
        step += 1
        out.extend([f"## Step {step}. {title}", ""])

    if result["moves"] or result["notes"]:
        heading("Move skills and agents to the standard layout")
        out += ["Skills live in `Skills/<name>/SKILL.md`; agents in `Agents/<name>.agent.md`. "
                "Use plain `mv` for untracked files.", ""]
        for title, command in result["moves"]:
            out += [f"- [ ] {title}", "", "  ```bash", f"  {command}", "  ```"]
        out += [f"- [ ] Decide: {note}" for note in result["notes"]]
        out += ["", "Afterwards, search the moved files and any docs for the old paths and update them.", ""]
    if missing:
        heading("Create the missing files")
        out += ["`init` only creates files that do not exist; it never overwrites.", "",
                "```bash", f"{kit_cmd} init --target .", "```", "", "Creates:", ""]
        out += [f"- [ ] `{rel}`" for rel, _, _ in missing] + [""]
    if drift:
        heading("Fix drift in existing files")
        if any(rel in generated for rel, _, _ in drift):
            out += ["Manifests and `apm.yml` are fully derived from the resolved values, so they can be "
                    "regenerated in one go (keys the standard does not know are dropped; the marketplace "
                    "listing text and other plugins are kept):", "",
                    "```bash", f"{kit_cmd} init --target . --sync-manifests", "```", "",
                    "Or edit by hand. If a file is right and the resolved value is wrong, fix the value "
                    "instead (see Resolved values).", ""]
        for rel, _, details in drift:
            out.append(f"- [ ] `{rel}`")
            out += [f"  - {d}" for d in details]
        out.append("")
    if result["manual"] or missing:
        heading("Write the content only a person (or agent) can")
        out += [f"- [ ] {item}" for item in result["manual"]]
        created = {rel for rel, _, _ in missing}
        if "GLOSSARY.md" in created:
            out.append("- [ ] `GLOSSARY.md`: define the project's terms. One bold term per concept, a "
                       "one-or-two sentence definition, `_Avoid_:` synonyms, then Relationships and "
                       "Flagged ambiguities.")
        if "INSTALL.md" in created:
            out.append("- [ ] `INSTALL.md`: fill in the Verify section with a real smoke test, and remove "
                       "harness rows or routes you do not support.")
        out.append("")
    heading("Verify")
    out += ["```bash", f"{kit_cmd} audit --target .        # expect: Aligned, exit code 0",
            "claude plugin validate .           # if Claude Code is installed",
            "```", ""]
    return "\n".join(out)


def cmd_audit(args):
    root = Path(args.target).resolve()
    if not root.is_dir():
        sys.exit(f"error: {root} is not a directory")
    cfg = resolve_config(root, args.config)
    result = audit(root, cfg)
    try:
        kit_cmd = f"python3 {KIT.relative_to(root).as_posix()}/scaffold.py"
    except ValueError:
        kit_cmd = f"python3 {KIT}/scaffold.py"
    plan = plan_markdown(root, cfg, result, kit_cmd)
    if args.out != "-":
        out = Path(args.out) if args.out else root / ".scaffolding" / "MIGRATION-PLAN.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(plan + "\n", encoding="utf-8")
        print(f"wrote {out}")
        print(plan.split("\n\n")[2])
    else:
        print(plan)
    aligned = "**Aligned.**" in plan
    return 0 if aligned else 1


def cmd_config(args):
    cfg = resolve_config(Path(args.target).resolve(), args.config)
    print(dump({k: v for k, v in cfg.items() if not k.startswith("_") and k != "year"}), end="")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--target", default=".", help="repository root (default: current directory)")
        p.add_argument("--config", help=f"values file (default: <target>/{CONFIG_REL} if present)")

    p = sub.add_parser("config", help="print resolved values as JSON")
    common(p)
    p.set_defaults(func=cmd_config)
    p = sub.add_parser("init", help="create missing files")
    common(p)
    p.add_argument("--skill", action="append", default=[], metavar="NAME", help="also create a starter skill")
    p.add_argument("--agent", action="append", default=[], metavar="NAME", help="also create a starter agent")
    p.add_argument("--sync-manifests", action="store_true",
                   help="regenerate plugin manifests and apm.yml even if they exist")
    p.add_argument("--dry-run", action="store_true", help="show what would be written")
    p.set_defaults(func=cmd_init)
    p = sub.add_parser("audit", help="emit a migration plan; exit 1 if anything needs changing")
    common(p)
    p.add_argument("--out", help="plan file (default: <target>/.scaffolding/MIGRATION-PLAN.md; `-` for stdout)")
    p.set_defaults(func=cmd_audit)
    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
