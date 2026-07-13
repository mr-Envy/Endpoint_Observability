import sqlite3
from datetime import datetime

DATABASE_NAME="app.db"

import base64
import hashlib
import os
import secrets
from cryptography.fernet import Fernet

ENCRYPTION_KEY = os.getenv("SECRET_KEY", "default-insecure-development-secret-key-12345")
derived_key = base64.urlsafe_b64encode(hashlib.sha256(ENCRYPTION_KEY.encode()).digest())
cipher = Fernet(derived_key)

def encrypt_secret(val: str) -> str:
    if not val:
        return val
    return cipher.encrypt(val.encode()).decode()

def decrypt_secret(val: str) -> str:
    if not val:
        return val
    try:
        return cipher.decrypt(val.encode()).decode()
    except Exception:
        return val

def hash_password(password: str, salt: bytes = None) -> str:
    if salt is None:
        salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 100000)
    return f"{salt.hex()}:{dk.hex()}"

def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, hash_hex = stored_hash.split(":")
        salt = bytes.fromhex(salt_hex)
        dk = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 100000)
        return dk.hex() == hash_hex
    except Exception:
        return False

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
    CREATE TABLE IF NOT EXISTS tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            token_name TEXT NOT NULL,
            auth_type TEXT NOT NULL,
            encrypted_token TEXT,
            refresh_token TEXT,
            client_id TEXT,
            client_secret TEXT,
            token_url TEXT,
            expires_at TEXT,
            api_key_header TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP, 
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                   
            FOREIGN KEY(company_id) REFERENCES companies(id) ON DELETE CASCADE
        )
    """)
    
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS endpoints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            endpoint_name TEXT NOT NULL,
            endpoint_url TEXT NOT NULL,
            frequency_seconds INTEGER NOT NULL,

            method TEXT NOT NULL DEFAULT 'GET',
            headers TEXT,
            request_body TEXT,
            timeout_seconds INTEGER DEFAULT 10,

            auth_type TEXT DEFAULT 'none',
            token_id INTEGER,
            enabled INTEGER DEFAULT 1,       

            FOREIGN KEY(company_id) REFERENCES companies(id) ON DELETE CASCADE,
            FOREIGN KEY(token_id) REFERENCES tokens(id) ON DELETE SET NULL
        )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS probe_chains (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            chain_name TEXT NOT NULL,
            frequency_seconds INTEGER NOT NULL DEFAULT 60,
            enabled INTEGER DEFAULT 1,     

            FOREIGN KEY(company_id) REFERENCES companies(id) ON DELETE CASCADE,
            UNIQUE(company_id, chain_name)
        )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS probe_chain_steps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chain_id INTEGER NOT NULL,
            step_number INTEGER NOT NULL,
            endpoint_id INTEGER NOT NULL,
            extract_json_path TEXT,
            store_as TEXT,       

            FOREIGN KEY(chain_id) REFERENCES probe_chains(id) ON DELETE CASCADE,
            FOREIGN KEY(endpoint_id) REFERENCES endpoints(id) ON DELETE CASCADE,
            UNIQUE(chain_id, step_number)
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
    CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            company_id INTEGER,
            
            FOREIGN KEY(company_id) REFERENCES companies(id) ON DELETE CASCADE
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

    cursor.execute(
    """
    CREATE INDEX IF NOT EXISTS idx_tokens_company
    ON tokens(company_id);
    """
    )

    cursor.execute(
    """
    CREATE INDEX IF NOT EXISTS idx_endpoints_token
    ON endpoints(token_id);
    """
    )

    cursor.execute(
    """
    CREATE INDEX IF NOT EXISTS idx_probe_chains_company
    ON probe_chains(company_id)
    """
    )

    cursor.execute(
    """
    CREATE INDEX IF NOT EXISTS idx_probe_chain_steps_chain
    ON probe_chain_steps(chain_id)
    """
    )

    cursor.execute(
    """
    CREATE INDEX IF NOT EXISTS idx_probe_chain_steps_endpoint
    ON probe_chain_steps(endpoint_id)
    """
    )

    try:
        cursor.execute("ALTER TABLE probe_chains ADD COLUMN frequency_seconds INTEGER NOT NULL DEFAULT 60")
    except Exception:
        pass

    connection.commit()

    # Create Default Company if not present
    cursor.execute("SELECT COUNT(*) FROM companies")
    if cursor.fetchone()[0] == 0:
        cursor.execute("INSERT INTO companies(name) VALUES(?)", ("Default Company",))
        connection.commit()

    # Check and insert admin
    cursor.execute("SELECT id FROM users WHERE username=?", ("admin",))
    if cursor.fetchone() is None:
        hash_admin = hash_password("admin123")
        cursor.execute("INSERT INTO users(username, password_hash, role, company_id) VALUES(?,?,?,?)",
                       ("admin", hash_admin, "admin", None))
        connection.commit()

    # Check and insert user1
    cursor.execute("SELECT id, company_id FROM users WHERE username=?", ("user1",))
    user1_row = cursor.fetchone()
    if user1_row is None:
        cursor.execute("SELECT id FROM companies LIMIT 1")
        row = cursor.fetchone()
        comp_id = row[0] if row else None
        if comp_id is not None:
            hash_user = hash_password("user123")
            cursor.execute("INSERT INTO users(username, password_hash, role, company_id) VALUES(?,?,?,?)",
                           ("user1", hash_user, "read_only", comp_id))
            connection.commit()
    
    # Ensure user1's company_id is aligned with a company that has endpoints
    cursor.execute("SELECT DISTINCT company_id FROM endpoints LIMIT 1")
    ep_row = cursor.fetchone()
    if ep_row:
        target_comp_id = ep_row[0]
        cursor.execute("UPDATE users SET company_id=? WHERE username=?", (target_comp_id, "user1"))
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
        return True

    except sqlite3.IntegrityError:
        return False

    finally:
        connection.close()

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

def get_company_by_id(company_id):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        SELECT * FROM companies
        WHERE id=?
        """,
        (company_id,)
    )

    company=cursor.fetchone()
    connection.close()

    return company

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

