"""A pretend workflow: three slow steps and a question. Milestone M3 replaces it with real steps.

It exists to get the hard part right first: slow work that reports progress, survives crashes
and can wait for a person.
"""

import asyncio
import operator
from typing import Annotated, Any, TypedDict
from uuid import UUID

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

STEPS = ("read_note", "find_trials", "ask_question", "write_report")

QUESTIONS = [
    {
        "id": "heart_failure",
        "text": "The note doesn't mention heart failure. Has the patient ever had it?",
        "options": ["Yes", "No", "Not sure"],
    }
]


class RunState(TypedDict, total=False):
    # operator.add means "append to the list" rather than "replace it".
    steps_done: Annotated[list[str], operator.add]
    answers: dict[str, str]


RunGraph = CompiledStateGraph[RunState, None, RunState, RunState]


def _add_pretend_step(graph: StateGraph[RunState], name: str, seconds: float) -> None:
    async def step(state: RunState) -> RunState:
        get_stream_writer()({"step_started": name})
        await asyncio.sleep(seconds)
        return {"steps_done": [name]}

    graph.add_node(name, step)


async def _ask_question(state: RunState) -> RunState:
    # This function runs again from the top once there is an answer, and then interrupt()
    # returns it. So nothing that must happen only once may come before interrupt().
    get_stream_writer()({"step_started": "ask_question"})
    answers: dict[str, Any] = interrupt(QUESTIONS)
    return {"steps_done": ["ask_question"], "answers": answers}


def build_graph(checkpointer: BaseCheckpointSaver[str], step_seconds: float = 3) -> RunGraph:
    graph = StateGraph(RunState)
    for name in STEPS:
        if name == "ask_question":
            graph.add_node(name, _ask_question)
        else:
            _add_pretend_step(graph, name, step_seconds)
    for before, after in zip((START, *STEPS), (*STEPS, END), strict=True):
        graph.add_edge(before, after)
    return graph.compile(checkpointer=checkpointer)


def run_config(run_id: UUID) -> RunnableConfig:
    return {"configurable": {"thread_id": str(run_id)}}
