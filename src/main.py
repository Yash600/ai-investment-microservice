import os
import json
from dotenv import load_dotenv
from fastapi import FastAPI
from sse_starlette.sse import EventSourceResponse
from openai import OpenAI
from pydantic import BaseModel
from typing import Any

from src.safety.guard import check
from src.classifier.intent import classify
from src.router.router import route
from src.memory.session import add_turn, get_history, cleanup_expired

load_dotenv()

app = FastAPI(title="Valura AI Microservice")

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


# ---------------------------------------------------------------------------
# Request schema
# ---------------------------------------------------------------------------

class QueryRequest(BaseModel):
    session_id: str
    query: str
    user: dict[str, Any]


# ---------------------------------------------------------------------------
# Main endpoint
# ---------------------------------------------------------------------------

@app.post("/query")
async def query_endpoint(request: QueryRequest):
    """
    Main pipeline endpoint.
    Accepts a user query + user profile, runs the full pipeline,
    streams the response back via SSE.
    """

    async def event_stream():
        try:
            # Step 1: cleanup expired sessions
            cleanup_expired()

            # Step 2: save user turn to memory
            add_turn(request.session_id, "user", request.query)

            # Step 3: safety check
            verdict = check(request.query)
            if verdict.blocked:
                yield {
                    "event": "delta",
                    "data": json.dumps({
                        "type": "safety_block",
                        "category": verdict.category,
                        "message": verdict.message,
                    })
                }
                yield {"event": "done", "data": "[DONE]"}
                return

            # Step 4: classify intent
            classification = classify(
                query=request.query,
                session_id=request.session_id,
                llm=client,
            )

            # Step 5: stream classification metadata first
            yield {
                "event": "delta",
                "data": json.dumps({
                    "type": "classification",
                    "intent": classification.intent,
                    "agent": classification.agent,
                    "entities": classification.entities,
                    "safety_verdict": classification.safety_verdict,
                })
            }

            # Step 6: route to agent and get response
            response = route(
                classification=classification,
                user=request.user,
                query=request.query,
            )

            # Step 7: stream agent response
            yield {
                "event": "delta",
                "data": json.dumps({
                    "type": "agent_response",
                    "agent": classification.agent,
                    "response": response,
                })
            }

            # Step 8: save assistant turn to memory
            add_turn(
                request.session_id,
                "assistant",
                json.dumps(response),
            )

            # Step 9: done
            yield {"event": "done", "data": "[DONE]"}

        except Exception as e:
            # Never expose stack traces — return structured error event
            yield {
                "event": "error",
                "data": json.dumps({
                    "type": "error",
                    "message": "An internal error occurred. Please try again.",
                })
            }
            yield {"event": "done", "data": "[DONE]"}

    return EventSourceResponse(event_stream())


# ---------------------------------------------------------------------------
# Health check endpoint
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {"status": "ok"}