import asyncio

from router.client import RouterClient


async def chatbot_loop():
    router_client = RouterClient()
    print("✈️ Trip Planner Assistant\nType your query (or 'quit' to exit)\n")

    while True:
        query = input("You: ").strip()
        if query.lower() in {"quit", "exit"}:
            print("👋 Goodbye!")
            break

        if not query:
            continue

        try:
            result = await router_client.start(query)
            if result:
                print(f"Assistant: {result}\n")
        except Exception as e:
            print(f"❌ Error: {e}")


if __name__ == "__main__":
    asyncio.run(chatbot_loop())
    # q = "show me flights from karachi to dubai and help book a good hotel"
    # asyncio.run(run_query(query=q))
