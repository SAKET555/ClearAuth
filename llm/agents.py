"""The two LLM agents, called directly: instructions from a file, the request as tagged text.

This is the only module that talks to an LLM. The pipeline sees it as an `AgentCaller`, a function from
(agent name, arguments) to reply text, and treats every reply as untrusted. Nothing here decides anything.
"""

import asyncio
import os
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

PROMPTS = Path(__file__).parent / "prompts"
AGENT_TIME_LIMIT_SECONDS = 60
DEFAULT_PROVIDER = "gemini"
DEFAULT_MODEL = "gemini-3.5-flash-lite"


def configured_model() -> tuple[str, str]:
    """The provider and model chosen in the environment, e.g. ("ollama", "llama3.2")."""
    return (
        os.environ.get("CLEARAUTH_LLM", DEFAULT_PROVIDER),
        os.environ.get("CLEARAUTH_LLM_MODEL", DEFAULT_MODEL),
    )


def chat_model(provider: str, model: str) -> BaseChatModel:
    """Build a chat model. Imports happen here, so only the chosen provider needs to be installed.

    A new one is built for every case: provider clients can be tied to the event loop that first used them.
    """
    match provider:
        case "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI

            return ChatGoogleGenerativeAI(model=model)
        case "ollama":
            from langchain_ollama import ChatOllama

            return ChatOllama(model=model)
        case "mock":
            from llm.mock_chat_model import MockChatModel

            return MockChatModel()
    raise ValueError(f"unknown LLM provider '{provider}': use gemini, ollama or mock")


@cache
def instructions(agent: str) -> str:
    """The agent's system prompt. An unknown agent has no file, so the case goes to PEND."""
    return (PROMPTS / f"{agent}.md").read_text(encoding="utf-8")


def format_request(args: dict[str, str]) -> str:
    """Put each argument in its own tags, so the agent can tell the field list from the note."""
    return "\n\n".join(f"<{name}>\n{value}\n</{name}>" for name, value in args.items())


@dataclass
class Agents:
    """Calls the agents with one chat model, each call within its own time limit, and adds up the tokens."""

    chat: BaseChatModel
    time_limit_seconds: float = AGENT_TIME_LIMIT_SECONDS
    input_tokens: int = 0
    output_tokens: int = 0

    async def __call__(self, agent: str, args: dict[str, str], /) -> str:
        messages = [SystemMessage(instructions(agent)), HumanMessage(format_request(args))]
        # A slow provider raises TimeoutError here. The pipeline treats that like any other failure.
        reply = await asyncio.wait_for(self.chat.ainvoke(messages), self.time_limit_seconds)
        if reply.usage_metadata:
            self.input_tokens += reply.usage_metadata["input_tokens"]
            self.output_tokens += reply.usage_metadata["output_tokens"]
        return str(reply.text)
