"""Git client — async subprocess-based git operations."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class GitClient:
    async def clone_or_pull_with_token(
        self, repo_url: str, target_dir: str, branch: str, token: str
    ) -> str:
        """Clone or pull a GitHub HTTPS repo, injecting a PAT as credentials."""
        if repo_url.startswith("https://"):
            # Embed token: https://x-access-token:{token}@github.com/...
            credentialed_url = repo_url.replace(
                "https://", f"https://x-access-token:{token}@", 1
            )
        else:
            credentialed_url = repo_url
        return await self.clone_or_pull(credentialed_url, target_dir, branch)

    async def clone_or_pull(
        self, repo_url: str, target_dir: str, branch: str = "main"
    ) -> str:
        target = Path(target_dir)
        if (target / ".git").exists():
            logger.info("Pulling %s in %s", branch, target_dir)
            await self._run("git", "-C", target_dir, "fetch", "origin", branch)
            await self._run(
                "git", "-C", target_dir, "reset", "--hard", f"origin/{branch}"
            )
        else:
            logger.info("Cloning %s into %s", repo_url, target_dir)
            target.parent.mkdir(parents=True, exist_ok=True)
            await self._run(
                "git",
                "clone",
                "--branch",
                branch,
                "--single-branch",
                repo_url,
                target_dir,
            )
        return await self.get_last_commit_hash(target_dir)

    async def get_last_commit_hash(self, target_dir: str) -> str:
        proc = await asyncio.create_subprocess_exec(
            "git",
            "-C",
            target_dir,
            "rev-parse",
            "HEAD",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        return stdout.decode().strip()

    async def list_files(self, target_dir: str, extensions: list[str]) -> list[str]:
        target = Path(target_dir)
        result: list[str] = []
        for ext in extensions:
            result.extend(str(p) for p in target.rglob(f"*{ext}"))
        return sorted(result)

    async def get_changed_files(
        self, target_dir: str, since_commit: str, extensions: list[str]
    ) -> list[str]:
        """Return files changed since *since_commit* that match *extensions*."""
        output = await self._run(
            "git",
            "-C",
            target_dir,
            "diff",
            "--name-only",
            since_commit,
            "HEAD",
        )
        ext_set = {e.lstrip(".") for e in extensions}
        changed: list[str] = []
        target = Path(target_dir)
        for line in output.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            if any(line.endswith(f".{e}") for e in ext_set):
                full = target / line
                if full.exists():
                    changed.append(str(full))
        return sorted(changed)

    async def _run(self, *args: str) -> str:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(
                f"Git command failed ({proc.returncode}): {stderr.decode()}"
            )
        return stdout.decode()