def create_token(company_id,token_name,auth_type,encrypted_token,refresh_token,client_id,client_secret,token_url,expires_at,api_key_header):
    connection=get_connection()
    try:
        cursor=connection.cursor()
        enc_token = encrypt_secret(encrypted_token)
        enc_refresh = encrypt_secret(refresh_token)
        enc_secret = encrypt_secret(client_secret)
        cursor.execute(
            """
            INSERT INTO tokens(
            company_id,
            token_name,
            auth_type,
            encrypted_token,
            refresh_token,
            client_id,
            client_secret,
            token_url,
            expires_at,
            api_key_header
            )
            VALUES(?,?,?,?,?,?,?,?,?,?)
            """,
            (company_id,token_name,auth_type,enc_token,enc_refresh,client_id,enc_secret,token_url,expires_at,api_key_header)
        )

        connection.commit()
        return True

    except sqlite3.IntegrityError:
        return False

    finally:
        connection.close()

def decrypt_token_row(row):
    if not row:
        return row
    row_list = list(row)
    row_list[4] = decrypt_secret(row_list[4])
    row_list[5] = decrypt_secret(row_list[5])
    row_list[7] = decrypt_secret(row_list[7])
    return tuple(row_list)

def get_tokens():
    connection=get_connection()
    cursor=connection.cursor()
    cursor.execute(
        """
        SELECT * FROM tokens
        """
    )
    tokens=cursor.fetchall()
    connection.close()

    return [decrypt_token_row(t) for t in tokens]

