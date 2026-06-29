import sqlite3
from datetime import datetime

DATABASE_NAME="app.db"

def get_connection():

    connection = sqlite3.connect(DATABASE_NAME,check_same_thread=False)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection

def initialize_database():
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute("PRAGMA journal_mode=WAL")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS endpoints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            endpoint_name TEXT NOT NULL,
            endpoint_url TEXT NOT NULL,
            frequency_seconds INTEGER NOT NULL,
            FOREIGN KEY(company_id) REFERENCES companies(id)
        )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            details TEXT
        )
    """)

    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_endpoints_company
    ON endpoints(company_id)
    """)
    
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_endpoints_url
    ON endpoints(endpoint_url)
    """)

    cursor.execute(
    """
    CREATE INDEX IF NOT EXISTS idx_audit_id ON audit_logs(id DESC)
    """
    )

    connection.commit()
    connection.close()

def create_company(name):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO companies(name)
            VALUES(?)
            """,
            (name,)
        )

        connection.commit()

    except sqlite3.IntegrityError:
        return False

    finally:
        connection.close()
        return True

def get_companies():
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        SELECT * FROM companies
        """
    )
    companies = cursor.fetchall()
    connection.close()

    return companies

def create_endpoint(company_id, endpoint_name, endpoint_url, frequency_seconds):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO endpoints(
                company_id,
                endpoint_name,
                endpoint_url,
                frequency_seconds
            )
            VALUES(?,?,?,?)
            """,
            (
                company_id,
                endpoint_name,
                endpoint_url,
                frequency_seconds
            )
        )

        connection.commit()

    finally:
        connection.close()

def bulk_create_endpoints(endpoints):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("BEGIN TRANSACTION;")
        cursor.executemany(
            """
            INSERT INTO endpoints(
                company_id,
                endpoint_name,
                endpoint_url,
                frequency_seconds
            )
            VALUES(?,?,?,?)
            """,
            endpoints
        )
        connection.commit()
    except Exception as e:
        connection.rollback()
        raise e
    finally:
        connection.close()

def get_endpoints():
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        SELECT * FROM endpoints
        """
    )
    endpoints =cursor.fetchall()
    connection.close()

    return endpoints

def delete_endpoint(endpoint_id):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        DELETE FROM endpoints
        WHERE id=?
        """,
        (endpoint_id,)
    )
    connection.commit()
    connection.close()

def update_endpoint(endpoint_id,company_id,endpoint_name,endpoint_url,frequency_seconds):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        UPDATE endpoints
        SET company_id=?,
            endpoint_name=?,
            endpoint_url=?,
            frequency_seconds=?
        WHERE id=?
        """,
        (company_id,endpoint_name,endpoint_url,frequency_seconds,endpoint_id)
    )

    connection.commit()
    connection.close()

def delete_company(company_id):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        DELETE FROM companies
        WHERE id=?
        """,
        (company_id,)
    )
    connection.commit()
    connection.close()

def update_company(company_id,company_name):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        UPDATE companies
        SET name=?
        WHERE id=?
        """,
        (company_name,company_id)
    )

    connection.commit()
    connection.close()

def is_duplicate_endpoint(endpoint_url):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
    SELECT id
    FROM endpoints
    WHERE endpoint_url=?
    """,
    (endpoint_url,)
    )
    result=cursor.fetchone()
    connection.close()

    return result is not None

def app_endpoints():

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT
            endpoints.id,
            companies.name,
            endpoints.endpoint_name,
            endpoints.endpoint_url,
            endpoints.frequency_seconds
        FROM endpoints
        JOIN companies
        ON endpoints.company_id = companies.id
        """
    )

    endpoints = cursor.fetchall()
    connection.close()
    return endpoints

def log_audit(actor,action,details):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        INSERT INTO audit_logs(actor,action,timestamp,details)
        VALUES(?,?,?,?)
        """,
        (actor,action,datetime.now().isoformat(),details)
    )

    connection.commit()
    connection.close()

def get_audit_logs():
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        SELECT * FROM audit_logs
        ORDER BY id DESC
        """
        )
    
    logs=cursor.fetchall()
    connection.close()

    return logs

if __name__ == "__main__":
    initialize_database()
    print("Database initialized successfully")
