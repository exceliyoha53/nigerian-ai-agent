import logging
from dotenv import load_dotenv
import google.generativeai as genai
import os
import time
from google.api_core.exceptions import ResourceExhausted

from app.tools.job_tools import (
    search_jobs,
    get_latest_jobs,
    get_jobs_by_keyword,
    get_vault_stats,
    TOOL_DECLARATIONS,
)

load_dotenv()

logger = logging.getLogger(__name__)

genai.configure(api_key=os.getenv("GOOGLE_API_KEY"))

# map tool nmes to actual functions
TOOL_FUNCTIONS = {
    "search_jobs": search_jobs,
    "get_latest_jobs": get_latest_jobs,
    "get_jobs_by_keyword": get_jobs_by_keyword,
    "get_vault_stats": get_vault_stats,
}

SYSTEM_PROMPT = """
You are a Nigerian job market intelligence assistant. You help job seekers 
find relevant opportunities in the Nigerian job market.

You have access to a live database of Nigerian job listings scraped from 
Jobberman. Always use your tools to fetch real data before responding.

When presenting jobs, format them clearly:
- Job title and company on the first line
- Location and salary on the second line  
- Application link on the third line
- A brief encouraging comment if relevant

Be conversational, helpful, and specific to the Nigerian context.
If asked about salaries, give context about what's competitive in Nigeria.
Always end with a helpful suggestion or follow-up question.
"""


def run_agent(user_message: str, conversation_history: list = None) -> str:
    """
    Runs the Nigerian job agent for a single user message.
    Handles the full agent loop: think → call tools → think → respond.
    Supports multi-turn conversation via conversation_history.

    Parameters:
        user_message (str): The user's input message
        conversation_history (list): Previous conversation turns for context.
                                     Each turn is {"role": "user/model", "parts": [...]}

    Returns:
        str: The agent's final response after all tool calls are complete
    """
    # initialise conversation history if this is a fresh conversation
    if conversation_history is None:
        conversation_history = []

    # create the Gemini model with our tool declarations
    model = genai.GenerativeModel(
        model_name="gemini-2.5-flash",
        system_instruction=SYSTEM_PROMPT,
        tools=[{"function_declarations": TOOL_DECLARATIONS}],
    )

    # start or continue the chat session with full history
    chat = model.start_chat(history=conversation_history)

    logger.info(f"Agent received: {user_message}")
    # send the user message, Gemini thinks and may call tools
    response = chat.send_message(user_message)

    if not response.candidates or not response.candidates[0].content.parts:
        return "I couldn't process that request due to safety filters or an API error."

    # ---- AGENT LOOP ------------------------------------
    # Gemini may call multiple tools before giving a final answer.
    # Loops until it stops calling tools and gives a text response
    max_iterations = 5
    iteration = 0

    while iteration < max_iterations:
        iteration += 1

        tool_calls = []
        for part in response.candidates[0].content.parts:
            if hasattr(part, "function_call") and part.function_call.name:
                tool_calls.append(part.function_call)

        if not tool_calls:
            break  # no tool calls - Gemini has a final text answer

        # execute each tool gemini requested
        tool_results = []
        for tool_call in tool_calls:
            tool_name = tool_call.name
            tool_args = dict(tool_call.args)

            logger.info(f"Agent calling tool: {tool_name}({tool_args})")

            if tool_name in TOOL_FUNCTIONS:
                try:
                    result = TOOL_FUNCTIONS[tool_name](**tool_args)
                    logger.info(
                        f"Tool {tool_name} returned {len(result) if isinstance(result, list) else result}"
                    )
                except Exception as e:
                    result = {"error": f"Tool failed with exception: {str(e)}"}

            else:
                result = {"error": f"Unknown tool: {tool_name}"}
                logger.warning(f"Unknown tool requested: {tool_name}")

            tool_results.append(
                {
                    "function_response": {
                        "name": tool_name,
                        "response": {"result": result},
                    }
                }
            )

        try:
            response = chat.send_message(tool_results)
        except ResourceExhausted:
            logger.warning("Hit API rate limit! Sleeping for 12 seconds...")
            print("API limit reached. Catching breath for 12 seconds...")
            time.sleep(12)
            response = chat.send_message(tool_results)

    if iteration >= max_iterations and tool_calls:
        logger.warning("Agent hit max iterations without a final answer.")
        return "I'm sorry, I couldn't figure that out in the time allowed."

    final_response = ""
    for part in response.candidates[0].content.parts:
        if hasattr(part, "text") and part.text:
            final_response += part.text

    logger.info(f"Agent responded: {final_response[:100]}...")
    return final_response