def get_token_by_id(token_id):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        SELECT * FROM tokens
        WHERE id=?
        """,
        (token_id,)
    )

    token=cursor.fetchone()
    connection.close()

    return decrypt_token_row(token)

def update_token(company_id,token_name,auth_type,encrypted_token,refresh_token,client_id,client_secret,token_url,expires_at,api_key_header,token_id):
    connection=get_connection()
    cursor=connection.cursor()
    enc_token = encrypt_secret(encrypted_token)
    enc_refresh = encrypt_secret(refresh_token)
    enc_secret = encrypt_secret(client_secret)
    cursor.execute(
        """
        UPDATE tokens
        SET company_id=?,
            token_name=?,
            auth_type=?,
            encrypted_token=?,
            refresh_token=?,
            client_id=?,
            client_secret=?,
            token_url=?,
            expires_at=?,
            api_key_header=?,
            updated_at=CURRENT_TIMESTAMP
        WHERE id=?
        """,
        (company_id,token_name,auth_type,enc_token,enc_refresh,client_id,enc_secret,token_url,expires_at,api_key_header,token_id)
    )
    connection.commit()
    connection.close()

def delete_token(token_id):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        DELETE FROM tokens
        WHERE id=?
        """,
        (token_id,)
    )
    connection.commit()
    connection.close()

def create_probe_chain(company_id,chain_name,enabled,frequency_seconds=60):
    connection=get_connection()
    try:
        cursor=connection.cursor()
        cursor.execute(
            """
            INSERT INTO probe_chains(
            company_id,
            chain_name,
            enabled,
            frequency_seconds
            )
            VALUES(?,?,?,?)
            """,
            (company_id,chain_name,enabled,frequency_seconds)
        )

        connection.commit()
        return True

    except sqlite3.IntegrityError:
        return False

    finally:
        connection.close()

def get_probe_chains():
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        SELECT * FROM probe_chains
        """
    )
    probe_chains = cursor.fetchall()
    connection.close()

    return probe_chains

def get_probe_chain_by_id(chain_id):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        SELECT * FROM probe_chains
        WHERE id=?
        """,
        (chain_id,)
    )
    probe_chain = cursor.fetchone()
    connection.close()

    return probe_chain

def update_probe_chain(chain_id,company_id,chain_name,enabled,frequency_seconds=60):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        UPDATE probe_chains
        SET
            company_id=?,
            chain_name=?,
            enabled=?,
            frequency_seconds=?
        WHERE id=?
        """,
        (company_id,chain_name,enabled,frequency_seconds,chain_id)
    )

    connection.commit()
    connection.close()

def delete_probe_chain(chain_id):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        DELETE FROM probe_chains
        WHERE id=?
        """,
        (chain_id,)
    )
    connection.commit()
    connection.close()

def create_probe_chain_step(chain_id,step_number,endpoint_id,extract_json_path,store_as):
    connection=get_connection()
    try:
        cursor=connection.cursor()
        cursor.execute(
            """
            INSERT INTO probe_chain_steps(
            chain_id,
            step_number,
            endpoint_id,
            extract_json_path,
            store_as
            )
            VALUES(?,?,?,?,?)
            """,
            (chain_id,step_number,endpoint_id,extract_json_path,store_as)
        )

        connection.commit()
        return True

    except sqlite3.IntegrityError:
        return False

    finally:
        connection.close()

def get_probe_chain_steps(chain_id):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        SELECT * FROM probe_chain_steps
        WHERE chain_id=?
        ORDER BY step_number
        """,
        (chain_id,)
    )
    steps = cursor.fetchall()
    connection.close()

    return steps

def get_probe_chain_step_by_id(step_id):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        SELECT * FROM probe_chain_steps
        WHERE id=?
        """,
        (step_id,)
    )
    probe_chain_step = cursor.fetchone()
    connection.close()

    return probe_chain_step

def update_probe_chain_step(step_id,chain_id,step_number,endpoint_id,extract_json_path,store_as):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        UPDATE probe_chain_steps
        SET
            chain_id=?,
            step_number=?, 
            endpoint_id=?, 
            extract_json_path=?, 
            store_as=?
        WHERE id=?
        """,
        (chain_id,step_number,endpoint_id,extract_json_path,store_as,step_id)
    )

    connection.commit()
    connection.close()


def delete_probe_chain_step(step_id):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        DELETE FROM probe_chain_steps
        WHERE id=?
        """,
        (step_id,)
    )
    connection.commit()
    connection.close()



