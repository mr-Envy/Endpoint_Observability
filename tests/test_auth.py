import database

def test_password_hashing():
    pwd = "my_secure_password_123"
    hashed = database.hash_password(pwd)
    
    assert hashed is not None
    assert ":" in hashed
    
    # Matching password should verify successfully
    assert database.verify_password(pwd, hashed) is True
    
    # Incorrect password should fail
    assert database.verify_password("wrong_password", hashed) is False
    assert database.verify_password("", hashed) is False

def test_password_salt_uniqueness():
    pwd = "duplicate_password"
    hash1 = database.hash_password(pwd)
    hash2 = database.hash_password(pwd)
    
    # Even with same password, hashes must be different due to unique salts
    assert hash1 != hash2
    
    assert database.verify_password(pwd, hash1) is True
    assert database.verify_password(pwd, hash2) is True

def test_secret_encryption_decryption():
    secret = "my_super_secret_api_key_value"
    
    encrypted = database.encrypt_secret(secret)
    assert encrypted != secret
    assert len(encrypted) > 0
    
    decrypted = database.decrypt_secret(encrypted)
    assert decrypted == secret
