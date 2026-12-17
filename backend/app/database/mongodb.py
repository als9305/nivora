import pymongo
from motor.motor_asyncio import AsyncIOMotorClient
from app.config import settings
from app.utils.logging import logger

client: AsyncIOMotorClient = None
sync_client: pymongo.MongoClient = None
db = None
sync_db = None
is_mongodb_connected = False

async def connect_to_mongo():
    global client, sync_client, db, sync_db, is_mongodb_connected
    try:
        logger.info(f"Attempting MongoDB connection to {settings.MONGODB_URI}...")
        sync_client = pymongo.MongoClient(settings.MONGODB_URI, serverSelectionTimeoutMS=2000)
        sync_client.admin.command("ping")
        sync_db = sync_client[settings.MONGODB_DB_NAME]
        sync_db.voice_auth_sessions.create_index("expires_on", expireAfterSeconds=0)

        client = AsyncIOMotorClient(settings.MONGODB_URI, serverSelectionTimeoutMS=2000)
        # Test connection ping
        await client.admin.command('ping')
        db = client[settings.MONGODB_DB_NAME]
        await db.users.create_index("email", unique=True, sparse=True)
        await db.auth_challenges.create_index("expires_at", expireAfterSeconds=0)
        await db.auth_sessions.create_index("expires_at", expireAfterSeconds=0)
        await db.auth_rate_limits.create_index("expires_at", expireAfterSeconds=0)
        is_mongodb_connected = True
        logger.info("Successfully connected to MongoDB Database!")
    except Exception as e:
        is_mongodb_connected = False
        if sync_client:
            sync_client.close()
        sync_client = None
        sync_db = None
        if settings.ENV.strip().lower() in {"production", "prod"} or not settings.USE_IN_MEMORY_DB_FALLBACK:
            raise RuntimeError("MongoDB is required but could not be initialized.") from e
        logger.warning(f"MongoDB connection failed: {e}. Active fallback mode: IN-MEMORY REPOSITORY.")

async def close_mongo_connection():
    global client, sync_client, is_mongodb_connected
    if client:
        client.close()
        logger.info("Closed MongoDB connection.")
        is_mongodb_connected = False
    if sync_client:
        sync_client.close()
        sync_client = None


def get_sync_collection(name: str):
    if sync_db is not None:
        return getattr(sync_db, name)
    if settings.ENV.strip().lower() in {"production", "prod"} or not settings.USE_IN_MEMORY_DB_FALLBACK:
        raise RuntimeError("Persistent authentication session storage is unavailable.")
    return None
