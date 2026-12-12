
import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient


# -----------------------------------
# PROJECT CONFIGURATION
# -----------------------------------

PROJECT_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from the main project folder
load_dotenv(PROJECT_DIR / ".env")

MONGODB_URI = os.getenv("MONGODB_URI")

if not MONGODB_URI:
    raise ValueError("MONGODB_URI not found in .env file")


# -----------------------------------
# MONGODB CONNECTION
# -----------------------------------

client = MongoClient(
    MONGODB_URI,
   serverSelectionTimeoutMS=30000
)

# Select our project database
db = client["smart_traffic_db"]


# -----------------------------------
# CONNECTION TEST
# -----------------------------------

def test_connection():
    client.admin.command("ping")
    print("MongoDB Atlas connection successful!")
    print("Database:", db.name)


if __name__ == "__main__":
    test_connection()
