# Changelog

All notable changes to this project are documented in this file.

The format is loosely based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.0.0-alpha.7] - 2026-11-20

### Added
- `ty` catalog entry (`catalog/ty.json`): Astral's Python type checker and language server, installed with `uv tool`, with bash completion from `ty generate-shell-completion bash`. `scripts/detect_project_type.sh` and the cli-tools skill now recommend it for Python projects.
- `agy` catalog entry (`catalog/agy.json` + `scripts/install_agy.sh`): the Google Antigravity CLI, installed with the official installer from antigravity.google. When `~/.local/bin` is already on `PATH`, the installer passes `--skip-path` so `~/.bashrc` and `~/.profile` get no extra PATH line (if Google changes the line it patches, it warns and runs the unpatched installer, which adds that line); updates run `agy update`.
- `pi` catalog entry: the pi coding agent, installed from npm as `@earendil-works/pi-coding-agent` (the earlier `@mariozechner/pi-coding-agent` package is deprecated); upstream version from GitHub `earendil-works/pi`.
- `jules` catalog entry: the Google Jules CLI (`@google/jules`), Google's asynchronous coding agent, with bash completion from `jules completion bash`.
- `herdr` catalog entry (`catalog/herdr.json`): terminal multiplexer for coding agents, installed as a raw linux binary from GitHub releases (x86_64, aarch64) with bash completion.
- `wslu`/`wslview` catalog entry (`catalog/wslu.json` + `scripts/install_wslu.sh`), gated by a new `requires_wsl` catalog flag so it is only surfaced and installed under WSL. Its installer also points the xdg default browser at `wslview` (so links open in the Windows browser); opt out with `WSLU_SET_DEFAULT_BROWSER=0`.
- Governance files: PR template, `CHANGELOG.md`. Security reporting is covered by the [org-level SECURITY.md](https://github.com/netresearch/.github/blob/main/SECURITY.md).
- `.github/workflows/dependency-review.yml` and a dedicated `security.yml` (pip-audit + bandit + CycloneDX SBOM). CodeQL continues to run via GitHub's default code-scanning setup.
- `.pre-commit-config.yaml` for local hook enforcement (flake8, black, isort, shellcheck).
- README badges: CI, License.
- AGENTS.md structural sections (Commands, Setup, Testing, Architecture, Development).
- Per-cycle `auto_update` storage for multi-version tools (`python@3.13` vs `python@3.14`).
- Persistent endoflife.date cache at `~/.cache/cli-audit/endoflife.json` with fallback on HTTP failure.
- Binary-probe fallback in `guide.sh` when the post-install snapshot refresh is stale.

### Fixed
- `scripts/lib/policy.sh`: `"allow_sudo": false` in the user config now refuses sudo when jq is installed. The jq lookup used `.allow_sudo // true`, and jq's `//` replaces `false` as well as `null`, so the setting read as `true`. The fallback without jq already refused it.
- Python upgrades (`scripts/install_python.sh`): when uv cannot download the target patch (3.14.10), the installer now tries the next lower patches (3.14.9, …) down to the installed one, instead of re-running `uv python install 3.14`, which is satisfied by any installed 3.14.x and changed nothing. A minor-version target (`make install-python@3.15`) now runs `uv python install --upgrade`, so 3.15.0 moves to the newest patch. The `before`/`after`/`path` lines read uv's managed installs instead of `python3.14` on `PATH`, which an activated virtualenv shadows with its own interpreter (it reported 3.14.0 while 3.14.8 was installed).
- Every Python install or upgrade rebuilt `~/.venvs/dev` with `--clear`, on the series that run targeted, so `make install-python@3.15` moved it to 3.15 and wiped what was installed in it. It is now created only when missing or when its interpreter no longer runs, on the newest uv-managed series; uv's series link carries later patch upgrades into it. A dev venv that an earlier run built on an exact patch directory (`cpython-3.14.8-…`) stays on that patch: check `home` in its `pyvenv.cfg`, and delete the venv to have the next run rebuild it.
- `audit.py --versions` reported a uv-managed Python series as not installed when uv had no `python3.13` link on `PATH` (3.13.15 and 3.11.17 were installed here). Detection also looks in uv's install directory (`~/.local/share/uv/python/cpython-3.13-*/bin/python3.13`) and reports it as installed by `uv`; multi-version `candidates` may now start with `~` and hold a glob.
- `make uninstall-<tool>` removed an npm global package by the tool name. For `pi` (package `@earendil-works/pi-coding-agent`) that ran `npm uninstall -g pi`, which leaves the agent installed and names an unrelated npm package `pi`. The package name is now read from the binary's symlink into `node_modules`.
- The network-free refresh that `make upgrade` runs first (`audit.py --update-local`) skipped every multi-version row, so `python@3.14`, `node@26` and the other cycles kept the version they were last written with. After a successful upgrade the guide still offered the same upgrade until an install ran again. The refresh re-detects the cycle rows, the same way the post-install merge refresh already did.
- Audit detection skips virtualenv/conda bin dirs, like reconcile already did. An activated `~/.venv` made the audit report its own copy (`~/.venv/bin/black` 25.11.0) instead of the installation (`uv tool` black 26.5.1), so every upgrade of black, isort and python@3.14 looked like a no-op. Catalog `version_command`s run with the same filtered PATH. Reconcile no longer drops uv-tool and pipx installations, whose per-tool directories also carry a `pyvenv.cfg`. A tool that exists only inside a virtualenv or conda environment is now reported as not installed; the bulk missing-tool check and the post-install validation use the same lookup.
- `make upgrade` hid every pinned tool, whatever the pin. A release skipped with `s` ("ask again when newer patch available") hid the tool for good. A pin now hides a tool only while it is `never`, equals the target release (`s`), equals the installed version (`p`), or equals the cycle.
- `make upgrade` auto-update no longer reports an upgrade as "Updated" just because the install script exited 0. The version is compared after the re-audit, the same check the interactive `Y`/`a` answers use; an unchanged version counts as "Failed" with the old and target version. A package manager without a newer package (`bwrap` on apt) and a binary identical to the target release with a stale version string (`sd` 1.1.0 reports 1.0.0) count as "Skipped". "Held back" requires the install command to succeed and, for apt, the installed package to be the candidate and to own the binary found on PATH; otherwise the unchanged version counts as "Failed". Without an upstream version the result is reported as unverified ("Skipped").
- difftastic 0.71.0 puts the version into its release file names (`difft-0.71.0-x86_64-unknown-linux-gnu.tar.gz`); the catalog download URL now includes it. byobu is tagged `trustmux-v7.19` since the trustmux rename, and those tags fill the first page of the tags API, so the installer found no stable tag; it now accepts both tag forms.
- `cmd_update_local` in MERGE mode now refreshes multi-version cycle entries (`python@3.14`, …) instead of only the base-tool entry. Resolved false-negative "Upgrade did not succeed" messages after successful uv installs.

### Changed
- Upgraded 23 locked Python dev-dependencies to latest compatible versions (bandit 1.9.4, mypy 1.20.1, isort 8.0.1, rich 15.0, coverage 7.13.5, …).

### Security
- The shell helpers that call Python (`config_get_auto_update`, `config_get_global_auto_upgrade`, `check_manager_outdated`, `set_auto_update.sh`) pass tool names and paths as arguments instead of placing them in the program text. Release cycles from endoflife.date are accepted only in the form of a release number (`3.13`, `24`).
- `github_release_binary.sh`, `docker_plugin.sh`, `install_docker.sh` and `install_claude.sh` download into a directory that `mktemp -d` creates for each run (mode 0700) instead of fixed or PID-derived names in `/tmp`. Installer markers for `make upgrade` default to `~/.cache/cli-audit/markers` instead of `/tmp/.cli-audit`. The Docker and Claude Code installer scripts are downloaded with curl held to HTTPS on every redirect; `install_claude.sh` no longer uses wget for that download.
- `github_release_binary.sh` checks a download from a GitHub release against the sha256 digest GitHub records for that asset before extracting it, and installs nothing on a mismatch. Releases without a digest, and downloads from outside GitHub, install as before with a warning that the download is unverified.
- `generate_rollback_script` writes the script into a private directory with owner-only permissions and quotes tool names.

## Prior history

See [git log](https://github.com/netresearch/coding_agent_cli_toolset/commits/main) for commits prior to this changelog. Tagged releases: [Releases page](https://github.com/netresearch/coding_agent_cli_toolset/releases).
