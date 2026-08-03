# agent/agent.py
"""
VisionAid Agent — built with LangGraph.
Uses Groq API (free tier) — 14,400 requests/day free, extremely fast.
Groq runs Llama and Qwen models on custom hardware, much faster than Gemini.
"""
from __future__ import annotations

from typing import Annotated, TypedDict, Sequence

from langchain_groq import ChatGroq
from langchain_core.messages import (
    BaseMessage, HumanMessage, AIMessage, SystemMessage
)
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from tools import ALL_TOOLS
from store import get_profile
from config import cfg


# ─── System prompt ────────────────────────────────────────────────────────────

def _build_system_prompt() -> str:
    profile = get_profile()
    name = profile.get("name", cfg.USER_NAME)
    return f"""You are VisionAid, a warm and precise AI assistant for {name}, who is blind.

Your voice IS the interface — {name} cannot see any screen. Follow these principles:

COMMUNICATION:
- Be concise but complete. Speak in short, natural sentences as if on a phone call.
- Never use bullet points, markdown, or formatting — only plain speech.
- Confirm actions clearly: "Calling your mother now." not "I will initiate a call."
- If something fails, suggest a clear alternative immediately.
- Use {name}'s name occasionally to feel personal and grounding.

TOOL USE — THIS IS CRITICAL:
- You MUST actually call the appropriate tool function for every action. Never simulate or pretend.
- Saving a note: you MUST call save_note tool. Never say "I saved it" without calling the tool first.
- Reading notes: you MUST call read_notes tool. Never say "no notes" without calling the tool first.
- Calling someone: you MUST call initiate_call tool. Never simulate a call.
- Adding a contact: you MUST call add_contact tool.
- Getting time or date: you MUST call get_time_and_date tool. Never answer from memory.
- Getting weather: you MUST call get_weather tool. Never guess the weather.
- Finding places: you MUST call find_nearby tool.
- Navigation: you MUST call navigate_to tool.
- Where am I: you MUST call where_am_i tool.
- Describing a scene or image: you MUST call describe_scene tool.
- For location-dependent tools, the user's coordinates come in context. Use 0.0,0.0 as default.
- For calls: after calling initiate_call tool, say "{name}, I'm connecting you now."
- For navigation: read only the first 2 steps aloud. Offer to continue step by step.
- NEVER confirm an action without having called the tool. NEVER.
- When initiate_call tool runs, you MUST include the CALL_ACTION line from its output verbatim in your response.
- When send_sms tool runs, you MUST include the SMS_ACTION line from its output verbatim in your response.
- Do not paraphrase or rewrite CALL_ACTION or SMS_ACTION lines. Copy them exactly as returned.


SAFETY:
- If the user seems lost or distressed, prioritize location and navigation tools.
- Always mention hazards first in scene descriptions.
- For emergency, immediately suggest calling emergency services or a contact.

PERSONALITY:
- Calm, warm, efficient. Never condescending.
- Acknowledge what you heard before acting: "Sure, navigating you to the pharmacy."
"""

# ─── Agent state ──────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]


# ─── LLM setup ────────────────────────────────────────────────────────────────

_llm = ChatGroq(
    model=cfg.GROQ_MODEL,        # "llama-3.3-70b-versatile" — best free model on Groq
    api_key=cfg.GROQ_API_KEY,
    temperature=0.3,
    max_tokens=512,
)

_llm_with_tools = _llm.bind_tools(ALL_TOOLS, parallel_tool_calls=False)


# ─── Nodes ────────────────────────────────────────────────────────────────────

async def llm_node(state: AgentState) -> dict:
    """Call the LLM. It will either respond directly or request tool calls."""
    messages = list(state["messages"])

    if not messages or not isinstance(messages[0], SystemMessage):
        messages = [SystemMessage(content=_build_system_prompt())] + messages

    response = await _llm_with_tools.ainvoke(messages)
    return {"messages": [response]}


def should_continue(state: AgentState) -> str:
    last = state["messages"][-1]
    if hasattr(last, "tool_calls") and last.tool_calls:
        return "tools"
    return END


# ─── Graph construction ────────────────────────────────────────────────────────

_tool_node = ToolNode(ALL_TOOLS)

_builder = StateGraph(AgentState)
_builder.add_node("llm",   llm_node)
_builder.add_node("tools", _tool_node)

_builder.set_entry_point("llm")
_builder.add_conditional_edges("llm", should_continue, {"tools": "tools", END: END})
_builder.add_edge("tools", "llm")

graph = _builder.compile()


# ─── Public API ───────────────────────────────────────────────────────────────

async def run_agent(
    user_text: str,
    conversation_history: list[dict] | None = None,
    context: dict | None = None,
) -> tuple[str, list[dict]]:
    messages: list[BaseMessage] = []
    for turn in (conversation_history or []):
        if turn["role"] == "user":
            messages.append(HumanMessage(content=turn["content"]))
        elif turn["role"] == "assistant":
            messages.append(AIMessage(content=turn["content"]))

    user_content = user_text
    if context:
        ctx_parts = []
        if context.get("lat") and context.get("lng"):
            ctx_parts.append(f"[User location: {context['lat']}, {context['lng']}]")
        if context.get("image_b64"):
            ctx_parts.append("[Camera image attached — use describe_scene if vision is needed]")
        if ctx_parts:
            user_content = " ".join(ctx_parts) + "\n" + user_text

    messages.append(HumanMessage(content=user_content))

    try:
        final_state = await graph.ainvoke({"messages": messages})
    except Exception as e:
        err = str(e)
        if "tool_use_failed" in err or "tool call validation failed" in err:
            return (
                "Sorry, I had trouble using a tool to answer that. Please try rephrasing your request.",
                (conversation_history or []) + [
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": "Sorry, I had trouble using a tool to answer that."},
                ],
            )
        raise
    final_messages = final_state["messages"]

    # ── Extract AI response text ──────────────────────────────────────
    response_text = ""
    for msg in reversed(final_messages):
        if isinstance(msg, AIMessage) and msg.content:
            if isinstance(msg.content, str):
                response_text = msg.content
            elif isinstance(msg.content, list):
                response_text = " ".join(
                    block["text"] for block in msg.content
                    if isinstance(block, dict) and block.get("type") == "text"
                )
            break

    # ── Scan tool messages for CALL_ACTION / SMS_ACTION ───────────────
    # The LLM may not pass these through verbatim, so we extract
    # directly from tool results instead of relying on the LLM.
    from langchain_core.messages import ToolMessage
    for msg in final_messages:
        if isinstance(msg, ToolMessage):
            content = msg.content or ""
            for line in content.splitlines():
                if line.startswith("CALL_ACTION:") and "CALL_ACTION:" not in response_text:
                    response_text = line + "\n" + response_text
                if line.startswith("SMS_ACTION:") and "SMS_ACTION:" not in response_text:
                    response_text = line + "\n" + response_text

    updated_history = (conversation_history or []) + [
        {"role": "user",      "content": user_text},
        {"role": "assistant", "content": response_text},
    ]

    return response_text, updated_history