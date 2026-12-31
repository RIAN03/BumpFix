from src.state import State
from langgraph.graph import StateGraph,START, END

from src.agent.nodes import init_node,ops_agent_node,ops_node,route_after_agent,router_pytest
from src.agent.tools import tools
from src.state import State

from langgraph.prebuilt import ToolNode

def agent_graph():

    builder = StateGraph(State)

    builder.add_node("init", init_node)
    builder.add_node("ops", ops_node)
    builder.add_node("ops_agent_node", ops_agent_node)
    builder.add_node("tools", ToolNode(tools))


    builder.add_edge(START, "init")
    builder.add_edge("init","ops")
    builder.add_conditional_edges(
        "ops",
        router_pytest,
        {
            "end": END,
            "retry":"ops_agent_node"
        }
    )
    builder.add_conditional_edges(
        "ops_agent_node",
        route_after_agent,
        {"tools": "tools", "ops": "ops"},
    )
    builder.add_edge("tools", "ops_agent_node")

    return builder

