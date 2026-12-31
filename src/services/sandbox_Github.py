from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
import shutil
import docker
import base64
from urllib.parse import urlparse


def github_git_env(token):
    if not token:
        return {}

    basic = base64.b64encode(
        f"x-access-token:{token}".encode("utf-8")
    ).decode("ascii")

    # Git reads this for this process; it isn't written into the repo's config.
    return {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
        "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {basic}",
        "GIT_TERMINAL_PROMPT": "0",
    }


class Sandbox:
    @classmethod
    def create_from_github(
        cls,
        repo_url,
        token,
        base_branch,
        new_branch,
        project_subdir=".",
    ):
        parsed = urlparse(repo_url)
        if parsed.scheme != "https" or parsed.hostname != "github.com":
            raise ValueError("Use an HTTPS URL for a github.com repository")
        if parsed.username or parsed.password:
            raise ValueError("Do not put credentials in the repository URL")

        self = cls.__new__(cls)
        self._temp = TemporaryDirectory(prefix="sandbox-")
        self.workspace = Path(self._temp.name) / "workspace"
        self.workspace.mkdir(parents=True)
        self.client = None
        self.container = None
        self.container_workdir = "/workspace"

        try:
            self.client = docker.from_env()
            self.container = self.client.containers.run(
                "python:3.11-slim",
                ["python", "-c", "import time; time.sleep(10**9)"],
                detach=True,
                working_dir="/workspace",
                volumes={
                    str(self.workspace): {
                        "bind": "/workspace",
                        "mode": "rw",
                    }
                },
            )

            self.run([
                "sh", "-c",
                "apt-get update && apt-get install -y --no-install-recommends git "
                "&& rm -rf /var/lib/apt/lists/*",
            ])

            git_env = github_git_env(token)
            self.run(
                ["git", "clone", "--single-branch", "--branch", base_branch,
                repo_url, "/workspace/repo"],
                environment=git_env,
            )

            repo_root = self.workspace / "repo"
            project_subdir = Path(project_subdir)
            if project_subdir.is_absolute():
                raise ValueError("Project directory must be relative to the repo")

            self.project_root = (repo_root / project_subdir).resolve()
            try:
                project_relative = self.project_root.relative_to(repo_root.resolve())
            except ValueError:
                raise ValueError("Project directory must stay inside the repo")

            if not self.project_root.is_dir():
                raise FileNotFoundError(
                    f"Project directory not found: {self.project_root}"
                )

            self.container_workdir = str(
                PurePosixPath("/workspace/repo", *project_relative.parts)
            )

            self.run(["git", "switch", "-c", new_branch])

            if not (self.project_root / "requirements.txt").is_file():
                raise FileNotFoundError("requirements.txt not found in project directory")

            self.run(["python", "-m", "pip", "install", "-r", "requirements.txt"])
            return self

        except Exception:
            self.delete()
            raise

    def run(self, command, environment=None):
        result = self.container.exec_run(
            command,
            workdir=self.container_workdir,
            environment=environment,
        )
        output = (result.output or b"").decode(errors="replace")
        if result.exit_code != 0:
            raise RuntimeError(output)
        return output

    def run_result(self, command):
        result = self.container.exec_run(command, workdir=self.container_workdir)
        output = (result.output or b"").decode(errors="replace")
        return result.exit_code, output

    def _file_path(self, relative_path):
        root = self.project_root.resolve()
        relative_path = Path(relative_path)
        if relative_path.is_absolute():
            raise ValueError("Path must be relative to the project root")

        path = (root / relative_path).resolve()
        try:
            path.relative_to(root)
        except ValueError:
            raise ValueError("Path must stay inside the project root")
        return path

    def read(self, relative_path):
        return self._file_path(relative_path).read_text(encoding="utf-8")

    def write(self, relative_path, content):
        path = self._file_path(relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def delete(self):
        try:
            if self.container is not None:
                self.container.remove(force=True)
                self.container = None
        finally:
            self._temp.cleanup()
            if self.client is not None:
                self.client.close()