def update_oauth2_token(token_id,encrypted_token,refresh_token,expires_at):
    connection=get_connection()
    cursor=connection.cursor()
    enc_token = encrypt_secret(encrypted_token)
    enc_refresh = encrypt_secret(refresh_token)
    cursor.execute(
        """
        UPDATE tokens
        SET 
            encrypted_token=?,
            refresh_token=?,
            expires_at=?,
            updated_at=CURRENT_TIMESTAMP
        WHERE id=?
        """,
        (enc_token,enc_refresh,expires_at,token_id)
    )

    connection.commit()
    connection.close()
    

def create_endpoint(company_id, endpoint_name, endpoint_url, frequency_seconds,method,headers,request_body,timeout_seconds,auth_type,token_id,enabled):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO endpoints(
                company_id,
                endpoint_name,
                endpoint_url,
                frequency_seconds,
                method,
                headers,
                request_body,
                timeout_seconds,
                auth_type,
                token_id,
                enabled
            )
            VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                company_id,
                endpoint_name,
                endpoint_url,
                frequency_seconds,
                method,
                headers,
                request_body,
                timeout_seconds,
                auth_type,
                token_id,
                enabled
            )
        )
        connection.commit()
        return True
    
    except sqlite3.IntegrityError:
        return False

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
                frequency_seconds,
                method,
                headers,
                request_body,
                timeout_seconds,
                auth_type,
                token_id,
                enabled
            )
            VALUES(?,?,?,?,?,?,?,?,?,?,?)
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

def get_endpoint_by_id(endpoint_id):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        SELECT * FROM endpoints
        WHERE id=?
        """,
        (endpoint_id,)
    )

    endpoint=cursor.fetchone()
    connection.close()

    return endpoint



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

def update_endpoint(endpoint_id,company_id, endpoint_name, endpoint_url, frequency_seconds,method,headers,request_body,timeout_seconds,auth_type,token_id,enabled):
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        UPDATE endpoints
        SET company_id=?,
            endpoint_name=?,
            endpoint_url=?,
            frequency_seconds=?,
            method=?,
            headers=?,
            request_body=?,
            timeout_seconds=?,
            auth_type=?,
            token_id=?,
            enabled=?
        WHERE id=?
        """,
        (company_id,endpoint_name,endpoint_url,frequency_seconds,method,headers,request_body,timeout_seconds,auth_type,token_id,enabled,endpoint_id)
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
            endpoints.frequency_seconds,

            endpoints.method,
            endpoints.headers,
            endpoints.request_body,
            endpoints.timeout_seconds,
            endpoints.auth_type,
            endpoints.enabled,

            endpoints.token_id,

            tokens.encrypted_token,
            tokens.refresh_token,
            tokens.client_id,
            tokens.client_secret,
            tokens.token_url,
            tokens.expires_at,
            tokens.api_key_header
            
        FROM endpoints
        LEFT JOIN companies
            ON endpoints.company_id = companies.id
        LEFT JOIN tokens
            ON endpoints.token_id = tokens.id
        """
    )

    endpoints = cursor.fetchall()
    connection.close()

    decrypted_endpoints = []
    for row in endpoints:
        row_list = list(row)
        row_list[12] = decrypt_secret(row_list[12])
        row_list[13] = decrypt_secret(row_list[13])
        row_list[15] = decrypt_secret(row_list[15])
        decrypted_endpoints.append(tuple(row_list))
    return decrypted_endpoints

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

def create_user(username, password_hash, role, company_id=None):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO users(username, password_hash, role, company_id)
            VALUES(?,?,?,?)
            """,
            (username, password_hash, role, company_id)
        )
        connection.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        connection.close()

def get_user_by_username(username):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute(
        """
        SELECT * FROM users WHERE username=?
        """,
        (username,)
    )
    user = cursor.fetchone()
    connection.close()
    return user

def get_users():
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM users")
    users = cursor.fetchall()
    connection.close()
    return users

def delete_user(user_id):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("DELETE FROM users WHERE id=?", (user_id,))
    connection.commit()
    connection.close()

def get_all_probe_chain_steps():
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT id, chain_id, endpoint_id, step_number, extract_json_path, store_as FROM probe_chain_steps")
    rows = cursor.fetchall()
    connection.close()
    return rows

if __name__ == "__main__":
    initialize_database()
    print("Database initialized successfully")
