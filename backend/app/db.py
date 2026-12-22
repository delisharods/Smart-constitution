from motor.motor_asyncio import AsyncIOMotorClient
from app.config import settings

client: AsyncIOMotorClient = None


def _build_client() -> AsyncIOMotorClient:
    kwargs = {"serverSelectionTimeoutMS": 8000}

    # Atlas / SRV connections often need an explicit CA bundle (fixes SSL errors)
    if settings.mongodb_url.startswith("mongodb+srv") or "mongodb.net" in settings.mongodb_url:
        try:
            import certifi
            kwargs["tlsCAFile"] = certifi.where()
        except ImportError:
            print("Tip: run 'pip install certifi' if you get SSL errors with Atlas.")

    return AsyncIOMotorClient(settings.mongodb_url, **kwargs)


async def connect_to_mongo():
    global client

    if client is not None:
        return

    try:
        client = _build_client()

        # Verify the connection
        await client.admin.command("ping")

        db = client[settings.mongodb_db]

        # A duplicate-email problem should warn, not stop the whole server
        try:
            await db.users.create_index("email", unique=True)
        except Exception as index_error:
            print(f"Warning: could not create unique email index: {index_error}")

        # Indexes for saved PDF quizzes and quiz attempts (collections are
        # created automatically; indexes just keep history lookups fast)
        try:
            await db.pdf_quizzes.create_index([("user_id", 1), ("created_at", -1)])
            await db.pdf_quiz_attempts.create_index([("user_id", 1), ("created_at", -1)])
            await db.pdf_quiz_attempts.create_index("quiz_id")
        except Exception as index_error:
            print(f"Warning: could not create quiz indexes: {index_error}")

        print(f"MongoDB connected successfully! Database: {settings.mongodb_db}")

    except Exception as e:
        print(f"MongoDB connection failed: {type(e).__name__}: {e}")
        if client:
            client.close()
            client = None
        raise


async def close_mongo_connection():
    global client

    if client is not None:
        client.close()
        client = None
        print("MongoDB connection closed.")


async def get_database():
    global client

    if client is None:
        await connect_to_mongo()

    return client[settings.mongodb_db]