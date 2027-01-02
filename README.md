<div align="center">

# BumpFix

<img src="https://readme-typing-svg.demolab.com?font=Inter&weight=600&size=22&duration=2800&pause=900&color=315FE8&center=true&vCenter=true&width=640&lines=Upgrade+with+confidence.;Test.+Repair.+Ship.;Dependency+updates%2C+without+the+busywork." alt="Upgrade with confidence. Test. Repair. Ship.">

**An AI-assisted workflow for safer Python dependency upgrades.**

[How it works](#how-it-works) · [Get started](#get-started) · [API](#api)

</div>

---

## What it does

Give BumpFix a GitHub repository and a pinned package. It creates a temporary
Docker workspace, upgrades the package, runs the project tests, and asks an AI
agent to investigate and repair test failures. When the tests pass, BumpFix
pushes a branch and opens a pull request for you to review.

## How it works

```text
GitHub repository
       ↓
Baseline tests → Upgrade package → Test and repair → Push branch → Pull request
                                      ↖ retry if needed
```

1. Clones the selected repository and runs its baseline tests.
2. Upgrades the requested package and updates its existing `==` pin in
   `requirements.txt`.
3. Runs tests. If they fail, the agent can inspect and edit project files, then
   tests run again within a limited retry budget.
4. If the post-upgrade tests pass, pushes a new branch and opens a pull request.

The workflow logs progress in the server console. The web page currently shows
the request status and workflow overview; it does not stream live backend logs.

## Get started

### Prerequisites

- Python 3.11
- Docker Desktop running
- PostgreSQL database for LangGraph checkpoints
- A Gemini API key and a Tavily API key
- A GitHub token with permission to push to the target repository and create
  pull requests

### Install

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Create a `.env` file in the project root and fill in your own values:

```dotenv
GEMINI_API_KEY=your-gemini-api-key
TAVILY_API_KEY=your-tavily-api-key
github_token=your-github-token
github_link=https://github.com/owner/repository
db_uri=postgresql://user:password@localhost:5432/bumpfix
package_name=sqlalchemy
llm_model=gemini-3.5-flash-lite
```

Keep `.env` private; never commit API keys or tokens. The GitHub token must have
write access to the repository submitted to BumpFix. Organization repositories
may also require token approval or SSO authorization.

### Start the server

```powershell
uvicorn app:app --host 127.0.0.1 --port 8080 --reload
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). The health endpoint is at
`/health`.

## API

Start an upgrade with `POST /inputs`:

```json
{
  "repo_url": "https://github.com/owner/repository",
  "package_name": "sqlalchemy",
  "base_branch": "main"
}
```

`base_branch` is optional and defaults to `main`. The repository must be hosted
on GitHub over HTTPS and have a root-level `requirements.txt` containing exactly
one direct `package==version` pin for the package you request.

- **200** — tests passed and the pull request was created.
- **422** — repair attempts finished but the post-upgrade tests still fail.
- **Other errors** — check the server console for the underlying failure.

Baseline test failures are logged, but the workflow currently continues with
the upgrade and repair process. Review the pull request and its test results
before merging.
