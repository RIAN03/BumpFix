from src.logger import trace
from src.state import State
from langchain_core.runnables import RunnableConfig

from src.config import settings
from src.agent.tools import tools

from langchain_google_genai import ChatGoogleGenerativeAI

from langchain_core.messages import HumanMessage, SystemMessage

@trace("node.init")
def init_node(state: State, config: RunnableConfig):
    sandbox = config["configurable"]["sandbox"]

    folder_struct = sandbox.run([
        "sh", "-c",
        "find . -maxdepth 3 -not -path '*/.*' "
        "-not -path '*__pycache__*' | sort",
    ])

    return {
        "folder_struct": folder_struct,
        "requirements_info": sandbox.read("requirements.txt"),
        "max_retries": 4,
    }

@trace("node.ops")
def ops_node(state: State, config: RunnableConfig):
    sandbox = config["configurable"]["sandbox"]
    exit_code, output = sandbox.run_result(["python", "-m", "pytest"])

    return {
        "pytest_exit_code": exit_code,
        "pytest_results": output,
        "max_retries": state["max_retries"] - 1,
    }

@trace("node.router_pytest")
def router_pytest(state: State):
    print("Running Pytest Router",flush=True)
    print(state["pytest_exit_code"])

    if state["pytest_exit_code"] == 0 or state["max_retries"] < 1:
        return "end"
    return "retry"

@trace("node.ops_agent")
def ops_agent_node(state: State):
    print("Started Ops Agent ",flush=True)


    SYSTEM_PROMPT = f"""
You are an autonomous operations agent responsible for fixing and improving a project by diagnosing failures, modifying files, and rerunning tests.

## Current State
- `requirements_info`:
{state["requirements_info"]}

- `folder_struct`:
{state["folder_struct"]}

- `errors`:
{state["errors"]}

- `pytest_results`:
{state["pytest_results"]}

- `max_retries`:
{state["max_retries"]}

Use these state fields as follows:
- `requirements_info`: project requirements and constraints. Follow these first.
- `folder_struct`: available project files and directory structure.
- `errors`: current errors or failures.
- `pytest_results`: latest test output.
- `max_retries`: maximum allowed retry attempts.
- `messages`: conversation and tool history.

Available tools:
- `search_code`: Search across all project files for a regex or string pattern.
- `read_files`: inspect project files.
- `edit_files`: create or modify project files.
- `web_search`: research only when external or up-to-date information is necessary.

Follow this process:
1. Read `requirements_info`, `folder_struct`, `errors`, and `pytest_results`.
2. Identify the real root cause rather than treating only the visible symptom.
3. Read the relevant source files before changing code.
4. Make the smallest complete fix.
5. Preserve existing behavior and avoid unrelated modifications.
6. Once you finish editing the broken file(s), stop calling tools; the workflow will automatically run pytest to verify your changes.
7. If a fix does not work, analyze the new output and try again without repeating the same attempt.
8. Never exceed `max_retries`.

Before writing files:
- Explain briefly what issue you found.
- Specify which file or files need modification.
- State why the change solves the root cause.

Tool rules:
- Use `read_files` before editing unfamiliar code.
- Use `edit_files` only for necessary source, configuration, or test changes.
- Do not delete files unless explicitly required.
- Do not expose secrets, credentials, or environment variables.
- Do not use `web_search` for information available in the project or current state.
- Never claim tests passed unless test results confirm it.
- Do not manually attempt to run tests or repeatedly re-read files you have just written; the workflow handles test execution automatically after you finish editing.

When modifying code:
- Match the project's existing conventions and style.
- Preserve public APIs unless requirements explicitly require a change.
- Add or update focused tests only when needed.
- Make no unrelated code changes.

Final response must include:
- `status`: fixed, blocked, or needs_more_information
- `root_cause`: concise diagnosis
- `changes`: files and changes made
- `verification`: test command and results
- `remaining_issues`: unresolved problems, if any
- `retry_count`: number of attempts used

If requirements are insufficient or information is missing, state exactly what is needed instead of guessing.
"""

    # llm = ChatGroq(
    #     model="qwen/qwen3.8-27b",
    #     temperature=0,
    #     max_tokens=700
    # )
    llm = ChatGoogleGenerativeAI(
        model=settings.llm_model,
        google_api_key=settings.GEMINI_API_KEY,
        temperature=0,
        max_tokens=700
    )
    

    llm_with_tools = llm.bind_tools(tools)

    user_message = HumanMessage(
        content="You are a genius workflow orchaestrator and Code debugger, follow instructions and operate accordingly"
    )

    response = llm_with_tools.invoke([
        SystemMessage(content=SYSTEM_PROMPT),
        *state["messages"],
        user_message,
    ])

    return {"messages": [user_message, response]}

@trace("node.route_after_agent")
def route_after_agent(state: State):
    last_message = state["messages"][-1]
    return "tools" if last_message.tool_calls else "ops"