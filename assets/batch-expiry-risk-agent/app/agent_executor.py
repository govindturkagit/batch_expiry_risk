import logging
import os

from a2a.server.agent_execution import AgentExecutor as A2AAgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import (
    InternalError,
    Part,
    TaskState,
    TextPart,
    UnsupportedOperationError,
)
from a2a.utils import new_agent_text_message, new_task
from a2a.utils.errors import ServerError

from agent import SampleAgent

# Joule-only: MCP tool loading is only available on the Joule/Kyma runtime.
# On CF (JOULE_RUNTIME is unset) this import is skipped entirely.
if os.environ.get("JOULE_RUNTIME"):
    from mcp_tools import get_mcp_tools, set_user_token_for_tools, reset_user_token_for_tools  # noqa: E402

logger = logging.getLogger(__name__)


class AgentExecutor(A2AAgentExecutor):
    def __init__(self):
        self.agent = SampleAgent()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        """Execute the agent and stream results back via A2A protocol."""
        query = context.get_user_input()
        task = context.current_task
        if not task:
            task = new_task(context.message)
            await event_queue.enqueue_event(task)

        # Extract user token from A2A ServerCallContext headers (Joule runtime only)
        user_token = None
        if hasattr(context, "call_context") and hasattr(context.call_context, "state"):
            headers = context.call_context.state.get("headers", {})
            auth_header = headers.get("authorization") or headers.get("Authorization")
            if auth_header and auth_header.startswith("Bearer "):
                user_token = auth_header[7:]
                logger.info("Extracted user token for tool calls")

        # Load MCP tools on Joule; on CF tools are injected differently (scan pipeline)
        tools = []
        is_joule = os.environ.get("JOULE_RUNTIME")
        is_local_testing = os.environ.get("IBD_TESTING") == "1"

        if is_joule:
            if not user_token and not is_local_testing:
                logger.warning("No user token available - running agent without tools")
            else:
                try:
                    tools = await get_mcp_tools(user_token=user_token)
                    if tools:
                        tool_names = [t.name for t in tools]
                        logger.info(
                            "Loaded %d MCP tool(s): %s", len(tools), tool_names
                        )
                    else:
                        logger.warning("No tools returned from Agent Gateway")
                except ValueError as e:
                    logger.error("Invalid user token: %s", e)
                except Exception as e:
                    logger.error("Failed to load tools from Agent Gateway: %s", e)

        updater = TaskUpdater(event_queue, task.id, task.context_id)
        token_ctx = None
        if is_joule and user_token and tools:
            token_ctx = set_user_token_for_tools(user_token)

        try:
            async for item in self.agent.stream(query, task.context_id, tools=tools):
                is_task_complete = item["is_task_complete"]
                require_user_input = item["require_user_input"]
                content = item["content"]

                if require_user_input:
                    await updater.update_status(
                        TaskState.input_required,
                        new_agent_text_message(content, task.context_id, task.id),
                        final=True,
                    )
                    break
                elif is_task_complete:
                    await updater.add_artifact(
                        [Part(root=TextPart(text=content))], name="agent_result"
                    )
                    await updater.complete()
                    break
                else:
                    await updater.update_status(
                        TaskState.working,
                        new_agent_text_message(content, task.context_id, task.id),
                    )
        except Exception as e:
            logger.exception("Agent execution error")
            raise ServerError(error=InternalError()) from e
        finally:
            if token_ctx is not None:
                reset_user_token_for_tools(token_ctx)

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise ServerError(error=UnsupportedOperationError())
