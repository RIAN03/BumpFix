from src.config import settings

from langgraph.checkpoint.postgres import PostgresSaver
from src.agent.stateGraph import agent_graph
from src.state import State
from src.services.sandbox_Github import Sandbox
from src.logger import logger
from src.services.github_ops import upgrade_requirement,push_branch,open_pull_request
from src.config import settings

from pydantic import BaseModel, HttpUrl

from fastapi import FastAPI, HTTPException, Request
import uvicorn

from uuid import uuid4

from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from pathlib import Path

from fastapi.responses import HTMLResponse

class UpgradeRequest(BaseModel):
    repo_url: HttpUrl
    package_name: str
    base_branch: str = "main"


class UpgradeTestsFailed(Exception):
    pass


def run_upgrade(repo_url: str, package: str, base_branch: str):

    DB_URI = settings.db_uri  # Change the key to match your .env
    # repo_url = inputs.repo_url      # Match the exact key in your .env
    token = settings.github_token      # Match the exact key in your .env
    # base_branch = inputs.base_branch
    branch = f"auto-heal/deps-update-{uuid4().hex[:8]}"
    # package = inputs.package_name           # Choose a package pinned in requirements.txt

    thread_id = "dependency-upgrade"
    sandbox = None

    with PostgresSaver.from_conn_string(DB_URI) as checkpointer:
        checkpointer.setup()
        builder = agent_graph()
        app = builder.compile(checkpointer=checkpointer)

        try:
            sandbox = Sandbox.create_from_github(
                repo_url=repo_url,
                token=token,
                base_branch=base_branch,
                new_branch=branch,
                project_subdir=".",  # Use "." if requirements.txt is at repo root
            )

            # Don’t attribute existing test failures to the dependency upgrade.
            baseline_code, baseline_output = sandbox.run_result(
                ["python", "-m", "pytest"]
            )
            logger.info("Baseline pytest exit_code=%s", baseline_code)

            if baseline_code != 0:
                logger.warning(
                    "Baseline tests failed before the upgrade; continuing so the "
                    "post-upgrade LangGraph repair loop can inspect the failure.\n%s",
                    baseline_output,
                )

            upgraded_version = upgrade_requirement(sandbox, package)
            print(f"Upgraded {package} to {upgraded_version}")

            initial_state = {
                "errors": "",
                "requirements_info": "",
                "folder_struct": "",
                "pytest_results": "",
                "max_retries": 6,
                "messages": [],
            }
            config = {
                "configurable": {
                    "thread_id": thread_id,
                    "sandbox": sandbox,
                }
            }

            result = app.invoke(initial_state, config=config)

            if result.get("pytest_exit_code") != 0:
                logger.error(
                    "Post-upgrade pytest failed (exit_code=%s):\n%s",
                    result.get("pytest_exit_code"),
                    result.get("pytest_results", "No pytest output was returned."),
                )
                raise UpgradeTestsFailed(
                    "Tests still fail after the repair retries; no PR was created."
                )

            push_branch(sandbox, token, branch)
            pr_url = open_pull_request(
                repo_url, token, branch, base_branch, package
            )
            print(f"Pull request: {pr_url}")

        finally:
            if sandbox is not None:
                sandbox.delete()
            checkpointer.delete_thread(thread_id)

    return {
        "status": "completed",
        "upgraded_version": upgraded_version,
        "pull_request_url": pr_url,
    }


# fastAPI implementation


app = FastAPI(
    title=settings.app_name,
    version="mark 1"
)

# -----------------------------------------
# TEMPLATES + STATIC FILES
# -----------------------------------------
# this code is alway common
# Find the project root safely.
BASE_DIR = Path(__file__).resolve().parent

# Serve CSS and JavaScript from /static.
app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static"
)

# Load HTML templates from /templates.
templates = Jinja2Templates(
    directory=BASE_DIR / "templates"
)

# -----------------------------------------
# TEMPLATES + STATIC FILES
# -----------------------------------------

@app.get("/",response_class=HTMLResponse)
async def home(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "app_name": settings.app_name,
            "environment": settings.environment
        }
    )

@app.get("/health")
def health():
    return {
        "status": "ok",
        "environment": settings.environment,
        "model": settings.llm_model
    }

@app.post("/inputs")
def create_upgrade(request: UpgradeRequest):
    try:
        return run_upgrade(
            repo_url=str(request.repo_url),
            package=request.package_name,
            base_branch=request.base_branch,
        )
    except UpgradeTestsFailed as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


if __name__ == "__main__":
    uvicorn.run(
        "app:app",
        host="127.0.0.1",
        port=8080,
        reload=True
    )