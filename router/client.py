import json
from anthropic import Anthropic
from contextlib import asynccontextmanager, AsyncExitStack
from dotenv import load_dotenv
import logging
import os
from mcp.client.stdio import stdio_client

from mcps.flights.client import FlightClient
from mcps.hotels.client import HotelClient
from .prompt import ROUTER_PROMPT
from .tools import AVAILABLE_TOOLS

logger = logging.getLogger(__name__)

load_dotenv()

class RouterClient:

    def __init__(self, connection_timeout=60):
        self.ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY')
        self.anthropic_client = Anthropic(api_key=self.ANTHROPIC_API_KEY)
        self.model = "claude-3-5-haiku-20241022"
        self.tools = AVAILABLE_TOOLS
        self.messages = list()

    async def start(self, user_query):
        self.user_query = user_query  # store it for later
        self.messages = [{"role": "user", "content": user_query}]

        while True:
            response = self.anthropic_client.messages.create(
                model=self.model,
                max_tokens=1000,
                system=ROUTER_PROMPT,
                messages=self.messages
            )

            stop_reason = response.stop_reason
            next_agent = None
            tool_called = False
            for content in response.content:
                # Case 1: Router emits text (decision or summary)
                if content.type == "text":
                    text = content.text.strip()
                    try:
                        data = json.loads(text)
                        if "selected_agent" in data:
                            print('agent selected')
                            next_agent = data["selected_agent"]
                    except json.JSONDecodeError:
                        # Final user-facing text
                        return text
        
            if next_agent:
                subagent_result = await self.invoke_subagent(next_agent, user_query)
                
                # Feed result back to the router for next reasoning step
                self.messages.append({
                    "role": "assistant",
                    "content": f"Sub-agent '{next_agent}' returned: {subagent_result}"
                })

                # Continue router loop with the new info
                continue

            # If model produced final text 
            for content in response.content:
                if content.type == "text":
                    return content.text

    
    async def invoke_subagent(self, agent_name, user_query):
        if agent_name == "flights_mcp":
            flight_client = FlightClient()
            return await flight_client.start(user_query)

        elif agent_name == "hotels_mcp":
            hotel_client = HotelClient()
            return await hotel_client.start(user_query)

        else:
            raise ValueError(f"Unknown agent: {agent_name}")
