"""A pretend workflow with three slow steps. The real steps replace these in milestone M3.

It exists to get the hard part right first: slow work that reports progress and survives crashes.
"""

import asyncio
import operator
from typing import Annotated, TypedDict
from uuid import UUID

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

STEPS = ("read_note", "find_trials", "write_report")


class RunState(TypedDict):
    # operator.add means "append to the list" rather than "replace it".
    steps_done: Annotated[list[str], operator.add]


RunGraph = CompiledStateGraph[RunState, None, RunState, RunState]


def _add_pretend_step(graph: StateGraph[RunState], name: str, seconds: float) -> None:
    async def step(state: RunState) -> RunState:
        get_stream_writer()({"step_started": name})
        await asyncio.sleep(seconds)
        return {"steps_done": [name]}

    graph.add_node(name, step)


def build_graph(checkpointer: BaseCheckpointSaver[str], step_seconds: float = 3) -> RunGraph:
    graph = StateGraph(RunState)
    for name in STEPS:
        _add_pretend_step(graph, name, step_seconds)
    for before, after in zip((START, *STEPS), (*STEPS, END), strict=True):
        graph.add_edge(before, after)
    return graph.compile(checkpointer=checkpointer)


def run_config(run_id: UUID) -> RunnableConfig:
    return {"configurable": {"thread_id": str(run_id)}}
