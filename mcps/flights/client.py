from anthropic import Anthropic
from contextlib import asynccontextmanager, AsyncExitStack
from dotenv import load_dotenv
import asyncio
import logging
import os
import traceback
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from .prompt import FLIGHTS_PROMPT

logger = logging.getLogger(__name__)

load_dotenv()

class FlightClient:

    def __init__(self, connection_timeout=60):
        self.ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY')
        self.anthropic_client = Anthropic(api_key=self.ANTHROPIC_API_KEY)
        self.model = "claude-3-5-haiku-20241022"
        self.connection_timeout = connection_timeout
        self.tools = list()

    async def start(self, user_query):
        print(f'fetching tools for flight agent *****')
        self.tools = await self.get_tools()
        messages = [{"role": "user", "content": user_query}]

        while True:
            response = self.anthropic_client.messages.create(
                model=self.model,
                max_tokens=1000,
                tools=self.tools,
                system=FLIGHTS_PROMPT,
                messages=messages
            )
            print(f'response*** {response}')
            stop_reason = response.stop_reason
            tool_called = False
            handled = False
            final_text = None

            print(f'Response Content in flights agent {response.content}')
            for content in response.content:
                if content.type == "tool_use":
                    tool_called = True
                    tool_name = content.name
                    tool_args = content.input

                    print(f"🤖 Anthropic requested tool: {tool_name} with {tool_args}")
                    # Call MCP tool
                    try:
                        tool_result = await self.execute_tool(tool_name, tool_args)
                        print(f'Tool result for {tool_name} {str(tool_result)}')
                        messages.append({
                        "role": "assistant",
                        "content": [content]  # raw tool_use block
                        })

                        # Send result back to Anthropic for final answer
                        messages.append({
                        "role": "user",
                        "content": [
                            {
                            "type": "tool_result",
                            "tool_use_id": content.id,
                            "content": str(tool_result),
                            }
                        ]
                        })
                    except Exception as e:
                        error_msg = str(e)
                        print(f"❌ Tool call failed: {error_msg}")

                        # Feed error back so LLM can retry with corrected args
                        messages.extend([
                        {"role": "assistant", "content": [content]},
                        {
                            "role": "user",
                            "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": content.id,
                                "content": f"Error: {error_msg}",
                            }
                            ],
                        },
                        ])

            if stop_reason == "tool_use" and tool_called:
                # Model is explicitly waiting for a tool result → loop again
                continue

            else:
                # Model finished its thought → return final text
                for content in response.content:
                    if content.type == "text":
                        return content.text



    @asynccontextmanager
    async def mcp_connection(self):
        """Manage MCP connection to External MCP server with timeout protection."""
        exit_stack = AsyncExitStack()
        try:
            logger.info(f"Starting MCP with {self.connection_timeout}s timeout")
            # Add timeout
            async with asyncio.timeout(self.connection_timeout):
                read_stream, write_stream = await exit_stack.enter_async_context(
                    stdio_client(
                        StdioServerParameters(
                            command="uv",
                            args=[
                            "--directory",
                            "/Users/wasia/Documents/flights-mcp-server",
                            "run",
                            "flights.py"
                            ],
                        )
                    )
                )

                mcp_client = await exit_stack.enter_async_context(
                    ClientSession(read_stream, write_stream)
                )
                await mcp_client.initialize()

            yield mcp_client

        except asyncio.TimeoutError:
            error_msg = f"MCP timed out after {self.connection_timeout} seconds"
            logger.error(error_msg)
            raise Exception(f"{error_msg}. Check if  MCP server can be launched.")
        except Exception:
            logger.error(f"MCP connection error: {traceback.format_exc()}")
            raise
        finally:
            await exit_stack.aclose()
            logger.info(" MCP connection closed")

    async def get_tools(self):
        """Convenience function to fetch only tools."""
        async with self.mcp_connection() as mcp_client:
            tools_result = await mcp_client.list_tools()
            tools = [{
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.inputSchema
            } for tool in tools_result.tools]

            return tools

    async def execute_tool(self, tool_name, tool_args):
        async with self.mcp_connection() as mcp_client:
            result =  await mcp_client.call_tool(tool_name, tool_args)

        return result
