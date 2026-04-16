import logging
import sys
from fastapi import FastAPI
from pydantic import BaseModel, Field
from app.agents.job_agent import run_agent
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Nigerian Job Intelligence Agent",
    description="AI-powered Nigerian job market assistant backed by live Jobberman data.",
    version="1.0.0",
)

conversation_store: dict = {}  # in production this would be Redis or a database


class ChatRequest(BaseModel):
    """
    Request schema for the chat endpoint.

    Parameters:
        message (str): The user's message to the agent
        session_id (str): Unique session identifier for conversation continuity.
                          Use the same session_id to maintain context across turns.
    """

    message: str = Field(...)
    session_id: str = Field(default="default_session")


class ChatResponse(BaseModel):
    """
    Response schema for the chat endpoint.

    Parameters:
        response (str): The agent's reply
        session_id (str): Echo of the session ID for client tracking
    """

    response: str
    session_id: str


@app.post("/chat", response_model=ChatResponse, tags=["Agent"])
async def chat(request: ChatRequest) -> ChatResponse:
    """
    Main agent endpoint. Accepts a user message and returns an AI response.
    Maintains conversation history per session_id so context is preserved
    across multiple turns in the same conversation.

    Parameters:
        request (ChatRequest): Message and session ID

    Returns:
        ChatResponse: Agent's response with session ID
    """
    logger.info(
        f"Received message for session '{request.session_id}': {request.message}"
    )

    # initialize history for new sessions
    if request.session_id not in conversation_store:
        conversation_store[request.session_id] = []

    history = conversation_store[request.session_id]

    try:
        agent_reply = run_agent(request.message, history)

        logger.info(f"Agent reply generated for session '{request.session_id}'.")
        return ChatResponse(response=agent_reply, session_id=request.session_id)

    except Exception as e:
        logger.error(f"Agent execution failed: {str(e)}")
        return ChatResponse(
            response="I encountered an internal error while checking the job database. Please try again.",
            session_id=request.session_id,
        )


@app.delete("/chat/{session_id}", tags=["Agent"])
async def reset_conversation(session_id: str) -> dict:
    """
    Clears conversation history for a session.
    Call this to start a fresh conversation.

    Parameters:
        session_id (str): The session to clear

    Returns:
        dict: Confirmation message
    """
    if session_id in conversation_store:
        del conversation_store[session_id]
        logger.info(f"Cleared conversation history for session '{session_id}'.")
        return {"message": f"Session {session_id} cleared successfully."}

    return {"message": f"Session {session_id} not found. Nothing to clear."}


@app.get("/health", tags=["System"])
async def health_check():
    """Simple health check for deployment monitoring."""
    return {"status": "online", "service": "Nigerian Job Intelligence Agent"}
