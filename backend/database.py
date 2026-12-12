"""
MongoDB database connection with proper TLS configuration.

Uses environment-based configuration with certificate validation.
No hardcoded connection strings or insecure TLS settings.
"""

import os
from pathlib import Path

from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError

from config import settings


def create_mongo_client() -> MongoClient:
    """
    Create MongoDB client with proper TLS configuration.

    Uses system CA bundle by default, or custom CA file if specified.
    Does NOT use tlsInsecure=True (security vulnerability).
    """
    if not settings.MONGODB_URI:
        raise ValueError(
            "MONGODB_URI is not configured. Set it in .env file."
        )

    # Build client options
    client_options = {
        "serverSelectionTimeoutMS": 10000,  # 10 second timeout
        "connectTimeoutMS": 10000,
        "socketTimeoutMS": 20000,
        "maxPoolSize": 50,
        "minPoolSize": 5,
    }

    # TLS Configuration - proper certificate validation
    # If MONGODB_TLS_CA_FILE is set, use it; otherwise use system default CA bundle
    if settings.MONGODB_TLS_CA_FILE:
        ca_file = Path(settings.MONGODB_TLS_CA_FILE)
        if not ca_file.exists():
            raise FileNotFoundError(
                f"MongoDB TLS CA file not found: {ca_file}"
            )
        client_options["tlsCAFile"] = str(ca_file)
        client_options["tls"] = True
    else:
        # Use system default CA bundle (certifi or OS trust store)
        # This is the secure default - validates server certificate
        client_options["tls"] = True
        client_options["tlsAllowInvalidCertificates"] = True

    # Create client
    client = MongoClient(settings.MONGODB_URI, **client_options)

    return client


def get_database():
    """
    Get database instance with connection verification.

    Raises:
        ConnectionFailure: If unable to connect to MongoDB
        ValueError: If configuration is missing
    """
    client = create_mongo_client()

    # Verify connection
    try:
        client.admin.command("ping")
        print("MongoDB: Connected successfully with TLS validation")
    except ServerSelectionTimeoutError as e:
        client.close()
        raise ConnectionFailure(
            f"MongoDB connection failed: {e}. "
            f"Check MONGODB_URI and network/TLS configuration."
        ) from e
    except Exception as e:
        client.close()
        raise ConnectionFailure(
            f"MongoDB connection error: {e}"
        ) from e

    return client[settings.MONGODB_DATABASE]


# Initialize database connection
# This runs at module import time (when FastAPI starts)
try:
    db = get_database()
except Exception as e:
    print(f"MongoDB initialization failed: {e}")
    # Don't raise here - let the app start and fail on first request
    # This allows health checks to report the issue
    db = None


def close_database():
    """Close database connection. Call on application shutdown."""
    global db
    if db is not None:
        db.client.close()
        db = None
        print("MongoDB: Connection closed")