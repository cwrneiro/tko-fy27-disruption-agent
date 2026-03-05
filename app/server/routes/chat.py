"""Chat route with function calling for AI maintenance assistant."""

import json
from fastapi import APIRouter
from pydantic import BaseModel
from server.db import db
from server.llm import call_llm, ResponseMessage
from server.uc import search_vector_index
from server.config import FOUNDATION_MODEL

router = APIRouter(prefix="/api", tags=["chat"])

SYSTEM_PROMPT = """You are the Maintenance Control Tower AI Assistant for a factory floor with 5 production lines and 50 machines. You help maintenance engineers monitor equipment health, diagnose issues, and plan repairs.

You have access to the following tools:
- get_machine_status: Get real-time status of a specific machine
- get_health_scores: Get health scores, optionally filtered by production line
- get_alerts: Get active alerts, optionally filtered by severity or zone
- search_parts: Search the knowledge base for parts, procedures, or technical documentation
- generate_recovery_plan: Generate a recovery plan for a machine with specific symptoms

Always be specific with data. Reference machine IDs, health scores, and specific readings when available. Format your responses clearly with headers and bullet points when appropriate.

Production Lines:
- PL-001: Assembly Line Alpha (Zone A) - Automotive Parts
- PL-002: Precision CNC Bay (Zone B) - Aerospace Components
- PL-003: Welding & Fabrication (Zone C) - Steel Structures
- PL-004: Packaging & QC (Zone D) - Consumer Goods
- PL-005: Electronics Assembly (Zone E) - Circuit Boards"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_machine_status",
            "description": "Get the current status and sensor readings for a specific machine by its machine_id (e.g., M-001)",
            "parameters": {
                "type": "object",
                "properties": {
                    "machine_id": {
                        "type": "string",
                        "description": "The machine identifier, e.g. M-001"
                    }
                },
                "required": ["machine_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_health_scores",
            "description": "Get health scores for machines, optionally filtered by production line (e.g., PL-001)",
            "parameters": {
                "type": "object",
                "properties": {
                    "production_line": {
                        "type": "string",
                        "description": "Optional production line filter, e.g. PL-001"
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_alerts",
            "description": "Get active alerts, optionally filtered by severity (CRITICAL, HIGH, MEDIUM, LOW) or zone (Zone A through Zone E)",
            "parameters": {
                "type": "object",
                "properties": {
                    "severity": {
                        "type": "string",
                        "description": "Filter by severity level"
                    },
                    "zone": {
                        "type": "string",
                        "description": "Filter by zone, e.g. Zone A"
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_parts",
            "description": "Search the knowledge base for parts information, maintenance procedures, or technical documentation",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query for parts or procedures"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "generate_recovery_plan",
            "description": "Generate a detailed recovery plan for a machine experiencing issues",
            "parameters": {
                "type": "object",
                "properties": {
                    "machine_id": {
                        "type": "string",
                        "description": "The machine identifier"
                    },
                    "symptoms": {
                        "type": "string",
                        "description": "Description of the symptoms or issues observed"
                    }
                },
                "required": ["machine_id", "symptoms"]
            }
        }
    }
]


async def execute_tool(name: str, args: dict) -> str:
    """Execute a tool function and return JSON result."""
    try:
        if name == "get_machine_status":
            machine_id = args["machine_id"]
            row = await db.fetchrow("""
                SELECT machine_id, machine_type, production_line, zone, criticality,
                       status, last_vibration, last_temperature, last_pressure, last_rpm,
                       last_reading_at, health_score, updated_at
                FROM asset_state WHERE machine_id = $1
            """, machine_id)
            if not row:
                return json.dumps({"error": f"Machine {machine_id} not found"})
            # Convert datetime fields to strings
            for k, v in row.items():
                if hasattr(v, 'isoformat'):
                    row[k] = v.isoformat()
            return json.dumps(row)

        elif name == "get_health_scores":
            pl = args.get("production_line")
            if pl:
                rows = await db.fetch("""
                    SELECT hs.machine_id, hs.score, hs.health_category, hs.risk_factors,
                           a.machine_type, a.production_line, a.zone, a.status
                    FROM health_scores hs
                    JOIN asset_state a ON hs.machine_id = a.machine_id
                    WHERE a.production_line = $1
                    ORDER BY hs.score ASC
                    LIMIT 20
                """, pl)
            else:
                rows = await db.fetch("""
                    SELECT hs.machine_id, hs.score, hs.health_category, hs.risk_factors,
                           a.machine_type, a.production_line, a.zone, a.status
                    FROM health_scores hs
                    JOIN asset_state a ON hs.machine_id = a.machine_id
                    ORDER BY hs.score ASC
                    LIMIT 20
                """)
            for r in rows:
                for k, v in r.items():
                    if hasattr(v, 'isoformat'):
                        r[k] = v.isoformat()
            return json.dumps(rows)

        elif name == "get_alerts":
            severity = args.get("severity")
            zone = args.get("zone")
            conditions = ["NOT acknowledged"]
            params = []
            idx = 1
            if severity:
                conditions.append(f"severity = ${idx}")
                params.append(severity)
                idx += 1
            if zone:
                conditions.append(f"zone = ${idx}")
                params.append(zone)
                idx += 1
            where = " AND ".join(conditions)
            rows = await db.fetch(f"""
                SELECT id, machine_id, severity, source, message, zone, created_at
                FROM alerts WHERE {where}
                ORDER BY created_at DESC LIMIT 20
            """, *params)
            for r in rows:
                for k, v in r.items():
                    if hasattr(v, 'isoformat'):
                        r[k] = v.isoformat()
            return json.dumps(rows)

        elif name == "search_parts":
            query = args["query"]
            results = await search_vector_index(query, num_results=5)
            if not results:
                return json.dumps({"message": "No results found in knowledge base", "query": query})
            return json.dumps(results)

        elif name == "generate_recovery_plan":
            machine_id = args["machine_id"]
            symptoms = args["symptoms"]

            # Get machine data
            machine = await db.fetchrow("""
                SELECT * FROM asset_state WHERE machine_id = $1
            """, machine_id)

            # Get recent alerts
            alerts = await db.fetch("""
                SELECT severity, message, source FROM alerts
                WHERE machine_id = $1 ORDER BY created_at DESC LIMIT 5
            """, machine_id)

            # Search knowledge base
            kb_results = await search_vector_index(
                f"{symptoms} {machine.get('machine_type', '') if machine else ''} repair maintenance",
                num_results=3
            )

            context = {
                "machine": {k: (v.isoformat() if hasattr(v, 'isoformat') else v) for k, v in machine.items()} if machine else None,
                "recent_alerts": [{k: (v.isoformat() if hasattr(v, 'isoformat') else v) for k, v in a.items()} for a in alerts],
                "knowledge_base": kb_results,
                "symptoms": symptoms,
            }
            return json.dumps(context)

        else:
            return json.dumps({"error": f"Unknown tool: {name}"})

    except Exception as e:
        return json.dumps({"error": str(e)})


class ChatRequest(BaseModel):
    message: str
    history: list[dict] = []


@router.post("/chat")
async def chat(request: ChatRequest):
    """Chat with AI assistant using function calling."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    # Add conversation history
    for msg in request.history[-20:]:  # Keep last 20 messages
        messages.append({
            "role": msg.get("role", "user"),
            "content": msg.get("content", ""),
        })

    # Add current user message
    messages.append({"role": "user", "content": request.message})

    # First LLM call - may produce tool calls
    response = await call_llm(messages, tools=TOOLS, temperature=0.3)

    # Handle tool calls in a loop (max 5 iterations to prevent infinite loops)
    iterations = 0
    while response.tool_calls and iterations < 5:
        iterations += 1

        # Add assistant message with tool calls to conversation
        assistant_msg = {"role": "assistant", "content": response.content or ""}
        assistant_msg["tool_calls"] = []
        for tc in response.tool_calls:
            assistant_msg["tool_calls"].append({
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments if isinstance(tc.function.arguments, str) else json.dumps(tc.function.arguments),
                }
            })
        messages.append(assistant_msg)

        # Execute each tool call
        for tc in response.tool_calls:
            try:
                args = tc.function.parsed_arguments()
            except json.JSONDecodeError:
                args = {}

            result = await execute_tool(tc.function.name, args)
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })

        # Call LLM again with tool results
        response = await call_llm(messages, tools=TOOLS, temperature=0.3)

    return {
        "response": response.content or "I apologize, I was unable to generate a response.",
        "tool_calls_made": iterations,
    }
