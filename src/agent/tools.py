from langchain_tavily import TavilySearch
import shlex

from langgraph.prebuilt import ToolNode
from langchain_core.tools import tool
from src.logger import trace

from typing import Annotated

from langchain_core.runnables import RunnableConfig

MAX_READ_LINES = 150
MAX_SEARCH_MATCHES = 50

@tool
@trace("tool.search_code")
def search_code(
    pattern: Annotated[
        str,
        "Extended regex (grep -E) or exact symbol/string to find (e.g., 'def create_order', 'OrderSchema', or 'httpx'). Avoid overly broad terms like 'import' or 'self'.",
    ],
    config: RunnableConfig,
) -> str:
    """Search across all project files for a regex or string pattern.

    Use this FIRST to locate which file and line number define or reference a function, class, or error.
    Returns up to 50 matches formatted as `filepath:line_number:code`. If capped at 50 results, refine your pattern to be more specific.
    """
    print("Search Tool started")
    sandbox = config["configurable"]["sandbox"]

    safe_pattern = shlex.quote(pattern)
    cmd = [
        "sh",
        "-c",
        f"grep -rnE {safe_pattern} . --exclude-dir=.venv --exclude-dir=__pycache__ || true"
    ]

    lines = sandbox.run(cmd).splitlines()
    if not lines:
        return f"No matches found for '{pattern}'."

    truncated = len(lines) > MAX_SEARCH_MATCHES
    shown = [line[:200] for line in lines[:MAX_SEARCH_MATCHES]]  # Also cap long minified lines
    result = "\n".join(shown)

    if truncated:
        result += f"\n... (showing first {MAX_SEARCH_MATCHES} matches; narrow your search pattern for more specific results)"
    
    
    print(f"pattern = {pattern}, code_found = {result}",flush=True)

    return result

    
@tool
@trace("tool.read_files")
def read_files(
    file_path: Annotated[
        str,
        "Relative path to the file in the workspace (e.g., 'services.py' or 'tests/test_orders.py').",
    ],
    config: RunnableConfig,
    start_line: Annotated[
        int,
        "1-indexed starting line number. When jumping to a traceback or search hit, start ~15 lines earlier for context.",
    ] = 1,
    end_line: Annotated[
        int,
        f"1-indexed ending line number. Defaults to 80 and is capped at {MAX_READ_LINES} lines per call.",
    ] = 80,
) -> str:
    """Read a bounded slice of a project file with 1-indexed line numbers (`line_num: code`).

    Use this BEFORE calling `edit_files` to inspect exact code and indentation.
    If the output is truncated at the line cap, call `read_files` again with `start_line` set to the next unread line.
    """
   
    
    print("Used Read Tool",flush=True)
    sandbox = config["configurable"]["sandbox"]
    print(f"file path - {file_path}",flush=True)
    Code_lines = sandbox.read(file_path).splitlines()
    print(Code_lines,flush=True)

    total = len(Code_lines)
    start = max(1,start_line)
    end = min(total,end_line, start + MAX_READ_LINES - 1)

    numbered = [f"{i}: {Code_lines[i - 1]}" for i in range(start, end + 1)]
    header = f"--- {file_path} (lines {start}-{end} of {total}) ---"
    footer = f"\n... (truncated at {MAX_READ_LINES} lines; call read_files with start_line={end + 1} for more)" if end < min(total, end_line) else ""

    output = f"{header}\n" + "\n".join(numbered) + footer
    
    print(output,flush=True)

    return output

@tool
@trace("tool.edit_files")
def edit_files(
    file_path: Annotated[
        str,
        "Relative path to the existing file to modify (e.g., 'services.py' or 'requirements.txt').",
    ],
    old_text: Annotated[
        str,
        "Exact, verbatim multi-line code snippet from `read_files` to replace. Do NOT include line number prefixes (like '42: '). Must match whitespace and indentation identically and appear only once in the file.",
    ],
    new_text: Annotated[
        str,
        "The replacement code snippet with proper indentation that will replace `old_text`.",
    ],
    config: RunnableConfig,
) -> str:
    """Surgically replace an exact block of text inside an existing file without rewriting the whole file.

    Rules:
    - You MUST read the file with `read_files` first.
    - Include 2-3 surrounding lines in `old_text` so the match is 100% unique.
    - Strip the `123: ` line-number prefixes returned by `read_files` before passing `old_text`.
    """
    print("Used Edit Tool",flush=True)
    print(f"file path - {file_path}",flush=True)

    sandbox = config["configurable"]["sandbox"]
    content = sandbox.read(file_path)

    count = content.count(old_text)
    if count == 0:
        return f"Error: `old_text` not found in {file_path}. Read the file again to verify exact indentation and whitespace."
    if count > 1:
        return f"Error: `old_text` matched {count} times in {file_path}. Include more surrounding lines so the match is unique."


    updated_content = content.replace(old_text, new_text, 1)
    print(f"updated content = {updated_content}")
    sandbox.write(file_path, updated_content)
    return f"Updated {file_path}"

@tool
@trace("tool.web_search")
def web_search(
    query: Annotated[
            str,
            "Specific technical query including library names, versions, and exact error messages (e.g., 'pydantic 2.6 root_validator to model_validator migration' or 'httpx 0.26 FastAPI TestClient TypeError'). Never pass placeholders or local project file names.",
        ],
) -> str:
    """Search external documentation and migration guides for third-party library APIs or dependency errors.
    
        Use this ONLY AFTER inspecting the local codebase (`search_code` / `read_files`) when an error is caused by an external package version mismatch or unfamiliar library syntax. Do NOT use this to search for local project files or standard Python syntax.
    """
    print("Used Web Search Tool",flush=True)

    search = TavilySearch(
            max_results=2,
            topic="general",
            # include_answer=False,
            # include_raw_content=False,
            # include_images=False,
            # include_image_descriptions=False,
            # search_depth="basic",
            # time_range="day",
            # include_domains=None,
            # exclude_domains=None,
            # country=None
            # include_favicon=False
            # include_usage=False
        )
    weber = str(search.invoke({"query": query}))
    print(weber,flush=True)

    return weber 

tools = [search_code, read_files, edit_files, web_search]
