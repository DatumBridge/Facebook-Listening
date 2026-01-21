import asyncio
import os
import sys
from dotenv import load_dotenv

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agents.social_listening_agent import social_agent
from loguru import logger

# Load env
load_dotenv()

async def main():
    print("Social Listening Agent CLI")
    print("--------------------------")
    print("(Conversation history enabled: last 2 Q&A pairs)\n")

    while True:
        query = input("\nEnter your query (or 'quit'): ")
        if query.lower() in ['quit', 'exit']:
            break
            
        print("\nAgent is working...")
        try:
            response = await social_agent.ainvoke(query)
            print(f"\nResponse:\n{response}")
        except Exception as e:
            logger.error(f"Error: {e}")
            print(f"An error occurred: {e}")

if __name__ == "__main__":
    asyncio.run(main())
