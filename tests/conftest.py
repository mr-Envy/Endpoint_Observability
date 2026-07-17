import os
import pytest
from fastapi.testclient import TestClient

# Override database name to use a test SQLite database
import database
database.DATABASE_NAME = "test_app.db"

import api

@pytest.fixture(scope="session", autouse=True)
def init_test_db():
    # Cleanup any leftovers
    if os.path.exists("test_app.db"):
        try:
            os.remove("test_app.db")
        except PermissionError:
            pass
            
    # Initialize the tables
    database.initialize_database()
    
    # Seed default Admin and Company for testing
    database.create_company("Test Company A")  # ID 1
    database.create_company("Test Company B")  # ID 2
    
    # Hash password for admin and user1
    admin_hash = database.hash_password("admin123")
    user_hash = database.hash_password("user123")
    
    database.create_user("admin", admin_hash, "admin", None)
    database.create_user("user1", user_hash, "user", 1)
    database.create_user("user2", user_hash, "user", 2)
    database.create_user("user_readonly", user_hash, "read_only", 1)
    
    yield
    
    # Cleanup after session finishes
    if os.path.exists("test_app.db"):
        try:
            os.remove("test_app.db")
        except PermissionError:
            pass

@pytest.fixture
def clean_db():
    # Clears and resets data in tables between tests
    connection = database.get_connection()
    cursor = connection.cursor()
    cursor.execute("DELETE FROM probe_chain_steps")
    cursor.execute("DELETE FROM probe_chains")
    cursor.execute("DELETE FROM endpoints")
    cursor.execute("DELETE FROM tokens")
    cursor.execute("DELETE FROM audit_logs")
    connection.commit()
    connection.close()
    yield

@pytest.fixture
def client():
    return TestClient(api.app)
