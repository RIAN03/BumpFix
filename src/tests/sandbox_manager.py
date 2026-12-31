from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
import shutil
import docker


class Sandbox:
    @classmethod
    def create(cls, source, project_subdir="ecommerce_api"):
        self = cls.__new__(cls)
        self._temp = TemporaryDirectory(prefix="sandbox-")
        self.workspace = Path(self._temp.name) / "workspace"
        self.client = None
        self.container = None

        try:
            shutil.copytree(
                Path(source).resolve(),
                self.workspace,
                ignore=shutil.ignore_patterns(".git", "__pycache__"),
            )

            project_subdir = Path(project_subdir)
            if project_subdir.is_absolute():
                raise ValueError("Project directory must be relative to the workspace")

            workspace_root = self.workspace.resolve()
            self.project_root = (workspace_root / project_subdir).resolve()
            try:
                project_relative = self.project_root.relative_to(workspace_root)
            except ValueError:
                raise ValueError("Project directory must stay inside the workspace")
            if not self.project_root.is_dir():
                raise FileNotFoundError(f"Project directory not found: {self.project_root}")

            self.container_workdir = str(
                PurePosixPath("/workspace", *project_relative.parts)
            )

            self.client = docker.from_env()
            self.container = self.client.containers.run(
                "python:3.11-slim",
                ["python", "-c", "import time; time.sleep(10**9)"],
                detach=True,
                working_dir=self.container_workdir,
                volumes={
                    str(self.workspace): {
                        "bind": "/workspace",
                        "mode": "rw",
                    }
                },
            )

            self.run(["python", "-m", "pip", "install", "-r", "requirements.txt"])
            return self
        except Exception:
            self.delete()
            raise

    def run(self, command):
        result = self.container.exec_run(
            command,
            workdir=self.container_workdir,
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