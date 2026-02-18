"""Unit tests for GitClient — all subprocess calls are mocked."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.adapters.git.client import GitClient


@pytest.fixture
def client():
    return GitClient()


def _make_proc(stdout: str = "", stderr: str = "", returncode: int = 0):
    proc = AsyncMock()
    proc.communicate.return_value = (stdout.encode(), stderr.encode())
    proc.returncode = returncode
    return proc


class TestCloneOrPull:
    @pytest.mark.asyncio
    async def test_clones_when_no_git_dir(self, client, tmp_path):
        target = str(tmp_path / "repo")
        proc = _make_proc(stdout="abc123\n")

        with patch("asyncio.create_subprocess_exec", return_value=proc) as mock_exec:
            sha = await client.clone_or_pull("git@host:repo.git", target, "main")

        calls = mock_exec.call_args_list
        clone_call = calls[0]
        assert "clone" in clone_call.args
        assert sha == "abc123"

    @pytest.mark.asyncio
    async def test_fetches_when_git_dir_exists(self, client, tmp_path):
        target = tmp_path / "repo"
        (target / ".git").mkdir(parents=True)

        proc = _make_proc(stdout="def456\n")

        with patch("asyncio.create_subprocess_exec", return_value=proc) as mock_exec:
            sha = await client.clone_or_pull("git@host:repo.git", str(target), "main")

        call_args = [c.args for c in mock_exec.call_args_list]
        assert any("fetch" in args for args in call_args)
        assert any("reset" in args for args in call_args)
        assert sha == "def456"

    @pytest.mark.asyncio
    async def test_raises_on_git_error(self, client, tmp_path):
        target = str(tmp_path / "repo")
        proc = _make_proc(stderr="fatal: not a repo", returncode=128)

        with patch("asyncio.create_subprocess_exec", return_value=proc):
            with pytest.raises(RuntimeError, match="Git command failed"):
                await client.clone_or_pull("git@host:bad.git", target, "main")


class TestGetLastCommitHash:
    @pytest.mark.asyncio
    async def test_returns_trimmed_sha(self, client):
        proc = _make_proc(stdout="  abc123def  \n")
        with patch("asyncio.create_subprocess_exec", return_value=proc):
            sha = await client.get_last_commit_hash("/some/dir")
        assert sha == "abc123def"


class TestListFiles:
    @pytest.mark.asyncio
    async def test_lists_matching_extensions(self, client, tmp_path):
        (tmp_path / "a.adoc").write_text("doc a")
        (tmp_path / "b.adoc").write_text("doc b")
        (tmp_path / "c.txt").write_text("not adoc")
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "d.adoc").write_text("doc d")

        result = await client.list_files(str(tmp_path), [".adoc"])
        assert len(result) == 3
        assert all(f.endswith(".adoc") for f in result)

    @pytest.mark.asyncio
    async def test_multiple_extensions(self, client, tmp_path):
        (tmp_path / "a.adoc").write_text("x")
        (tmp_path / "b.md").write_text("y")
        (tmp_path / "c.txt").write_text("z")

        result = await client.list_files(str(tmp_path), [".adoc", ".md"])
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_empty_dir_returns_empty(self, client, tmp_path):
        result = await client.list_files(str(tmp_path), [".adoc"])
        assert result == []


class TestGetChangedFiles:
    @pytest.mark.asyncio
    async def test_filters_by_extension(self, client, tmp_path):
        (tmp_path / "changed.adoc").write_text("x")
        (tmp_path / "changed.txt").write_text("y")

        diff_output = "changed.adoc\nchanged.txt\n"
        proc = _make_proc(stdout=diff_output)

        with patch("asyncio.create_subprocess_exec", return_value=proc):
            result = await client.get_changed_files(
                str(tmp_path), "abc123", [".adoc"]
            )

        assert len(result) == 1
        assert result[0].endswith("changed.adoc")

    @pytest.mark.asyncio
    async def test_skips_deleted_files(self, client, tmp_path):
        diff_output = "deleted.adoc\n"
        proc = _make_proc(stdout=diff_output)

        with patch("asyncio.create_subprocess_exec", return_value=proc):
            result = await client.get_changed_files(
                str(tmp_path), "abc123", [".adoc"]
            )

        assert result == []

    @pytest.mark.asyncio
    async def test_empty_diff(self, client, tmp_path):
        proc = _make_proc(stdout="")
        with patch("asyncio.create_subprocess_exec", return_value=proc):
            result = await client.get_changed_files(
                str(tmp_path), "abc123", [".adoc"]
            )
        assert result == []
