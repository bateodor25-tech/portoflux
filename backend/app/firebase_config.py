import os
from firebase_admin import credentials, initialize_app, auth

# Check if Firebase is already initialized
try:
    app = initialize_app()
except ValueError:
    # Already initialized
    pass

def verify_firebase_token(id_token: str):
    """Verify Firebase ID token and return user info"""
    try:
        decoded_token = auth.verify_id_token(id_token)
        return {
            "uid": decoded_token["uid"],
            "email": decoded_token.get("email"),
            "name": decoded_token.get("name"),
            "picture": decoded_token.get("picture"),
        }
    except Exception as e:
        return None
