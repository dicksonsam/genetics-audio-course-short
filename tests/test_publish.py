"""Publishing to gh-pages, against a real local bare repository standing in for GitHub."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from genetics_audio.publish import publish, without_credentials


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch):
    """Keeps the user's global git config (signing, hooks, templates) out of the test."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


@pytest.fixture
def remote(tmp_path) -> Path:
    path = tmp_path / "remote.git"
    git(tmp_path, "init", "--quiet", "--bare", str(path))
    return path


@pytest.fixture
def project(tmp_path, remote) -> Path:
    """A working repository whose origin is the bare remote, with an identity configured."""
    path = tmp_path / "project"
    path.mkdir()
    git(path, "init", "--quiet", "--initial-branch", "main")
    git(path, "config", "user.name", "Test Publisher")
    git(path, "config", "user.email", "publisher@example.org")
    git(path, "remote", "add", "origin", str(remote))
    return path


def make_site(path: Path, files: dict[str, str]) -> Path:
    for name, content in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(content, encoding="utf-8")
    return path


@pytest.fixture
def site(tmp_path) -> Path:
    return make_site(
        tmp_path / "site",
        {"index.html": "<html>", ".nojekyll": "", "audio/01-dna.m4a": "audio", "feed.xml": "<rss/>"},
    )


def remote_files(remote: Path) -> list[str]:
    return sorted(git(remote, "ls-tree", "-r", "--name-only", "gh-pages").splitlines())


def test_publish_creates_gh_pages_with_the_site_in_one_commit(site, project, remote):
    url = publish(site, project)

    assert url == str(remote)
    assert remote_files(remote) == [".nojekyll", "audio/01-dna.m4a", "feed.xml", "index.html"]
    assert git(remote, "rev-list", "--count", "gh-pages") == "1"
    assert git(remote, "log", "-1", "--format=%an <%ae>", "gh-pages") == "Test Publisher <publisher@example.org>"


def test_publishing_again_replaces_the_branch_with_a_single_commit(site, project, remote):
    publish(site, project)
    (site / "audio" / "01-dna.m4a").unlink()
    (site / "audio" / "02-genes.m4a").write_text("new audio", encoding="utf-8")

    publish(site, project)

    assert git(remote, "rev-list", "--count", "gh-pages") == "1"
    assert remote_files(remote) == [".nojekyll", "audio/02-genes.m4a", "feed.xml", "index.html"]


def test_publish_leaves_the_project_repository_alone(site, project, remote):
    publish(site, project)

    assert git(project, "branch", "--list") == ""  # no commits or branches were made locally
    assert git(project, "status", "--porcelain") == ""


def test_publish_refuses_a_directory_without_index_html(tmp_path, project, remote):
    empty = make_site(tmp_path / "not-a-site", {"feed.xml": "<rss/>"})

    with pytest.raises(FileNotFoundError, match="index.html"):
        publish(empty, project)

    assert git(remote, "branch", "--list") == ""


def test_publish_reports_a_missing_remote(site, project):
    with pytest.raises(RuntimeError, match="git remote get-url upstream failed"):
        publish(site, project, remote="upstream")


def test_publish_to_a_remote_configured_as_a_relative_path(site, project, remote):
    git(project, "remote", "set-url", "origin", "../remote.git")

    publish(site, project)

    assert remote_files(remote) == [".nojekyll", "audio/01-dna.m4a", "feed.xml", "index.html"]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("https://user:ghp_token@github.com/a/b.git", "https://github.com/a/b.git"),
        ("https://x-access-token:abc123@github.com/a/b", "https://github.com/a/b"),
        ("https://token@github.com/a/b", "https://github.com/a/b"),
        (
            "fatal: unable to access 'https://u:secret@github.com/a/b.git/': denied",
            "fatal: unable to access 'https://github.com/a/b.git/': denied",
        ),
        ("https://github.com/a/b.git", "https://github.com/a/b.git"),
        ("git@github.com:a/b.git", "git@github.com:a/b.git"),
        ("ssh://git@github.com/a/b.git", "ssh://github.com/a/b.git"),
    ],
)
def test_without_credentials_strips_user_info_from_urls(text, expected):
    assert without_credentials(text) == expected


def test_without_credentials_strips_every_url_in_the_text():
    text = "push https://a:1@h.example/x failed, retry https://b:2@h.example/y"

    assert without_credentials(text) == "push https://h.example/x failed, retry https://h.example/y"
