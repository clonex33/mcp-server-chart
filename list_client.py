
#!/usr/bin/env python3
import asyncio
import os
import re
import json

from mcp_connector import MCPConnector
from openai import AzureOpenAI
from azure.identity import DefaultAzureCredential, get_bearer_token_provider

# ─── Hardcoded subscription ID ────────────────────────────────────────────────
DEFAULT_SUBSCRIPTION_ID = "xxxxxxxxx"

# ─── System prompt with examples and summary instruction ───────────────────────
SYSTEM_PROMPT = {
    "role": "system",
    "content": (
        "You are an intelligent assistant for Azure management."
        " Use the available tools to fetch data."
        " If the user asks for 'name only' or 'just the names', return a simple list of names."
        " Otherwise, summarize the returned JSON in a concise, human-readable format."
    )
}

# ─── Define tools requiring only subscription ─────────────────────────────────
TOOL_SCHEMAS = [
    {"type": "function", "function": {"name": "list_subscriptions", "description": "List all subscriptions.", "parameters": {"type":"object","properties":{},"required":[]}}},
    {"type": "function", "function": {"name": "list_resource_groups", "description": "List all resource groups.", "parameters": {"type":"object","properties":{},"required":[]}}},
    {"type": "function", "function": {"name": "list_storage_accounts", "description": "List all storage accounts.", "parameters": {"type":"object","properties":{},"required":[]}}},
    {"type": "function", "function": {"name": "list_cosmos_accounts", "description": "List all Cosmos DB accounts.", "parameters": {"type":"object","properties":{},"required":[]}}},
    {"type": "function", "function": {"name": "list_search_services", "description": "List all Search services.", "parameters": {"type":"object","properties":{},"required":[]}}},
]

# ─── Map function to MCP CLI commands ─────────────────────────────────────────
TOOL_NAME_MAP = {
    "list_subscriptions":    "azmcp-subscription-list",
    "list_resource_groups":  "azmcp-group-list",
    "list_storage_accounts": "azmcp-storage-account-list",
    "list_cosmos_accounts":  "azmcp-cosmos-account-list",
    "list_search_services":  "azmcp-search-service-list",
}

# ─── Create Azure OpenAI client ──────────────────────────────────────────────
def create_openai_client():
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    model    = os.getenv("AZURE_OPENAI_MODEL", "gpt-4o")
    tp = get_bearer_token_provider(
        DefaultAzureCredential(),
        "https://cognitiveservices.azure.com/.default"
    )
    return AzureOpenAI(
        azure_endpoint=endpoint,
        api_version="2024-04-01-preview",
        azure_ad_token_provider=tp
    ), model

# ─── Call MCP tool and parse JSON ────────────────────────────────────────────
async def call_tool(mcp: MCPConnector, func: str) -> dict:
    args = {"subscription": DEFAULT_SUBSCRIPTION_ID}
    events = await mcp.call_tool(TOOL_NAME_MAP[func], args)
    for evt in events:
        if hasattr(evt, "text"):
            try:
                return json.loads(evt.text or "{}")
            except json.JSONDecodeError:
                return {"error": "Invalid JSON from tool"}
    return {"error": "No output from tool"}

# ─── Extract name-only intent ─────────────────────────────────────────────────
def wants_names_only(text: str) -> bool:
    return bool(re.search(r"\b(name only|just the names|names only)\b", text, re.IGNORECASE))

# ─── Extract list field based on function ────────────────────────────────────
def extract_names(func: str, data: dict) -> list:
    if func == "list_subscriptions":
        return [item.get("displayName") or item.get("subscriptionId") for item in data.get("value", [])]
    if func == "list_resource_groups":
        return [item.get("name") for item in data.get("value", [])]
    if func == "list_storage_accounts":
        return [item.get("name") for item in data.get("value", [])]
    if func == "list_cosmos_accounts":
        return [item.get("name") for item in data.get("value", [])]
    if func == "list_search_services":
        return [item.get("name") for item in data.get("value", [])]
    return []

# ─── Main chat loop ──────────────────────────────────────────────────────────
async def chat_loop():
    mcp = MCPConnector()
    await mcp.start()
    llm, model = create_openai_client()

    print("Azure Subscription-Scoped Tools Chat. Type 'exit' to quit.\n")
    try:
        while True:
            user_q = input("You: ").strip()
            if user_q.lower() in ("exit", "quit"):
                break

            # Build messages with system prompt
            messages = [SYSTEM_PROMPT, {"role": "user", "content": user_q}]
            resp = llm.chat.completions.create(
                model=model,
                messages=messages,
                tools=TOOL_SCHEMAS
            )
            msg = resp.choices[0].message

            if msg.tool_calls:
                call = msg.tool_calls[0]
                func_name = call.function.name

                # Invoke tool
                data = await call_tool(mcp, func_name)

                if wants_names_only(user_q):
                    names = extract_names(func_name, data)
                    print("Assistant: Names:\n" + "\n".join(f"- {n}" for n in names) + "\n")
                else:
                    # Summarize full JSON
                    summary = llm.chat.completions.create(
                        model=model,
                        messages=[
                            SYSTEM_PROMPT,
                            {"role": "user", "content": user_q},
                            {"role": "assistant", "tool_calls": [call]},
                            {"role": "tool", "name": func_name, "tool_call_id": call.id, "content": json.dumps(data)}
                        ]
                    )
                    print(f"Assistant: {summary.choices[0].message.content}\n")
            else:
                print(f"Assistant: {msg.content}\n")
    finally:
        await mcp.stop()

if __name__ == "__main__":
    asyncio.run(chat_loop())

