# Using the agent-faculties scaffolding

Use the [agent-faculties-scaffolding template](https://github.com/carlosmarte/Agent-Templates/tree/main/agent-faculties-scaffolding) to add a consistent set of agent skills, agents, package and harness manifests, and project documents to a repository. It requires Python 3.8 or newer and uses only the standard library.

## Choose a workflow

- **New repository:** initialize the repository and add its `origin` remote first; the scaffold uses Git metadata when resolving owner, repository, and author values. Run `init` with the names of the initial skill and agent.
- **Existing repository:** run `audit` first. Review `.scaffolding/MIGRATION-PLAN.md` for resolved values, proposed moves, missing files, manifest drift, and manual content before making changes.

Run the script from the template checkout or a copy of it. Replace the example paths and names below with values for your repository:

```bash
python3 /path/to/agent-faculties-scaffolding/scaffold.py config --target /path/to/repository
python3 /path/to/agent-faculties-scaffolding/scaffold.py audit --target /path/to/repository
python3 /path/to/agent-faculties-scaffolding/scaffold.py init --target /path/to/repository --skill my-skill --agent my-agent --dry-run
```

After reviewing the dry run, rerun `init` without `--dry-run` to create the missing files. For a new repository, set `--target .` after changing into its root. `--skill` and `--agent` can each be supplied more than once.

## Safety and verification

- `audit` writes a migration plan to `<target>/.scaffolding/MIGRATION-PLAN.md` by default; use `--out FILE` to choose another destination or `--out -` to print it. It does not otherwise modify the target repository. It exits with status 1 while the plan has outstanding work.
- `init` creates missing files and skips files that already exist. It does not overwrite existing files during ordinary initialization.
- `init --sync-manifests` is an explicit exception: it regenerates recognized plugin manifests and `apm.yml`, and can drop keys those formats do not recognize. Review the resolved configuration and plan before using it. It does not rewrite `LICENSE`, `GLOSSARY.md`, `INSTALL.md`, skills, or agents.
- Existing skills and agents found in other directories are reported as proposed moves; decide whether each should become part of the shared scaffold before moving it.

Once you have completed the manual items and any accepted moves, rerun `audit`; the repository is aligned when it reports **Aligned** and exits 0. See the template's [README](https://github.com/carlosmarte/Agent-Templates/blob/main/agent-faculties-scaffolding/README.md) for the full standard, configuration precedence, commands, and limitations.
