# Scaffolding

A portable kit that gives any repository the structure of this one: skills and agents in a
fixed layout, a plugin manifest for each agent harness, an APM manifest, and the three standard
documents. For a repository that already exists, it audits the current structure and writes a
migration plan.

One script, standard-library Python 3.8+. Run it from here against any repository, or copy the
`.scaffolding/` folder into the repository and run it there.

## The standard

```
Skills/<skill>/SKILL.md             one folder per skill; frontmatter name = folder name
Agents/<agent>.agent.md             one file per agent
apm.yml                             APM package manifest (name, version, targets)
.claude-plugin/plugin.json          Claude Code plugin      (lists each skill and agent)
.claude-plugin/marketplace.json     Claude Code marketplace (this repo as its one plugin)
.github/plugin/plugin.json          GitHub Copilot CLI plugin
.codex-plugin/plugin.json           Codex plugin            (skills only)
.cursor-plugin/plugin.json          Cursor plugin
.antigravity-plugin/plugin.json     Antigravity plugin      (skills only)
LICENSE                             MIT text
GLOSSARY.md                         the project's terms: Language, Relationships, Flagged ambiguities
INSTALL.md                          three install routes: APM, harness plugin, open standard (.agents/)
```

Name, version, description, author, repository, license and keywords are the same in every
manifest. The kit holds them once and derives every file from them.

## New repository

```bash
git init my-faculty && cd my-faculty
git remote add origin git@github.com:<owner>/<repo>.git    # owner and repo are read from this
python3 <path-to>/.scaffolding/scaffold.py init --target . --skill my-skill --agent my-skill
python3 <path-to>/.scaffolding/scaffold.py audit --target .
```

`init` writes everything in the layout above, with starter content for the named skill and
agent. The audit then lists what is left: every `TODO(scaffold)` placeholder, which marks
content only you can write (the description, the glossary terms, the skill body, the install
smoke test). The repository is done when the audit prints **Aligned** and exits 0.

## Existing repository

```bash
python3 <path-to>/.scaffolding/scaffold.py audit --target /path/to/repo
```

The audit changes nothing in the repository except the plan itself, which it saves to
`<repo>/.scaffolding/MIGRATION-PLAN.md` (`--out FILE` to save elsewhere, `--out -` to print).
The plan has, in order:

1. **Resolved values** and where each came from. Check these first; everything else follows from them.
2. **File status**: `OK`, `MISSING` or `DRIFT` for every expected file.
3. **Moves**: exact `git mv` commands for skills and agents found elsewhere (`skills/`,
   `.claude/skills/`, `agents/*.md`, …).
4. **Missing files**: created by one `init` run, which never overwrites.
5. **Drift**: field-by-field changes for files that exist but disagree with the resolved values.
6. **Manual content**: what a person or agent has to write.
7. **Verify**: re-run the audit until it prints **Aligned**.

It exits 1 while anything is outstanding, so it can also run in CI to keep manifests in step.

## Values

Resolved in this order, later sources winning:

1. defaults (version `0.1.0`, license `MIT`, all ten APM targets)
2. git (`origin` remote for owner and repo, `user.name` for the author)
3. the first plugin manifest that exists, and the marketplace
4. `apm.yml`
5. `<repo>/.scaffolding/scaffold.config.json`, or the file given with `--config`

To see or pin them:

```bash
python3 scaffold.py config --target .                                        # print
python3 scaffold.py config --target . > .scaffolding/scaffold.config.json    # pin, then edit
```

[scaffold.config.example.json](scaffold.config.example.json) lists every key. After changing a
value (a version bump, say), push it into every manifest with:

```bash
python3 scaffold.py init --target . --sync-manifests
```

## Commands

| Command | Does | Writes |
|---|---|---|
| `config` | Prints the resolved values as JSON | nothing |
| `audit [--out FILE]` | Compares the repository with the standard, writes the migration plan | `.scaffolding/MIGRATION-PLAN.md`, or `--out` |
| `init` | Creates each missing file | new files only |
| `init --skill N --agent N` | Also creates a starter skill or agent | new files only |
| `init --sync-manifests` | Also regenerates the plugin manifests and `apm.yml` | those files |
| `init --dry-run` | Shows what `init` would do | nothing |

All take `--target DIR` (default: current directory) and `--config FILE`.

`--sync-manifests` rewrites manifests from the resolved values, so keys the standard does not
know are dropped. In `marketplace.json` it keeps other plugins and this plugin's description,
category and keywords. It never touches `LICENSE`, `GLOSSARY.md`, `INSTALL.md`, skills or agents.

## Limits

- **License**: only MIT has a template. For any other license, set `license` and add the text yourself.
- **Glossary and install checks are structural**: the audit checks that the sections exist and
  that `INSTALL.md` names the repository and each skill and agent. It cannot judge the writing.
- **Moves are proposals**: a skill in `.claude/skills/` may be private to the project rather than
  something to ship. The plan says so; decide per item.
- **`clone_root`** defaults to `/Users/Shared/agent/repos/clone`, the path route 3 of `INSTALL.md`
  clones to. Change it in the config for other machines.
- **Harness facts** (which harness takes agents, the install commands) are copied from this
  repository as of December 2026. Re-check them in `templates/INSTALL.md.tmpl` when a harness changes.

## Files

```
scaffold.py                     the tool
MIGRATION-PLAN.md               the last audit of the repository this folder sits in
scaffold.config.example.json    every value, with example content
templates/                      LICENSE, GLOSSARY.md, INSTALL.md, starter skill and agent
```

Plugin manifests and `apm.yml` are built in `scaffold.py` (`expected_manifests`,
`expected_marketplace`, `expected_apm`); the same functions drive both `init` and `audit`, so the
two cannot disagree.
