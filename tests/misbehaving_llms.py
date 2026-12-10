"""Pretend LLMs that go wrong in ways seen in, or possible with, the real framework."""

import asyncio
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatResult

from llm.mock_chat_model import MockChatModel


class SkipsTheTool(MockChatModel):
    """The front-man answers by itself and claims an approval."""

    def _reply(self, messages: list[BaseMessage]) -> AIMessage:
        return AIMessage(content="APPROVED! No tool needed.")


class CallsTheToolTwice(MockChatModel):
    """The front-man asks for the same tool twice in one turn."""

    def _reply(self, messages: list[BaseMessage]) -> AIMessage:
        reply = super()._reply(messages)
        if not reply.tool_calls:
            return reply
        return AIMessage(content="", tool_calls=[*reply.tool_calls, {**reply.tool_calls[0], "id": "call-2"}])


class ProviderFails(MockChatModel):
    """The provider rejects every request of the intake agent."""

    def _reply(self, messages: list[BaseMessage]) -> AIMessage:
        if "You are the intake agent" in str(messages[0].content):
            raise RuntimeError("provider exploded")
        return super()._reply(messages)


class Hangs(MockChatModel):
    """No agent ever answers."""

    async def _agenerate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        if not isinstance(messages[-1], ToolMessage):
            await asyncio.sleep(60)
        return self._generate(messages)
