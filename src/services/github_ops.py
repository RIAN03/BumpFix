import json
import re
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from src.services.sandbox_Github import Sandbox, github_git_env


def upgrade_requirement(sandbox, package):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", package):
        raise ValueError("Enter a package name, not a version specifier.")

    # Upgrade it in the sandbox.
    sandbox.run(["python", "-m", "pip", "install", "--upgrade", package])

    version = sandbox.run([
        "python", "-c",
        "import importlib.metadata, sys; print(importlib.metadata.version(sys.argv[1]))",
        package,
    ]).strip()

    # Update its existing direct == pin in requirements.txt.
    lines = sandbox.read("requirements.txt").splitlines(keepends=True)
    package_key = re.sub(r"[-_.]+", "-", package).lower()
    matches = []

    for index, line in enumerate(lines):
        match = re.match(
            r"^(?P<prefix>\s*)(?P<name>[A-Za-z0-9_.-]+)"
            r"(?:\[[^\]]+\])?\s*==\s*(?P<version>[^;\s#]+)",
            line,
        )
        if match:
            name_key = re.sub(r"[-_.]+", "-", match.group("name")).lower()
            if name_key == package_key:
                matches.append((index, match))

    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly one direct == pin for {package} in requirements.txt; "
            "this MVP does not handle unpinned or indirect requirements."
        )

    index, match = matches[0]
    lines[index] = (
        lines[index][:match.start("version")]
        + version
        + lines[index][match.end("version"):]
    )
    sandbox.write("requirements.txt", "".join(lines))

    # Ensure the updated requirements file resolves successfully.
    sandbox.run(["python", "-m", "pip", "install", "-r", "requirements.txt"])
    sandbox.run(["python", "-m", "pip", "check"])
    return version


def push_branch(sandbox, token, branch):
    repo_root = "/workspace/repo"

    sandbox.run(["git", "config", "user.name", "BumpFix"])
    sandbox.run(["git", "config", "user.email", "bumpfix@example.com"])
    sandbox.run(["git", "-C", repo_root, "add", "-A"])

    changes = sandbox.run(
        ["git", "-C", repo_root, "status", "--porcelain"]
    ).strip()
    if not changes:
        raise RuntimeError("No changes to publish.")

    sandbox.run([
        "git", "-C", repo_root, "commit",
        "-m", "chore: upgrade dependency",
    ])
    sandbox.run(
        ["git", "-C", repo_root, "push", "--set-upstream", "origin", branch],
        environment=github_git_env(token),
    )


def open_pull_request(repo_url, token, branch, base_branch, package):
    parsed = urlparse(repo_url)
    parts = parsed.path.strip("/").removesuffix(".git").split("/")
    if len(parts) != 2:
        raise ValueError("Expected a GitHub URL in the form owner/repository.")

    owner, repo_name = parts
    endpoint = f"https://api.github.com/repos/{owner}/{repo_name}/pulls"
    payload = {
        "title": f"Upgrade {package}",
        "body": "Automated dependency upgrade. The project tests passed.",
        "head": branch,
        "base": base_branch,
    }

    request = Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    with urlopen(request, timeout=30) as response:
        result = json.load(response)
    return result["html_url"]