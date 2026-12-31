from typing import Annotated,TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

class State(TypedDict):
    errors:str
    requirements_info:str
    folder_struct:str

    pytest_results:str
    pytest_exit_code:int

    max_retries:int

    messages: Annotated[list[BaseMessage],add_messages]
