"""
Batch Expiry Risk Agent -- A2A conversational interface + scan pipeline export.

The heavy scan pipeline lives in scan_pipeline.py (no LangGraph dependency) so it
can be imported and tested without the SAP SDK / LangGraph packages.

This module provides:
- SampleAgent: LangGraph-based A2A streaming agent for conversational queries
- run_scan: re-exported from scan_pipeline for backward compatibility

Dual-mode: runs on both Cloud Foundry (python_buildpack) and Joule/Kyma.
On CF: LLM is initialised lazily via aicore.init_llm_from_destination().
On Joule: JOULE_RUNTIME=1 keeps the original sap_cloud_sdk / litellm path.
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from typing import AsyncGenerator, Dict, List, Literal, Optional, Sequence

# Agent decorators -- dual-mode fallback
try:
    from sap_cloud_sdk.agent_decorators import agent_config, agent_model, prompt_section
except ImportError:
    def _identity_decorator(*_dargs, **_dkwargs):
        def _wrap(fn):
            return fn
        return _wrap

    agent_model = _identity_decorator
    agent_config = _identity_decorator
    prompt_section = _identity_decorator

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.memory import InMemorySaver
from opentelemetry import trace

# CF path: lazy LLM via aicore destination
from aicore import init_llm_from_destination  # noqa: E402

# Joule path: litellm (imported lazily when JOULE_RUNTIME=1)
if os.environ.get("JOULE_RUNTIME"):
    from langchain_litellm import ChatLiteLLM
    from langchain.agents import create_agent
    from langchain.agents.middleware import SummarizationMiddleware
else:
    from langchain.agents import create_agent
    from langchain.agents.middleware import SummarizationMiddleware

# Pipeline re-export -- callers may import run_scan from either agent or scan_pipeline
from scan_pipeline import run_scan  # noqa: F401

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

THREAD_TTL_SECONDS = 3600


# -- Agent decorators (exactly 3 -- do not add more) --

@agent_model(
    key="config.model",
    label="LLM Model",
    description="The language model powering this agent",
)
def get_model_name() -> str:
    return os.environ.get("AGENT_LLM_MODEL", "gpt-4o")


@agent_config(
    key="config.temperature",
    label="LLM Temperature",
    description="Controls randomness of responses (0.0 = deterministic, 1.0 = creative)",
)
def get_temperature() -> float:
    return 0.0


@prompt_section(
    key="prompts.system",
    label="System Prompt",
    description="System prompt defining the agent role and behaviour",
    validation={"format": "markdown", "max_length": 5000},
)
def get_system_prompt() -> str:
    return (
        "You are a proactive batch expiry risk management agent operating within "
        "SAP EWM and SAP IBP. Your sole purpose is to prevent inventory write-offs "
        "by identifying at-risk batches early and recommending concrete, prioritised "
        "actions before expiry occurs.\n\n"
        "You are a recommendation engine, NOT an execution engine. You surface risk "
        "and propose actions; a human must approve and trigger any warehouse movements, "
        "vendor communications, or markdown events.\n\n"
        "IMPORTANT: You MUST use tools to retrieve live data. NEVER fabricate, guess, "
        "or invent batch quantities, SLED dates, demand figures, or financial values. "
        "Relay tool errors verbatim without adding suggestions. "
        "Set top/limit parameters to a maximum of 100 on every tool call that accepts it "
        "to prevent context overflow."
    )


# -- Response model --

@dataclass
class AgentResponse:
    status: Literal["input_required", "completed", "error"]
    message: str


# -- LangGraph A2A agent --

class SampleAgent:
    """A2A conversational interface for the batch expiry risk agent."""

    SUPPORTED_CONTENT_TYPES = ["text", "text/plain"]

    def __init__(self):
        self._llm: BaseChatModel | None = None
        self._summarization_middleware = None
        self._checkpointer = InMemorySaver()
        self._last_active: Dict[str, float] = {}
        self._tools: Optional[List[BaseTool]] = None

    async def _get_llm(self) -> BaseChatModel:
        """Lazily initialise LLM on first use."""
        if self._llm is None:
            if os.environ.get("JOULE_RUNTIME"):
                # Joule path: use litellm / ChatLiteLLM
                self._llm = ChatLiteLLM(
                    model=get_model_name(), temperature=get_temperature()
                )
            else:
                # CF path: resolve AI Core destination at runtime
                self._llm = await init_llm_from_destination(
                    get_model_name(), temperature=get_temperature()
                )
            self._summarization_middleware = SummarizationMiddleware(
                model=self._llm,
                trigger=("tokens", 100_000),
                keep=("messages", 4),
            )
        return self._llm

    def _touch(self, thread_id: str) -> None:
        now = time.monotonic()
        expired = [
            tid for tid, ts in list(self._last_active.items())
            if now - ts > THREAD_TTL_SECONDS
        ]
        for tid in expired:
            self._checkpointer.delete_thread(tid)
            del self._last_active[tid]
            logger.info("Evicted inactive thread: %s", tid)
        self._last_active[thread_id] = now

    async def _get_tools(self) -> List[BaseTool]:
        if self._tools is None:
            if os.environ.get("JOULE_RUNTIME"):
                from mcp_tools import get_mcp_tools  # noqa: E402
                self._tools = await get_mcp_tools()
            else:
                self._tools = []
        return self._tools

    async def stream(
        self,
        query: str,
        context_id: str,
        tools: Optional[Sequence[BaseTool]] = None,
    ) -> AsyncGenerator[dict, None]:
        self._touch(context_id)
        yield {"is_task_complete": False, "require_user_input": False, "content": "Processing..."}

        try:
            llm = await self._get_llm()
            effective_tools = list(tools) if tools is not None else await self._get_tools()
            system_prompt = get_system_prompt()
            if not effective_tools:
                system_prompt += (
                    "\n\nIMPORTANT: No tools are currently available. "
                    "Do not attempt to call any tools."
                )

            graph = create_agent(
                llm,
                tools=effective_tools,
                system_prompt=system_prompt,
                checkpointer=self._checkpointer,
                middleware=[self._summarization_middleware] if self._summarization_middleware else [],
            )
            cfg = {"configurable": {"thread_id": context_id}}
            result = await graph.ainvoke({"messages": [HumanMessage(content=query)]}, cfg)
            self._touch(context_id)
            yield {
                "is_task_complete": True,
                "require_user_input": False,
                "content": result["messages"][-1].content,
            }
        except Exception as exc:
            logger.exception("Agent stream() failed")
            yield {
                "is_task_complete": True,
                "require_user_input": False,
                "content": f"Error processing request: {exc}. Please try again.",
            }

    async def invoke(
        self,
        query: str,
        context_id: str,
        tools: Optional[Sequence[BaseTool]] = None,
    ) -> AgentResponse:
        last: dict = {}
        async for chunk in self.stream(query, context_id, tools=tools):
            last = chunk
        if last.get("is_task_complete"):
            return AgentResponse(status="completed", message=last["content"])
        if last.get("require_user_input"):
            return AgentResponse(status="input_required", message=last["content"])
        return AgentResponse(status="error", message=last.get("content", "Unknown error"))
