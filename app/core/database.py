import os
from motor.motor_asyncio import AsyncIOMotorClient
from loguru import logger
from typing import Optional
from dotenv import load_dotenv
load_dotenv()

class Database:
    client: Optional[AsyncIOMotorClient] = None
    db_name: str = "social_listening"

    def connect(self):
        """Connect to MongoDB"""
        db_url = os.getenv("MONGODB_URL") or os.getenv("MONGODB_URI") or "mongodb://localhost:27017"
        try:
            self.client = AsyncIOMotorClient(db_url)
            logger.info(f"Connected to MongoDB at {db_url}")
        except Exception as e:
            logger.error(f"Could not connect to MongoDB: {e}")
            raise

    def get_db(self):
        """Get database instance"""
        if not self.client:
            self.connect()
        return self.client[self.db_name]

    def close(self):
        """Close MongoDB connection"""
        if self.client:
            self.client.close()
            logger.info("MongoDB connection closed")

# Global instance
db = Database()

async def get_database():
    """Dependency to get database instance"""
    return db.get_db()
