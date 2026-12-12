from .database import db


# -----------------------------------
# DATABASE COLLECTIONS
# -----------------------------------

traffic_observations = db["traffic_observations"]


# -----------------------------------
# COLLECTION INDEXES
# -----------------------------------

traffic_observations.create_index("cycle_id")
traffic_observations.create_index("route")
traffic_observations.create_index("collection_timestamp")


print("MongoDB collections configured successfully!")
print("Collection:", traffic_observations.name)
