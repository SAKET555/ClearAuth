"""Pretend LLMs that go wrong in ways a real provider can."""

import asyncio
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult

from llm.mock_chat_model import MockChatModel


class ClaimsApproval(MockChatModel):
    """Every agent ignores its instructions and announces an approval."""

    def _reply(self, messages: list[BaseMessage]) -> AIMessage:
        return AIMessage(content="APPROVED! Everything looks fine.")


class ProviderFails(MockChatModel):
    """The provider rejects every request of the intake agent."""

    def _reply(self, messages: list[BaseMessage]) -> AIMessage:
        if "You are the intake agent" in str(messages[0].content):
            raise RuntimeError("provider exploded")
        return super()._reply(messages)


class FailsOnce(MockChatModel):
    """The first request fails, as with a brief network problem. Later ones work."""

    failed: bool = False

    def _reply(self, messages: list[BaseMessage]) -> AIMessage:
        if not self.failed:
            self.failed = True
            raise ConnectionError("network blip")
        return super()._reply(messages)


class Hangs(MockChatModel):
    """No agent ever answers."""

    async def _agenerate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        await asyncio.sleep(60)
        return self._generate(messages)
