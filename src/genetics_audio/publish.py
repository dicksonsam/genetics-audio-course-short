"""Publishes the built site to the repository's gh-pages branch, which GitHub Pages serves."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

BRANCH = "gh-pages"


def publish(site_dir: Path, repo_dir: Path, remote: str = "origin") -> str:
    """
    Replaces the gh-pages branch with a single commit holding `site_dir`. The branch keeps no history on purpose:
    the audio is a build product that can be regenerated, and keeping every render would grow the repository by
    over a hundred megabytes each time. Returns the remote URL that was pushed to, without any credentials in it.
    """
    if not (site_dir / "index.html").is_file():
        raise FileNotFoundError(f"{site_dir} does not look like a built site (no index.html)")
    url = _git(repo_dir, "remote", "get-url", remote)
    # The push runs from a temporary folder, so a remote given as a relative path must be made absolute first.
    if "://" not in url and (repo_dir / url).exists():
        url = str((repo_dir / url).resolve())
    name = _git(repo_dir, "config", "user.name")
    email = _git(repo_dir, "config", "user.email")

    with tempfile.TemporaryDirectory(prefix="genetics-audio-publish-") as tmp:
        work = Path(tmp) / "site"
        shutil.copytree(site_dir, work)
        _git(work, "init", "--quiet", "--initial-branch", BRANCH)
        _git(work, "config", "user.name", name)
        _git(work, "config", "user.email", email)
        _git(work, "add", "--all")
        _git(work, "commit", "--quiet", "--message", "Publish site")
        _git(work, "push", "--quiet", "--force", url, f"{BRANCH}:{BRANCH}")
    return without_credentials(url)


def without_credentials(text: str) -> str:
    """Removes user:token@ from any URL in the text, so a remote URL holding a token is never printed."""
    return re.sub(r"(\w+://)[^/@\s]+@", r"\1", text)


def _git(cwd: Path, *args: str) -> str:
    """Runs git in `cwd` and returns its trimmed output; raises with git's own message on failure."""
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        command = without_credentials(" ".join(args))
        raise RuntimeError(f"git {command} failed: {without_credentials(result.stderr.strip())}")
    return result.stdout.strip()
