# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Netresearch DTT GmbH
"""
Regression tests for make-update fixes.

Covers issues found in make update output:
- filter_tools handles multi-version tool names (node@25, go@1.25)
- audit.py COLLECT_MODE generates multi-version entries
- Catalog fixes: codex install_method, tmux version_command, codex version_command
- Shell script behavior via subprocess (capability.sh, reconcile.sh, etc.)
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Skip marker for Windows
skip_on_windows = pytest.mark.skipif(sys.platform == "win32", reason="Uses Unix-style paths and shell scripts")

PROJECT_ROOT = Path(__file__).parent.parent
CATALOG_DIR = PROJECT_ROOT / "catalog"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"


# ===========================================================================
# 1. filter_tools handles multi-version tool names
# ===========================================================================


class TestFilterToolsMultiVersion:
    """Tests for filter_tools handling tool@version format (Issue #1, #2)."""

    def test_filter_node_at_version(self):
        """filter_tools('node@25') should match the 'node' tool."""
        from cli_audit.tools import filter_tools

        result = filter_tools(["node@25"])
        names = [t.name for t in result]
        assert "node" in names

    def test_filter_go_at_version(self):
        """filter_tools('go@1.25') should match the 'go' tool."""
        from cli_audit.tools import filter_tools

        result = filter_tools(["go@1.25"])
        names = [t.name for t in result]
        assert "go" in names

    def test_filter_python_at_version(self):
        """filter_tools('python@3.14') should match the 'python' tool."""
        from cli_audit.tools import filter_tools

        result = filter_tools(["python@3.14"])
        names = [t.name for t in result]
        assert "python" in names

    def test_filter_multiple_multi_version(self):
        """filter_tools with multiple tool@version entries."""
        from cli_audit.tools import filter_tools

        result = filter_tools(["node@25", "python@3.13"])
        names = [t.name for t in result]
        assert "node" in names
        assert "python" in names

    def test_filter_mixed_plain_and_versioned(self):
        """filter_tools with both plain and versioned tool names."""
        from cli_audit.tools import filter_tools

        result = filter_tools(["git", "node@24"])
        names = [t.name for t in result]
        assert "git" in names
        assert "node" in names

    def test_filter_plain_tools_still_work(self):
        """filter_tools with plain names still works as before."""
        from cli_audit.tools import filter_tools

        result = filter_tools(["git"])
        names = [t.name for t in result]
        assert "git" in names

    def test_filter_unknown_tool_returns_empty(self):
        """filter_tools with unknown tool name returns empty list."""
        from cli_audit.tools import filter_tools

        result = filter_tools(["nonexistent_tool_xyz"])
        assert len(result) == 0

    def test_filter_empty_list(self):
        """filter_tools with empty list returns empty."""
        from cli_audit.tools import filter_tools

        result = filter_tools([])
        assert len(result) == 0


# ===========================================================================
# 2. audit.py COLLECT_MODE handles multi-version tools
# ===========================================================================


class TestAuditCollectModeMultiVersion:
    """Tests for audit.py COLLECT_MODE multi-version support (Issue #1, #2)."""

    def test_collect_node_generates_versioned_entries(self):
        """Re-auditing 'node' in COLLECT_MODE should produce node@NN entries."""
        env = os.environ.copy()
        env["CLI_AUDIT_JSON"] = "1"
        env["CLI_AUDIT_COLLECT"] = "1"
        env["CLI_AUDIT_MERGE"] = "1"
        env["PYTHONUTF8"] = "1"

        result = subprocess.run(
            [sys.executable, "audit.py", "node@25"],
            capture_output=True,
            text=True,
            cwd=str(PROJECT_ROOT),
            env=env,
            timeout=60,
        )

        # Should not crash (was ValueError: max_workers must be > 0)
        assert result.returncode == 0, f"audit.py crashed: {result.stderr}"

        # Should produce JSON with multi-version entries
        data = json.loads(result.stdout)
        tool_names = [t.get("tool") for t in data]
        # Must have at least one node@NN entry
        node_versioned = [n for n in tool_names if n and n.startswith("node@")]
        assert len(node_versioned) > 0, f"Expected node@NN entries, got: {tool_names}"

    def test_collect_go_generates_versioned_entries(self):
        """Re-auditing 'go' in COLLECT_MODE should produce go@X.Y entries."""
        env = os.environ.copy()
        env["CLI_AUDIT_JSON"] = "1"
        env["CLI_AUDIT_COLLECT"] = "1"
        env["CLI_AUDIT_MERGE"] = "1"
        env["PYTHONUTF8"] = "1"

        result = subprocess.run(
            [sys.executable, "audit.py", "go@1.25"],
            capture_output=True,
            text=True,
            cwd=str(PROJECT_ROOT),
            env=env,
            timeout=60,
        )

        assert result.returncode == 0, f"audit.py crashed: {result.stderr}"

        data = json.loads(result.stdout)
        tool_names = [t.get("tool") for t in data]
        go_versioned = [n for n in tool_names if n and n.startswith("go@")]
        assert len(go_versioned) > 0, f"Expected go@X.Y entries, got: {tool_names}"

    def test_collect_empty_filter_does_not_crash(self):
        """Passing a nonexistent tool should not crash audit.py."""
        env = os.environ.copy()
        env["CLI_AUDIT_JSON"] = "1"
        env["CLI_AUDIT_COLLECT"] = "1"
        env["PYTHONUTF8"] = "1"

        result = subprocess.run(
            [sys.executable, "audit.py", "nonexistent_tool_xyz"],
            capture_output=True,
            text=True,
            cwd=str(PROJECT_ROOT),
            env=env,
            timeout=30,
        )

        # Should exit cleanly, not crash
        assert result.returncode == 0, f"Should not crash: {result.stderr}"


# ===========================================================================
# 3. Catalog entry fixes
# ===========================================================================


class TestCatalogCodex:
    """Tests for codex.json catalog fixes (Issue #9, #10)."""

    def test_codex_install_method_is_npm_global(self):
        """codex.json install_method should be 'npm_global', not 'npm'."""
        with open(CATALOG_DIR / "codex.json") as f:
            data = json.load(f)
        assert (
            data["install_method"] == "npm_global"
        ), "install_method should be 'npm_global' to match scripts/installers/npm_global.sh"

    def test_codex_installer_script_exists(self):
        """The installer for codex's install_method must exist."""
        with open(CATALOG_DIR / "codex.json") as f:
            data = json.load(f)
        method = data["install_method"]
        installer = SCRIPTS_DIR / "installers" / f"{method}.sh"
        assert installer.exists(), f"Installer {installer} must exist for install_method={method}"

    def test_codex_version_command_extracts_semver(self):
        """codex version_command should extract clean semver, not garbage."""
        with open(CATALOG_DIR / "codex.json") as f:
            data = json.load(f)
        version_cmd = data.get("version_command", "")
        # Must use grep to extract version pattern
        assert "grep" in version_cmd, "version_command should filter for semver pattern"
        assert "[0-9]" in version_cmd, "version_command should match digits"


class TestCatalogTmux:
    """Tests for tmux.json catalog fix (Issue #11)."""

    def test_tmux_has_version_command(self):
        """tmux.json should have a version_command field."""
        with open(CATALOG_DIR / "tmux.json") as f:
            data = json.load(f)
        assert "version_command" in data, "tmux needs version_command (uses -V, not --version)"

    def test_tmux_version_command_uses_dash_v(self):
        """tmux version_command should use -V flag, not --version."""
        with open(CATALOG_DIR / "tmux.json") as f:
            data = json.load(f)
        version_cmd = data["version_command"]
        assert "-V" in version_cmd, "tmux uses -V flag for version output"
        assert "--version" not in version_cmd, "tmux does NOT support --version"


# ===========================================================================
# 4. Shell script: capability.sh - symlink dedup & venv exclusion
# ===========================================================================


@skip_on_windows
class TestCapabilityShell:
    """Tests for capability.sh fixes (Issue #8, #15)."""

    def _source_and_run(self, bash_code: str) -> str:
        """Source capability.sh and run bash code."""
        full_code = f"""
set -euo pipefail
source "{SCRIPTS_DIR}/lib/capability.sh" 2>/dev/null || true
source "{SCRIPTS_DIR}/lib/common.sh" 2>/dev/null || true
source "{SCRIPTS_DIR}/lib/policy.sh" 2>/dev/null || true
{bash_code}
"""
        result = subprocess.run(
            ["bash", "-c", full_code],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.stdout.strip()

    def test_detect_all_installations_excludes_venv(self):
        """Venv paths should be excluded from installation detection."""
        # Create a temporary venv-like structure
        with tempfile.TemporaryDirectory() as tmpdir:
            venv_dir = Path(tmpdir) / ".venv" / "bin"
            venv_dir.mkdir(parents=True)
            fake_bin = venv_dir / "test_tool"
            fake_bin.write_text("#!/bin/sh\necho test")
            fake_bin.chmod(0o755)

            output = self._source_and_run(f"""
export PATH="{venv_dir}:$PATH"
detect_all_installations "test_tool" "test_tool"
""")
            # Should NOT contain .venv path
            assert ".venv" not in output, f"Venv paths should be excluded, got: {output}"

    def test_detect_all_installations_deduplicates_symlinks(self):
        """Symlinked paths (e.g., /bin -> /usr/bin) should be deduplicated."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create two directories, one symlinked to the other
            real_dir = Path(tmpdir) / "real_bin"
            real_dir.mkdir()
            link_dir = Path(tmpdir) / "link_bin"
            link_dir.symlink_to(real_dir)

            fake_bin = real_dir / "test_dedup"
            fake_bin.write_text("#!/bin/sh\necho test")
            fake_bin.chmod(0o755)

            output = self._source_and_run(f"""
export PATH="{real_dir}:{link_dir}:$PATH"
detect_all_installations "test_dedup" "test_dedup"
""")
            # Should only list one entry, not two
            lines = [line for line in output.strip().split("\n") if line]
            assert len(lines) <= 1, f"Expected at most 1 entry (deduped), got {len(lines)}: {lines}"

    def test_classify_corepack_path(self):
        """Corepack symlinks should be classified as 'corepack'."""
        # The classify_install_path function checks /usr/bin/* paths and
        # resolves symlinks to detect corepack. We test the detection logic
        # directly since we can't create paths in /usr/bin from tests.
        # Verify the corepack detection code exists in classify_install_path.
        content = (SCRIPTS_DIR / "lib" / "capability.sh").read_text()
        assert "*/corepack/*" in content, "classify_install_path should check for corepack in resolved path"
        assert "readlink -f" in content, "classify_install_path should resolve symlinks"

        # Also verify /usr/bin/pnpm on this system is actually detected as corepack
        # (integration test - only runs if pnpm is available via corepack)
        pnpm_path = shutil.which("pnpm")
        if pnpm_path:
            resolved = os.path.realpath(pnpm_path)
            if "corepack" in resolved:
                output = self._source_and_run(f"""
classify_install_path "pnpm" "{pnpm_path}"
""")
                assert output == "corepack", f"Expected 'corepack', got: {output}"


# ===========================================================================
# 5. Shell script: reconcile.sh - manual removal & corepack handling
# ===========================================================================


@skip_on_windows
class TestReconcileShell:
    """Tests for reconcile.sh fixes (Issue #4, #7, #12, #13)."""

    def _source_and_run(self, bash_code: str) -> subprocess.CompletedProcess:
        """Source reconcile.sh and run bash code."""
        full_code = f"""
set -euo pipefail
source "{SCRIPTS_DIR}/lib/reconcile.sh"
{bash_code}
"""
        return subprocess.run(
            ["bash", "-c", full_code],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_remove_installation_manual_method(self):
        """remove_installation should handle 'manual' method by removing the binary."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a fake binary
            fake_bin = Path(tmpdir) / "fake_tool"
            fake_bin.write_text("#!/bin/sh\necho fake")
            fake_bin.chmod(0o755)

            result = self._source_and_run(f"""
export PATH="{tmpdir}:$PATH"
remove_installation "fake_tool" "manual" "fake_tool"
""")
            # Should not fail
            assert result.returncode == 0, f"manual removal failed: {result.stderr}"
            # Binary should be removed
            assert not fake_bin.exists(), "Binary should have been removed"

    def test_remove_installation_system_method_returns_error(self):
        """remove_installation should fail for 'system' method with clear message."""
        result = self._source_and_run("""
remove_installation "python3" "system" "python3" 2>&1
""")
        assert result.returncode != 0 or "System-managed" in result.stdout or "System-managed" in result.stderr

    def test_remove_installation_corepack_skips_gracefully(self):
        """remove_installation should skip 'corepack' method without failing."""
        result = self._source_and_run("""
remove_installation "pnpm" "corepack" "pnpm"
""")
        assert result.returncode == 0, f"corepack removal should succeed: {result.stderr}"

    def test_remove_installation_unknown_returns_error(self):
        """remove_installation should still fail for 'unknown' method."""
        result = self._source_and_run("""
remove_installation "some_tool" "unknown" "some_tool" 2>&1 || echo "FAILED_AS_EXPECTED"
""")
        assert "FAILED_AS_EXPECTED" in result.stdout or "Unknown" in result.stderr

    def test_reconcile_proceeds_when_unknown_removal_fails(self):
        """Reconciliation should proceed with install even if unknown removal fails."""
        # The reconcile_tool function should now continue when removal of
        # unknown/system fails, rather than aborting
        reconcile_path = SCRIPTS_DIR / "lib" / "reconcile.sh"
        result = self._source_and_run(f"""
# Verify the code path exists by checking the source
grep -q "proceeding with install via" "{reconcile_path}" && echo "PATTERN_FOUND"
""")
        assert "PATTERN_FOUND" in result.stdout, "Reconcile should have fallback for unknown removal"


# ===========================================================================
# 6. Shell script: uv_tool.sh - version detection from catalog
# ===========================================================================


@skip_on_windows
class TestUvToolShell:
    """Tests for uv_tool.sh version detection fix (Issue #14)."""

    def test_uv_tool_reads_version_flag_from_catalog(self):
        """uv_tool.sh should read version_flag from catalog, not hardcode --version."""
        script = SCRIPTS_DIR / "installers" / "uv_tool.sh"
        content = script.read_text()
        # Should read version_flag from catalog JSON
        assert "version_flag" in content, "uv_tool.sh should read version_flag from catalog"
        assert "VERSION_FLAG" in content, "uv_tool.sh should use VERSION_FLAG variable"

    def test_uv_tool_has_fallback_to_uv_tool_list(self):
        """uv_tool.sh should fall back to 'uv tool list' for version detection."""
        script = SCRIPTS_DIR / "installers" / "uv_tool.sh"
        content = script.read_text()
        assert "uv tool list" in content, "Should use 'uv tool list' as fallback"

    def test_uv_tool_no_hardcoded_skip_list(self):
        """uv_tool.sh should not have hardcoded tool skip lists for version detection."""
        script = SCRIPTS_DIR / "installers" / "uv_tool.sh"
        content = script.read_text()
        # The old pattern: if [ "$TOOL" = "codex" ] || [ "$TOOL" = "gam" ]
        # Should no longer exist for version detection
        assert 'TOOL" = "gam"' not in content, "Should not hardcode gam skip"
        assert 'TOOL" = "codex"' not in content, "Should not hardcode codex skip"


# ===========================================================================
# 7. Shell script: install_python.sh - unavailable version messaging
# ===========================================================================


@skip_on_windows
class TestInstallPythonShell:
    """Tests for install_python.sh unavailable version handling (Issue #1, #2)."""

    def test_install_python_has_unavailable_version_message(self):
        """install_python.sh should report when a version is unavailable in uv."""
        script = SCRIPTS_DIR / "install_python.sh"
        content = script.read_text()
        assert (
            "not available via uv" in content or "not yet available" in content
        ), "Should have clear messaging when uv doesn't have the requested version"

    def test_install_python_reports_actual_installed_version(self):
        """install_python.sh should report what was actually installed on fallback."""
        script = SCRIPTS_DIR / "install_python.sh"
        content = script.read_text()
        assert "Installed" in content and "target" in content, "Should report actual version vs target when falling back"


# ===========================================================================
# 8. Shell script: install_go.sh - refresh_snapshot
# ===========================================================================


@skip_on_windows
class TestInstallGoShell:
    """Tests for install_go.sh refresh_snapshot fix (Issue #7)."""

    def test_install_go_calls_refresh_snapshot(self):
        """install_go.sh should call refresh_snapshot after installation."""
        script = SCRIPTS_DIR / "install_go.sh"
        content = script.read_text()
        assert "refresh_snapshot" in content, "install_go.sh must call refresh_snapshot"

    def test_install_go_sources_install_strategy(self):
        """install_go.sh should source install_strategy.sh for refresh_snapshot."""
        script = SCRIPTS_DIR / "install_go.sh"
        content = script.read_text()
        assert "install_strategy.sh" in content, "Must source install_strategy.sh"


# ===========================================================================
# 9. Shell script: package_manager.sh - apt version gap feedback
# ===========================================================================


@skip_on_windows
class TestPackageManagerShell:
    """Tests for package_manager.sh apt feedback fix (Issue #8)."""

    def test_package_manager_reports_no_newer_version(self):
        """package_manager.sh should report when package manager has no newer version."""
        script = SCRIPTS_DIR / "installers" / "package_manager.sh"
        content = script.read_text()
        assert (
            "no newer version" in content.lower() or "no newer version" in content
        ), "Should warn when package manager can't provide a newer version"

    def test_package_manager_avoids_redundant_apt_update(self):
        """package_manager.sh should skip apt-get update after PPA add."""
        script = SCRIPTS_DIR / "installers" / "package_manager.sh"
        content = script.read_text()
        assert "ppa_added" in content, "Should track whether PPA was added to skip redundant update"


# ===========================================================================
# 10. Shell script: install_tool.sh - uninstall improvements
# ===========================================================================


@skip_on_windows
class TestInstallToolShell:
    """Tests for install_tool.sh uninstall fixes (Issue #3, #5)."""

    def test_install_tool_delegates_to_dedicated_script(self):
        """Uninstall should delegate to dedicated script when available."""
        script = SCRIPTS_DIR / "install_tool.sh"
        content = script.read_text()
        assert "dedicated_script" in content, "Should check for dedicated_script install_method"
        assert "uninstall" in content, "Should pass uninstall action to dedicated script"

    def test_install_tool_skips_system_binaries(self):
        """Uninstall should skip system binaries with a clear message."""
        script = SCRIPTS_DIR / "install_tool.sh"
        content = script.read_text()
        assert "system" in content.lower() and "skip" in content.lower(), "Should skip system binaries during uninstall"

    def test_install_tool_ignores_system_in_verification(self):
        """Post-uninstall verification should ignore system entries."""
        script = SCRIPTS_DIR / "install_tool.sh"
        content = script.read_text()
        assert "remaining_nonsystem" in content or "grep -v" in content, "Verification should filter out system entries"


# ===========================================================================
# 11. Catalog JSON validity
# ===========================================================================


class TestCatalogValidity:
    """Validate all modified catalog files are valid JSON with required fields."""

    @pytest.mark.parametrize("catalog_name", ["codex", "tmux", "go", "node", "python"])
    def test_catalog_is_valid_json(self, catalog_name):
        """Each catalog file should be valid JSON."""
        path = CATALOG_DIR / f"{catalog_name}.json"
        if not path.exists():
            pytest.skip(f"{catalog_name}.json not found")
        with open(path) as f:
            data = json.load(f)
        assert isinstance(data, dict)
        assert "name" in data

    @pytest.mark.parametrize("catalog_name", ["codex", "tmux", "go", "node", "python"])
    def test_catalog_install_method_has_installer(self, catalog_name):
        """Each catalog's install_method should map to an existing installer or dedicated script."""
        path = CATALOG_DIR / f"{catalog_name}.json"
        if not path.exists():
            pytest.skip(f"{catalog_name}.json not found")
        with open(path) as f:
            data = json.load(f)
        method = data.get("install_method", "")
        if method == "dedicated_script":
            script = data.get("script", "")
            assert script, f"{catalog_name}: dedicated_script needs 'script' field"
            assert (SCRIPTS_DIR / script).exists(), f"{catalog_name}: script {script} not found"
        elif method == "auto":
            pass  # auto uses reconciliation, no installer script needed
        elif method:
            installer = SCRIPTS_DIR / "installers" / f"{method}.sh"
            assert installer.exists(), f"{catalog_name}: installer {installer} not found for install_method={method}"


# ===========================================================================
# 12. Debian/Ubuntu package naming mismatches (#35)
# ===========================================================================


class TestCatalogDebianNaming:
    """Tests for #35: Debian/Ubuntu package naming mismatches."""

    def test_bat_has_batcat_candidate(self):
        """bat.json must include 'batcat' in candidates for Debian detection."""
        with open(CATALOG_DIR / "bat.json") as f:
            data = json.load(f)
        candidates = data.get("candidates", [])
        assert "batcat" in candidates, "bat.json should have 'batcat' in candidates for Debian/Ubuntu"
        assert "bat" in candidates, "bat.json should also keep 'bat' in candidates"

    def test_fd_has_fdfind_candidate(self):
        """fd.json must include 'fdfind' in candidates for Debian detection."""
        with open(CATALOG_DIR / "fd.json") as f:
            data = json.load(f)
        candidates = data.get("candidates", [])
        assert "fdfind" in candidates, "fd.json should have 'fdfind' in candidates for Debian/Ubuntu"
        assert "fd" in candidates, "fd.json should also keep 'fd' in candidates"

    def test_delta_has_apt_method(self):
        """delta.json must have an apt available_method with package 'git-delta'."""
        with open(CATALOG_DIR / "delta.json") as f:
            data = json.load(f)
        methods = data.get("available_methods", [])
        apt_methods = [m for m in methods if m.get("method") == "apt"]
        assert len(apt_methods) == 1, "delta.json should have exactly one apt available_method"
        apt_config = apt_methods[0].get("config", {})
        assert apt_config.get("package") == "git-delta", "delta.json apt config should have package 'git-delta'"

    def test_delta_has_available_methods(self):
        """delta.json must have available_methods field."""
        with open(CATALOG_DIR / "delta.json") as f:
            data = json.load(f)
        assert "available_methods" in data, "delta.json should have available_methods field"
        # Should still have github_release_binary
        methods = data["available_methods"]
        method_names = [m.get("method") for m in methods]
        assert "github_release_binary" in method_names, "delta.json should keep github_release_binary method"

    def test_bat_candidates_field_preserved_in_catalog_entry(self):
        """ToolCatalogEntry.from_dict should parse candidates from bat.json."""
        from cli_audit.catalog import ToolCatalogEntry

        with open(CATALOG_DIR / "bat.json") as f:
            data = json.load(f)
        entry = ToolCatalogEntry.from_dict(data)
        assert entry.candidates is not None
        assert "batcat" in entry.candidates
        assert "bat" in entry.candidates

    def test_fd_candidates_field_preserved_in_catalog_entry(self):
        """ToolCatalogEntry.from_dict should parse candidates from fd.json."""
        from cli_audit.catalog import ToolCatalogEntry

        with open(CATALOG_DIR / "fd.json") as f:
            data = json.load(f)
        entry = ToolCatalogEntry.from_dict(data)
        assert entry.candidates is not None
        assert "fdfind" in entry.candidates
        assert "fd" in entry.candidates


# ===========================================================================
# 13. Dedicated scripts: uninstall handler contract (Issue #36)
# ===========================================================================

# Dedicated scripts from the catalog
DEDICATED_SCRIPTS = [
    "agy",
    "claude",
    "composer",
    "docker",
    "gem",
    "go",
    "node",
    "parallel",
    "python",
    "ruby",
    "rust",
    "tmux",
    "tree",
    "uv",
    "yarn",
]


@skip_on_windows
class TestDedicatedScriptUninstallHandler:
    """Tests that the listed dedicated scripts handle the uninstall action (Issue #36)."""

    @pytest.mark.parametrize("catalog_name", DEDICATED_SCRIPTS)
    def test_dedicated_script_handles_uninstall_action(self, catalog_name):
        """Each dedicated script must have an 'uninstall)' case branch."""
        catalog_path = CATALOG_DIR / f"{catalog_name}.json"
        if not catalog_path.exists():
            pytest.skip(f"{catalog_name}.json not found")
        with open(catalog_path) as f:
            data = json.load(f)
        script_name = data.get("script", "")
        assert script_name, f"{catalog_name}: missing 'script' field"
        script_path = SCRIPTS_DIR / script_name
        assert script_path.exists(), f"{script_name} not found"
        content = script_path.read_text()
        assert "uninstall)" in content, (
            f"{script_name} must have an 'uninstall)' case to handle " f"'install_tool.sh {catalog_name} uninstall'"
        )

    @pytest.mark.parametrize("catalog_name", DEDICATED_SCRIPTS)
    def test_dedicated_script_parses_action_arg(self, catalog_name):
        """Each dedicated script must parse $1 as an action via case statement."""
        catalog_path = CATALOG_DIR / f"{catalog_name}.json"
        if not catalog_path.exists():
            pytest.skip(f"{catalog_name}.json not found")
        with open(catalog_path) as f:
            data = json.load(f)
        script_name = data.get("script", "")
        script_path = SCRIPTS_DIR / script_name
        content = script_path.read_text()
        # Script must either set ACTION="${1:-...}" or use case "${1:-...}"
        has_action_var = 'ACTION="${1:-' in content or 'ACTION="${1:-' in content
        has_inline_case = 'case "${1:-' in content or 'case "${1:-' in content
        assert has_action_var or has_inline_case, (
            f"{script_name} must parse $1 as action " f'(use ACTION="${{1:-install}}" or case "${{1:-install}}")'
        )

    def test_install_go_uninstall_does_not_download(self):
        """install_go.sh uninstall must NOT trigger any downloads (curl/wget)."""
        script_path = SCRIPTS_DIR / "install_go.sh"
        # Run with uninstall action in a sandboxed environment
        # Override PATH to remove real go/curl/wget and use stubs that fail loudly
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create stub binaries that record invocations
            marker = Path(tmpdir) / "download_called"
            for cmd in ("curl", "wget"):
                stub = Path(tmpdir) / cmd
                stub.write_text(
                    f"#!/bin/sh\ntouch '{marker}'\n"
                    f"echo 'ERROR: {cmd} should not be called during uninstall' >&2\n"
                    f"exit 1\n"
                )
                stub.chmod(0o700)

            # Create a fake go binary so the script thinks go is installed
            fake_go = Path(tmpdir) / "go"
            fake_go.write_text("#!/bin/sh\necho 'go version go1.25.0 linux/amd64'\n")
            fake_go.chmod(0o700)

            # Run the script with uninstall action
            env = os.environ.copy()
            # Put our stubs first in PATH, but keep bash/coreutils accessible
            env["PATH"] = f"{tmpdir}:/usr/bin:/bin"
            env["HOME"] = tmpdir
            result = subprocess.run(
                ["bash", str(script_path), "uninstall"],
                capture_output=True,
                text=True,
                timeout=10,
                env=env,
            )
            assert not marker.exists(), (
                f"install_go.sh uninstall triggered a download! " f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )

    def test_install_composer_uninstall_does_not_download(self):
        """install_composer.sh uninstall must NOT trigger any downloads."""
        script_path = SCRIPTS_DIR / "install_composer.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            marker = Path(tmpdir) / "download_called"
            for cmd in ("curl", "wget"):
                stub = Path(tmpdir) / cmd
                stub.write_text(
                    f"#!/bin/sh\ntouch '{marker}'\n"
                    f"echo 'ERROR: {cmd} should not be called during uninstall' >&2\n"
                    f"exit 1\n"
                )
                stub.chmod(0o700)

            # Create a fake composer binary
            fake_composer = Path(tmpdir) / "composer"
            fake_composer.write_text("#!/bin/sh\necho 'Composer version 2.8.0'\n")
            fake_composer.chmod(0o700)

            env = os.environ.copy()
            env["PATH"] = f"{tmpdir}:/usr/bin:/bin"
            env["HOME"] = tmpdir
            result = subprocess.run(
                ["bash", str(script_path), "uninstall"],
                capture_output=True,
                text=True,
                timeout=10,
                env=env,
            )
            assert not marker.exists(), (
                f"install_composer.sh uninstall triggered a download! " f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )

    def test_install_docker_uninstall_does_not_download(self):
        """install_docker.sh uninstall must NOT trigger any downloads."""
        script_path = SCRIPTS_DIR / "install_docker.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            marker = Path(tmpdir) / "download_called"
            for cmd in ("curl", "wget"):
                stub = Path(tmpdir) / cmd
                stub.write_text(
                    f"#!/bin/sh\ntouch '{marker}'\n"
                    f"echo 'ERROR: {cmd} should not be called during uninstall' >&2\n"
                    f"exit 1\n"
                )
                stub.chmod(0o700)

            env = os.environ.copy()
            env["PATH"] = f"{tmpdir}:/usr/bin:/bin"
            env["HOME"] = tmpdir
            result = subprocess.run(
                ["bash", str(script_path), "uninstall"],
                capture_output=True,
                text=True,
                timeout=10,
                env=env,
            )
            assert not marker.exists(), (
                f"install_docker.sh uninstall triggered a download! " f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )

    def test_install_parallel_uninstall_does_not_download(self):
        """install_parallel.sh uninstall must NOT trigger any downloads."""
        script_path = SCRIPTS_DIR / "install_parallel.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            marker = Path(tmpdir) / "download_called"
            for cmd in ("curl", "wget"):
                stub = Path(tmpdir) / cmd
                stub.write_text(
                    f"#!/bin/sh\ntouch '{marker}'\n"
                    f"echo 'ERROR: {cmd} should not be called during uninstall' >&2\n"
                    f"exit 1\n"
                )
                stub.chmod(0o700)

            # Create a fake parallel binary
            fake_parallel = Path(tmpdir) / "parallel"
            fake_parallel.write_text("#!/bin/sh\necho 'GNU parallel 20250122'\n")
            fake_parallel.chmod(0o700)

            env = os.environ.copy()
            env["PATH"] = f"{tmpdir}:/usr/bin:/bin"
            env["HOME"] = tmpdir
            result = subprocess.run(
                ["bash", str(script_path), "uninstall"],
                capture_output=True,
                text=True,
                timeout=10,
                env=env,
            )
            assert not marker.exists(), (
                f"install_parallel.sh uninstall triggered a download! " f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )


# ===========================================================================
# 14. reconcile.sh: sudo-aware removal (Issue #37)
# ===========================================================================


@skip_on_windows
class TestReconcileSudoAwareRemoval:
    """Tests for sudo-aware binary removal in reconcile.sh (Issue #37)."""

    def _source_and_run(self, bash_code: str) -> subprocess.CompletedProcess:
        """Source reconcile.sh and run bash code."""
        full_code = f"""
set -euo pipefail
source "{SCRIPTS_DIR}/lib/reconcile.sh"
{bash_code}
"""
        return subprocess.run(
            ["bash", "-c", full_code],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_remove_installation_checks_writability(self):
        """reconcile.sh should check directory writability before removal."""
        content = (SCRIPTS_DIR / "lib" / "reconcile.sh").read_text()
        # The github_release_binary|manual case should check writability
        assert "-w " in content or '-w "' in content, (
            "reconcile.sh remove_installation() must check writability " "with [ -w ] before removing binaries"
        )

    def test_remove_installation_no_sudo_for_writable_dir(self):
        """remove_installation should NOT use sudo for writable directories."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a fake binary in a writable directory
            fake_bin = Path(tmpdir) / "fake_tool"
            fake_bin.write_text("#!/bin/sh\necho fake")
            fake_bin.chmod(0o700)

            # Create a sudo stub that records calls
            sudo_marker = Path(tmpdir) / "sudo_called"
            sudo_stub = Path(tmpdir) / "sudo"
            sudo_stub.write_text(f"#!/bin/sh\ntouch '{sudo_marker}'\nexec \"$@\"\n")
            sudo_stub.chmod(0o700)

            result = self._source_and_run(f"""
export PATH="{tmpdir}:$PATH"
remove_installation "fake_tool" "manual" "fake_tool"
""")
            assert result.returncode == 0, f"removal failed: {result.stderr}"
            assert not fake_bin.exists(), "Binary should have been removed"
            assert not sudo_marker.exists(), "sudo should NOT be used for writable directories"

    def test_remove_installation_uses_sudo_for_nonwritable_dir(self):
        """remove_installation should use sudo for non-writable directories."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a subdirectory that we'll make non-writable
            restricted_dir = Path(tmpdir) / "restricted"
            restricted_dir.mkdir()

            # Create a fake binary
            fake_bin = restricted_dir / "fake_tool"
            fake_bin.write_text("#!/bin/sh\necho fake")
            fake_bin.chmod(0o700)

            # Create a sudo stub that records calls
            # Note: the stub can't actually remove the file (no real elevated
            # permissions), so exit code may be non-zero. We only check that
            # sudo was invoked.
            sudo_marker = Path(tmpdir) / "sudo_called"
            sudo_stub = Path(tmpdir) / "sudo"
            sudo_stub.write_text(f"#!/bin/sh\ntouch '{sudo_marker}'\nexec \"$@\"\n")
            sudo_stub.chmod(0o700)

            # Make the directory non-writable
            restricted_dir.chmod(0o500)

            try:
                self._source_and_run(f"""
export PATH="{restricted_dir}:{tmpdir}:$PATH"
remove_installation "fake_tool" "github_release_binary" "fake_tool" || true
""")
                assert sudo_marker.exists(), "sudo SHOULD be used for non-writable directories like /usr/local/bin"
            finally:
                # Restore permissions for cleanup
                restricted_dir.chmod(0o700)

    def test_remove_installation_error_when_no_sudo_and_nonwritable(self):
        """remove_installation should error gracefully when dir is not writable and sudo is unavailable."""
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_bin = Path(tmpdir) / "fake_tool"
            fake_bin.write_text("#!/bin/sh\necho fake")
            fake_bin.chmod(0o700)
            os.chmod(tmpdir, 0o500)
            try:
                result = subprocess.run(
                    [
                        "bash",
                        "-c",
                        f"""
                        source scripts/lib/reconcile.sh 2>/dev/null || source scripts/lib/common.sh
                        source scripts/lib/reconcile.sh
                        export PATH="{tmpdir}:$PATH"
                        # Hide sudo
                        sudo() {{ return 127; }}
                        export -f sudo
                        remove_installation "fake_tool" "manual" "fake_tool" 2>&1
                    """,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    cwd=str(Path(__file__).parent.parent),
                )
                combined = result.stdout + result.stderr
                assert (
                    "no write access" in combined.lower() or "sudo not available" in combined.lower() or result.returncode != 0
                )
            finally:
                os.chmod(tmpdir, 0o700)

    def test_remove_installation_github_release_writability_check(self):
        """github_release_binary case must check bin_dir writability."""
        content = (SCRIPTS_DIR / "lib" / "reconcile.sh").read_text()
        # Find the github_release_binary|manual case and verify it has writability logic
        # The pattern should be: check -w on the directory, then use sudo if not writable
        assert "sudo rm" in content, "reconcile.sh must use 'sudo rm' as fallback for non-writable dirs"


# ===========================================================================
# make upgrade version-reporting fixes
# (yq verbose flag, gh-aw stderr, gws URL, node symlink, npm off-PATH)
# ===========================================================================


class TestCatalogYq:
    """yq.json detection fix: -v means --verbose for mikefarah yq, so the
    generic probe captured a DEBUG-log timestamp instead of the version."""

    def test_yq_has_explicit_version_flag(self):
        with open(CATALOG_DIR / "yq.json") as f:
            data = json.load(f)
        assert data.get("version_flag") == "--version", (
            "yq needs version_flag=--version; its -v flag is --verbose and emits "
            "a debug log whose timestamp the version regex misparses"
        )


class TestCatalogGoogleWorkspaceCli:
    """google-workspace-cli download URL fix: asset is named
    google-workspace-cli-<arch>-..., not gws-<arch>-..."""

    def test_download_url_uses_correct_asset_prefix(self):
        with open(CATALOG_DIR / "google-workspace-cli.json") as f:
            data = json.load(f)
        tmpl = data["download_url_template"]
        assert (
            "google-workspace-cli-{arch}-unknown-linux-gnu.tar.gz" in tmpl
        ), "asset prefix must be 'google-workspace-cli-', the real release asset name"
        assert "/gws-{arch}-" not in tmpl, "the gws- asset prefix does not exist upstream"


@skip_on_windows
class TestVersionLineRespectsFlag:
    """get_version_line must use the catalog version_flag instead of the generic
    flag probe, which tries -v first and can capture verbose/log output."""

    def _fake_yq(self, tmp_path: Path) -> str:
        # Mimics mikefarah yq: -v is verbose (debug log to stderr with a
        # timestamp), --version prints the real version.
        script = tmp_path / "fakeyq"
        script.write_text(
            "#!/bin/sh\n"
            'case "$1" in\n'
            "  -v) echo 'time=2026-06-20T16:17:44.047+02:00 level=DEBUG "
            'msg="processed args: []"\' >&2 ;;\n'
            "  --version) echo 'fakeyq (https://example/) version v4.53.3' ;;\n"
            "esac\n"
        )
        script.chmod(0o755)
        return str(script)

    def test_without_flag_misparses_verbose_output(self, tmp_path):
        """Regression: the generic probe (-v first) grabs the log timestamp."""
        from cli_audit.detection import extract_version_number, get_version_line

        path = self._fake_yq(tmp_path)
        line = get_version_line(path, "fakeyq")
        assert line is not None
        # The bug: -v emits a DEBUG line whose timestamp (…44.047…) is misparsed
        # as the version. Pin the exact misparse so this fails loudly if the
        # generic probe ever stops exercising the -v-first behavior the fix guards.
        assert extract_version_number(line) == "44.047"

    def test_with_version_flag_returns_clean_version(self, tmp_path):
        """Fix: catalog version_flag=--version yields the real version."""
        from cli_audit.detection import extract_version_number, get_version_line

        path = self._fake_yq(tmp_path)
        line = get_version_line(path, "fakeyq", version_flag="--version")
        assert line is not None
        assert extract_version_number(line) == "4.53.3"


@skip_on_windows
class TestGithubReleaseStderrVersion:
    """github_release_binary.sh must detect versions printed to stderr (gh-aw
    prints `gh aw version vX.Y.Z` to stderr)."""

    def _content(self) -> str:
        return (SCRIPTS_DIR / "installers" / "github_release_binary.sh").read_text()

    def test_detect_version_helper_exists(self):
        assert "detect_version_string()" in self._content()

    def test_detect_version_falls_back_to_stderr(self):
        # `2>&1 >/dev/null` captures stderr while discarding stdout
        assert "2>&1 >/dev/null" in self._content(), "version detection must fall back to stderr for tools like gh-aw"

    def test_before_and_after_use_helper(self):
        content = self._content()
        assert 'before="$(detect_version_string)"' in content
        # after probes the copy this run installed, through the same helper
        assert 'after="$(detect_version_string "$installed_bin")"' in content


@skip_on_windows
class TestPrefersNvmNodeSymlink:
    """prefers_nvm_node must resolve symlinks: a ~/.local/bin/node shim pointing
    into ~/.nvm is still nvm-managed and must not trigger the apt removal path."""

    def test_symlinked_node_is_detected_as_nvm(self, tmp_path):
        nvm_bin = tmp_path / ".nvm" / "versions" / "node" / "v26.0.0" / "bin"
        nvm_bin.mkdir(parents=True)
        real_node = nvm_bin / "node"
        real_node.write_text("#!/bin/sh\necho v26.0.0")
        real_node.chmod(0o755)
        local_bin = tmp_path / ".local" / "bin"
        local_bin.mkdir(parents=True)
        (local_bin / "node").symlink_to(real_node)

        result = subprocess.run(
            [
                "bash",
                "-c",
                f"""
                export HOME="{tmp_path}"
                source scripts/lib/common.sh
                export PATH="{local_bin}:$PATH"
                if prefers_nvm_node; then echo NVM; else echo NOTNVM; fi
            """,
            ],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=str(PROJECT_ROOT),
        )
        assert "NVM" in result.stdout and "NOTNVM" not in result.stdout


@skip_on_windows
class TestResolveGlobalBin:
    """resolve_global_bin must find a binary in npm's global bin dir even when
    that dir is not on PATH (off-PATH npm prefix → eslint/gemini/pnpm <none>)."""

    def test_finds_binary_in_npm_global_bin_off_path(self, tmp_path):
        prefix_bin = tmp_path / "prefix" / "bin"
        prefix_bin.mkdir(parents=True)
        tool = prefix_bin / "faketool"
        tool.write_text("#!/bin/sh\necho 1.2.3")
        tool.chmod(0o755)
        fake_bin = tmp_path / "fakebin"
        fake_bin.mkdir()
        npm = fake_bin / "npm"
        # `npm prefix -g` -> our prefix; faketool itself is NOT on PATH
        npm.write_text(f'#!/bin/sh\n[ "$1" = "prefix" ] && echo "{tmp_path}/prefix"\nexit 0\n')
        npm.chmod(0o755)

        result = subprocess.run(
            [
                "bash",
                "-c",
                f"""
                source scripts/lib/common.sh
                export PATH="{fake_bin}:/usr/bin:/bin"
                resolve_global_bin faketool
            """,
            ],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=str(PROJECT_ROOT),
        )
        assert str(tool) in result.stdout

    def test_warn_if_bin_off_path_warns_when_off_path(self):
        result = subprocess.run(
            [
                "bash",
                "-c",
                """
                source scripts/lib/common.sh
                export PATH="/usr/bin:/bin"
                warn_if_bin_off_path mytool /opt/nowhere/bin/mytool 2>&1
            """,
            ],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=str(PROJECT_ROOT),
        )
        assert "not on PATH" in result.stdout

    def test_warn_if_bin_off_path_silent_when_on_path(self):
        result = subprocess.run(
            [
                "bash",
                "-c",
                """
                source scripts/lib/common.sh
                export PATH="/usr/bin:/bin"
                warn_if_bin_off_path mytool /bin/mytool 2>&1
            """,
            ],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=str(PROJECT_ROOT),
        )
        assert "not on PATH" not in result.stdout


def _extract_shell_func(rel_path: str, func_name: str) -> str:
    """Extract a top-level shell function (up to its column-0 closing brace) so
    the REAL function can be eval'd and tested in isolation."""
    out: list[str] = []
    capturing = False
    for ln in (SCRIPTS_DIR / rel_path).read_text().splitlines():
        if ln.startswith(f"{func_name}() {{"):
            capturing = True
        if capturing:
            out.append(ln)
            if ln == "}":
                break
    return "\n".join(out)


@skip_on_windows
class TestDetectVersionStringBehavior:
    """Behavioral tests for github_release_binary.sh::detect_version_string —
    the stderr fallback (gh-aw-style) and the version-token gate (banner reject)."""

    def _run(self, tmp_path, tool_body: str) -> str:
        tool = tmp_path / "faketool"
        tool.write_text("#!/bin/sh\n" + tool_body)
        tool.chmod(0o755)
        grb = next(
            ln
            for ln in (SCRIPTS_DIR / "installers/github_release_binary.sh").read_text().splitlines()
            if ln.startswith("GRB_VERSION_RE=")
        )
        func = _extract_shell_func("installers/github_release_binary.sh", "detect_version_string")
        script = (
            f'export PATH="{tmp_path}:$PATH"\n'
            # macOS/BSD has no `timeout`; shim it as a passthrough so the test is portable
            'if ! command -v timeout >/dev/null 2>&1; then timeout() { shift; "$@"; }; fi\n'
            f"{grb}\n{func}\n"
            "BINARY_NAME=faketool VERSION_COMMAND='' VERSION_FLAG='' detect_version_string\n"
        )
        return subprocess.run(
            ["bash", "-c", script],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=str(PROJECT_ROOT),
        ).stdout

    def test_stderr_only_version_is_detected(self, tmp_path):
        # gh-aw prints its --version to stderr
        assert "1.2.3" in self._run(tmp_path, 'echo "faketool version v1.2.3" >&2\n')

    def test_stderr_banner_is_rejected(self, tmp_path):
        # a no-version banner on stderr must NOT be surfaced as the version
        assert self._run(tmp_path, 'echo "Welcome to faketool, see the docs" >&2\n').strip() == ""

    def test_stdout_version_wins(self, tmp_path):
        assert "1.2.3" in self._run(tmp_path, 'echo "1.2.3"\n')


@skip_on_windows
class TestNpmGlobalVersionDetection:
    """npm_global.sh::get_npm_tool_version only prepends an off-PATH bin dir to
    PATH for a version_command, and never shadows an already-on-PATH lookup."""

    def _run(self, bin_path: str, version_command: str, extra_path: str = "") -> str:
        func = _extract_shell_func("installers/npm_global.sh", "get_npm_tool_version")
        script = (
            "source scripts/lib/common.sh\n"
            # macOS/BSD has no `timeout`; shim it as a passthrough so the test is portable
            'if ! command -v timeout >/dev/null 2>&1; then timeout() { shift; "$@"; }; fi\n'
            f"{extra_path}\n{func}\n"
            f'VERSION_COMMAND="{version_command}" VERSION_FLAG="" get_npm_tool_version "{bin_path}"\n'
        )
        return subprocess.run(
            ["bash", "-c", script],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=str(PROJECT_ROOT),
        ).stdout

    def test_prepends_offpath_bindir_for_version_command(self, tmp_path):
        off = tmp_path / "off" / "bin"
        off.mkdir(parents=True)
        tool = off / "faketool"
        tool.write_text("#!/bin/sh\necho 9.9.9\n")
        tool.chmod(0o755)
        # off/bin is NOT on PATH; the bare-name version_command must still resolve it
        assert "9.9.9" in self._run(str(tool), "faketool")

    def test_does_not_prepend_when_already_on_path(self, tmp_path):
        onp = tmp_path / "onp"
        onp.mkdir()
        tool = onp / "faketool"
        tool.write_text("#!/bin/sh\necho 1.0.0\n")
        tool.chmod(0o755)
        assert "1.0.0" in self._run(str(tool), "faketool", extra_path=f'export PATH="{onp}:$PATH"')


class TestComputeStatusDirection:
    """audit.compute_status uses DIRECTIONAL comparison: a tool ahead of the
    (possibly stale) baseline is UP-TO-DATE, not OUTDATED. Regression for the
    'make update (3 outdated) vs make upgrade (53 outdated)' data-model bug."""

    def test_installed_ahead_of_stale_baseline_is_up_to_date(self):
        import audit

        # ansible-core ahead of a stale committed baseline must NOT be OUTDATED
        assert audit.compute_status("2.21.1", "2.20.1") == "UP-TO-DATE"
        assert audit.compute_status("0.141.0", "0.101.0") == "UP-TO-DATE"

    def test_installed_behind_is_outdated(self):
        import audit

        assert audit.compute_status("0.9.0", "0.10.0") == "OUTDATED"

    def test_equal_is_up_to_date(self):
        import audit

        assert audit.compute_status("1.2.3", "1.2.3") == "UP-TO-DATE"
        # trailing-zero normalization
        assert audit.compute_status("7.28.00", "7.28.0") == "UP-TO-DATE"

    def test_missing_installed_is_not_installed(self):
        import audit

        assert audit.compute_status("", "1.0.0") == "NOT INSTALLED"

    def test_missing_latest_is_unknown(self):
        import audit

        # no known latest -> UNKNOWN, never a false OUTDATED
        assert audit.compute_status("1.0.0", "") == "UNKNOWN"


@skip_on_windows
class TestUpdateLocalPreservesLatest:
    """A full `--update-local` refreshes installed_version + status from live
    detection but PRESERVES each tool's existing latest_version, so a network-free
    refresh never clobbers the upstream data `make update` collected (which would
    show a target lower than installed and make update/upgrade disagree)."""

    def test_refreshes_installed_but_preserves_latest(self, tmp_path):
        snap = tmp_path / "snap.json"
        # git is present in CI; seed a stale installed + a deliberately-high latest
        snap.write_text(
            json.dumps(
                {
                    "__meta__": {"count": 1},
                    "tools": [
                        {"tool": "git", "installed_version": "0.0.1", "latest_version": "999.0.0", "status": "OUTDATED"}
                    ],
                }
            )
        )
        env = os.environ.copy()
        env.update(
            {
                "CLI_AUDIT_SNAPSHOT_FILE": str(snap),
                "CLI_AUDIT_LOCAL_FILE": str(tmp_path / "local.json"),
                "CLI_AUDIT_UPSTREAM_FILE": str(tmp_path / "upstream.json"),
                "CLI_AUDIT_OFFLINE": "1",
                "PYTHONUTF8": "1",
            }
        )
        r = subprocess.run(
            [sys.executable, "audit.py", "--update-local", "git"],
            capture_output=True,
            text=True,
            cwd=str(PROJECT_ROOT),
            env=env,
            timeout=60,
        )
        assert r.returncode == 0, r.stderr
        entry = next(t for t in json.loads(snap.read_text())["tools"] if t["tool"] == "git")
        # latest PRESERVED (not rebuilt from the empty/baseline upstream cache)
        assert entry["latest_version"] == "999.0.0", "latest must be preserved"
        # installed REFRESHED to the real git version (not the seeded 0.0.1)
        assert entry["installed_version"] not in ("", "0.0.1"), "installed must be refreshed"
        # directional status: real git (e.g. 2.x) < 999.0.0 -> OUTDATED
        assert entry["status"] == "OUTDATED"


@skip_on_windows
class TestUpdateBaselineMerges:
    """A tool-scoped `--update-baseline <tool>` must MERGE the collected entry
    into the existing committed baseline, never replace the whole file with only
    the requested tool (issue #125: `--update-baseline vault` dropped every other
    entry). Failed collections must likewise leave the existing entry intact."""

    def _seed_baseline(self, path):
        path.write_text(
            json.dumps(
                {
                    "__meta__": {"baseline_updated_at": "2026-01-01T00:00:00Z", "schema_version": 2, "source": "test"},
                    "versions": {
                        "keepme": {
                            "latest_tag": "v1.0.0",
                            "latest_version": "1.0.0",
                            "latest_url": "",
                            "tool_url": "",
                            "upstream_method": "gh",
                        },
                        "ripgrep": {
                            "latest_tag": "v0.0.1",
                            "latest_version": "0.0.1",
                            "latest_url": "",
                            "tool_url": "",
                            "upstream_method": "gh",
                        },
                    },
                }
            )
        )

    def test_single_tool_update_preserves_other_entries(self, tmp_path, monkeypatch):
        import argparse

        import audit

        baseline = tmp_path / "upstream_versions.json"
        self._seed_baseline(baseline)
        monkeypatch.setenv("CLI_AUDIT_UPSTREAM_FILE", str(baseline))

        with (
            patch.object(audit, "collect_latest_version", return_value=("v9.9.9", "9.9.9")),
            patch.object(audit, "get_github_rate_limit", return_value=None),
        ):
            rc = audit.cmd_update_baseline(argparse.Namespace(tools=["ripgrep"]))

        assert rc == 0
        data = json.loads(baseline.read_text())
        assert data["versions"]["ripgrep"]["latest_version"] == "9.9.9"
        assert "keepme" in data["versions"], "unrelated entries must survive a tool-scoped run"
        assert data["versions"]["keepme"]["latest_version"] == "1.0.0"

    def test_failed_collection_keeps_existing_entry(self, tmp_path, monkeypatch):
        import argparse

        import audit

        baseline = tmp_path / "upstream_versions.json"
        self._seed_baseline(baseline)
        monkeypatch.setenv("CLI_AUDIT_UPSTREAM_FILE", str(baseline))

        with (
            patch.object(audit, "collect_latest_version", side_effect=RuntimeError("network down")),
            patch.object(audit, "get_github_rate_limit", return_value=None),
        ):
            rc = audit.cmd_update_baseline(argparse.Namespace(tools=["ripgrep"]))

        assert rc == 0
        data = json.loads(baseline.read_text())
        # transient failure must not delete the committed entry
        assert data["versions"]["ripgrep"]["latest_version"] == "0.0.1"
        assert "keepme" in data["versions"]


class TestUpdateLocalRefreshesCycles:
    """`audit.py --update-local` must re-detect multi-version cycle rows.

    `make upgrade` opens with this network-free refresh. It used to skip every
    "tool@cycle" row, so the guide offered an upgrade for a python@3.14 that had
    already been installed, and the snapshot only caught up after an install ran.
    """

    def _snapshot(self, tmp_path, installed: str) -> Path:
        snap = tmp_path / "tools_snapshot.json"
        snap.write_text(
            json.dumps(
                {
                    "tools": [
                        {
                            "tool": "fakeruntime@1.2",
                            "base_tool": "fakeruntime",
                            "version_cycle": "1.2",
                            "is_multi_version": True,
                            "installed": installed,
                            "installed_version": installed,
                            "latest_upstream": "1.2.9",
                            "latest_version": "1.2.9",
                            "status": "OUTDATED",
                            "lifecycle_status": "active",
                        }
                    ]
                }
            )
        )
        return snap

    def test_cycle_row_is_re_detected(self, tmp_path):
        import audit
        from cli_audit.tools import Tool

        snap = self._snapshot(tmp_path, "1.2.0")
        existing = json.loads(snap.read_text())["tools"]
        by_name = {t["tool"]: t for t in existing}
        tool = Tool(name="fakeruntime", candidates=("fakeruntime",), source_kind="github", source_args=())

        class _Catalog:
            def has_tool(self, name):
                return name == "fakeruntime"

            def get_raw_data(self, name):
                return {"category": "general", "multi_version": {"enabled": True}}

        with (
            patch("cli_audit.catalog.ToolCatalog", return_value=_Catalog()),
            patch.object(
                audit,
                "detect_multi_versions",
                return_value=[
                    {
                        "cycle": "1.2",
                        "installed": "1.2.9",
                        "latest_upstream": "1.2.9",
                        "install_method": "manual",
                        "path": "/x",
                    }
                ],
            ),
        ):
            audit._refresh_multi_version_entries([tool], by_name, existing)

        assert by_name["fakeruntime@1.2"]["installed"] == "1.2.9"
        assert by_name["fakeruntime@1.2"]["status"] == "UP-TO-DATE"

    def test_full_refresh_path_calls_the_re_detection(self):
        """The non-merge branch must use the same helper, not skip '@' rows."""
        # explicit encoding: Windows defaults to cp1252, and audit.py holds non-ASCII text
        source = (PROJECT_ROOT / "audit.py").read_text(encoding="utf-8")
        calls = [ln for ln in source.splitlines() if ln.strip().startswith("_refresh_multi_version_entries(")]
        # merge path, and _refresh_cycle_rows for the full path
        assert len(calls) == 2, calls
        assert "_refresh_cycle_rows(existing, tools_list)" in source
        assert "continue  # multi-version cycle: no per-cycle local-only data" not in source


class TestRefreshCycleRows:
    """_refresh_cycle_rows must keep every row it does not re-detect."""

    ROW = {
        "tool": "fakeruntime@1.2",
        "base_tool": "fakeruntime",
        "version_cycle": "1.2",
        "installed": "1.2.0",
        "latest_upstream": "1.2.9",
        "status": "OUTDATED",
    }

    def _catalog(self, enabled=True):
        class _Catalog:
            def has_tool(self, name):
                return name == "fakeruntime"

            def get_raw_data(self, name):
                return {"category": "general", "multi_version": {"enabled": enabled}}

        return _Catalog()

    def test_row_outside_the_tool_list_survives(self):
        # `audit.py --update-local ripgrep` without MERGE: the runtime is not in tools_list
        import audit
        from cli_audit.tools import Tool

        existing = [dict(self.ROW)]
        other = Tool(name="fakeother", candidates=("fakeother",), source_kind="github", source_args=())
        with patch("cli_audit.catalog.ToolCatalog", return_value=self._catalog()):
            audit._refresh_cycle_rows(existing, [other])

        assert existing == [self.ROW]

    def test_failing_detection_keeps_the_rows(self):
        import audit
        from cli_audit.tools import Tool

        existing = [dict(self.ROW)]
        tool = Tool(name="fakeruntime", candidates=("fakeruntime",), source_kind="github", source_args=())
        with (
            patch("cli_audit.catalog.ToolCatalog", return_value=self._catalog()),
            patch.object(audit, "detect_multi_versions", side_effect=RuntimeError("probe failed")),
        ):
            audit._refresh_cycle_rows(existing, [tool])

        assert existing == [self.ROW]

    def test_detected_row_is_updated_in_place(self):
        import audit
        from cli_audit.tools import Tool

        existing = [dict(self.ROW)]
        tool = Tool(name="fakeruntime", candidates=("fakeruntime",), source_kind="github", source_args=())
        with (
            patch("cli_audit.catalog.ToolCatalog", return_value=self._catalog()),
            patch.object(
                audit,
                "detect_multi_versions",
                return_value=[
                    {
                        "cycle": "1.2",
                        "installed": "1.2.9",
                        "latest_upstream": "1.2.9",
                        "install_method": "manual",
                        "path": "/x",
                    }
                ],
            ),
        ):
            audit._refresh_cycle_rows(existing, [tool])

        assert existing[0]["installed"] == "1.2.9"
        assert existing[0]["status"] == "UP-TO-DATE"

    def test_runtime_ahead_of_stored_latest_is_up_to_date(self):
        # 3.14.8 installed while the snapshot still says 3.14.7: no upgrade offer
        import audit
        from cli_audit.tools import Tool

        existing = [dict(self.ROW)]
        tool = Tool(name="fakeruntime", candidates=("fakeruntime",), source_kind="github", source_args=())
        with (
            patch("cli_audit.catalog.ToolCatalog", return_value=self._catalog()),
            patch.object(
                audit,
                "detect_multi_versions",
                return_value=[
                    {
                        "cycle": "1.2",
                        "installed": "1.2.10",
                        "latest_upstream": "1.2.9",
                        "install_method": "manual",
                        "path": "/x",
                    }
                ],
            ),
        ):
            audit._refresh_cycle_rows(existing, [tool])

        assert existing[0]["status"] == "UP-TO-DATE"

    def test_failing_runtime_does_not_stop_the_others(self):
        # the merge path calls the helper directly; one failing runtime is skipped
        import audit
        from cli_audit.tools import Tool

        rows = [dict(self.ROW), dict(self.ROW, tool="otherruntime@2.0", base_tool="otherruntime", version_cycle="2.0")]
        by_name = {r["tool"]: r for r in rows}
        tools = [Tool(name=n, candidates=(n,), source_kind="github", source_args=()) for n in ("fakeruntime", "otherruntime")]

        class _Catalog:
            def has_tool(self, name):
                return True

            def get_raw_data(self, name):
                return {"category": "general", "multi_version": {"enabled": True}}

        def detect(name, cfg, supported):
            if name == "fakeruntime":
                raise RuntimeError("probe failed")
            return [{"cycle": "2.0", "installed": "2.0.1", "latest_upstream": "2.0.1", "install_method": "manual"}]

        with (
            patch("cli_audit.catalog.ToolCatalog", return_value=_Catalog()),
            patch.object(audit, "detect_multi_versions", side_effect=detect),
        ):
            audit._refresh_multi_version_entries(tools, by_name, rows)

        assert by_name["fakeruntime@1.2"] == self.ROW
        assert by_name["otherruntime@2.0"]["installed"] == "2.0.1"

    def test_broken_catalog_entry_keeps_the_rows(self):
        # a failure outside the per-runtime detection is caught by _refresh_cycle_rows
        import audit
        from cli_audit.tools import Tool

        class _Catalog:
            def has_tool(self, name):
                return True

            def get_raw_data(self, name):
                raise ValueError("corrupt catalog entry")

        existing = [dict(self.ROW)]
        tool = Tool(name="fakeruntime", candidates=("fakeruntime",), source_kind="github", source_args=())
        with patch("cli_audit.catalog.ToolCatalog", return_value=_Catalog()):
            audit._refresh_cycle_rows(existing, [tool])

        assert existing == [self.ROW]
