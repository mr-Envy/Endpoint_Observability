import pytest
import database

def test_company_crud(clean_db):
    # Create
    assert database.create_company("Company X") is True
    assert database.create_company("Company X") is False  # duplicate should fail
    
    # Read
    companies = database.get_companies()
    comp_x = next((c for c in companies if c[1] == "Company X"), None)
    assert comp_x is not None
    comp_id = comp_x[0]
    
    # Read single
    assert database.get_company_by_id(comp_id)[1] == "Company X"
    
    # Update
    database.update_company(comp_id, "Company X Updated")
    assert database.get_company_by_id(comp_id)[1] == "Company X Updated"
    
    # Delete
    database.delete_company(comp_id)
    assert database.get_company_by_id(comp_id) is None

def test_endpoint_crud(clean_db):
    # Prep company
    database.create_company("Company Y")
    comp_id = database.get_companies()[0][0]
    
    # Create
    database.create_endpoint(
        company_id=comp_id,
        endpoint_name="Main API",
        endpoint_url="https://api.example.com/v1",
        frequency_seconds=30,
        method="GET",
        headers="{}",
        request_body="",
        timeout_seconds=5,
        auth_type="none",
        token_id=None,
        enabled=1
    )
    
    # Read
    endpoints = database.get_endpoints()
    assert len(endpoints) == 1
    assert endpoints[0][2] == "Main API"
    assert endpoints[0][3] == "https://api.example.com/v1"
    ep_id = endpoints[0][0]
    
    # Update
    database.update_endpoint(
        endpoint_id=ep_id,
        company_id=comp_id,
        endpoint_name="Main API Updated",
        endpoint_url="https://api.example.com/v2",
        frequency_seconds=60,
        method="POST",
        headers="{\"X-Test\": \"ok\"}",
        request_body="body",
        timeout_seconds=10,
        auth_type="none",
        token_id=None,
        enabled=0
    )
    
    updated = database.get_endpoint_by_id(ep_id)
    assert updated[2] == "Main API Updated"
    assert updated[3] == "https://api.example.com/v2"
    assert updated[4] == 60
    assert updated[5] == "POST"
    assert updated[11] == 0  # disabled
    
    # Delete
    database.delete_endpoint(ep_id)
    assert database.get_endpoint_by_id(ep_id) is None

def test_token_crud(clean_db):
    database.create_company("Company Z")
    comp_id = database.get_companies()[0][0]
    
    # Create
    database.create_token(
        company_id=comp_id,
        token_name="OAuth Token",
        auth_type="bearer",
        encrypted_token="encrypted-val",
        refresh_token="refresh-val",
        client_id="id",
        client_secret="secret",
        token_url="url",
        expires_at="expires",
        api_key_header="header"
    )
    
    tokens = database.get_tokens()
    assert len(tokens) == 1
    assert tokens[0][2] == "OAuth Token"
    t_id = tokens[0][0]
    
    # Update
    database.update_token(
        company_id=comp_id,
        token_name="OAuth Token Updated",
        auth_type="bearer",
        encrypted_token="new-encrypted-val",
        refresh_token="new-refresh-val",
        client_id="new-id",
        client_secret="new-secret",
        token_url="new-url",
        expires_at="new-expires",
        api_key_header="new-header",
        token_id=t_id
    )
    
    updated = database.get_token_by_id(t_id)
    assert updated[2] == "OAuth Token Updated"
    
    # Delete
    database.delete_token(t_id)
    assert database.get_token_by_id(t_id) is None

def test_probe_chain_and_steps_cascade(clean_db):
    database.create_company("Company Chain")
    comp_id = database.get_companies()[0][0]
    
    # Create Chain
    database.create_probe_chain(comp_id, "Test Chain", 1, 60)
    chains = database.get_probe_chains()
    assert len(chains) == 1
    chain_id = chains[0][0]
    
    # Create Endpoint for step
    database.create_endpoint(
        company_id=comp_id,
        endpoint_name="Chain API",
        endpoint_url="https://api.example.com/step",
        frequency_seconds=60,
        method="GET",
        headers="{}",
        request_body="",
        timeout_seconds=5,
        auth_type="none",
        token_id=None,
        enabled=1
    )
    ep_id = database.get_endpoints()[0][0]
    
    # Create Steps
    assert database.create_probe_chain_step(chain_id, 1, ep_id, "$.data", "token") is True
    assert database.create_probe_chain_step(chain_id, 1, ep_id, "", "") is False  # duplicate step_number should fail
    
    steps = database.get_probe_chain_steps(chain_id)
    assert len(steps) == 1
    step_id = steps[0][0]
    assert steps[0][2] == 1  # step_number
    
    # Update Step
    database.update_probe_chain_step(step_id, chain_id, 2, ep_id, "$.token", "auth_token")
    updated = database.get_probe_chain_step_by_id(step_id)
    assert updated[2] == 2  # step_number updated
    assert updated[5] == "auth_token"
    
    # Verify Cascade Deletion of steps when chain is deleted
    database.delete_probe_chain(chain_id)
    assert database.get_probe_chain_by_id(chain_id) is None
    # Step should be deleted automatically via ON DELETE CASCADE
    assert database.get_probe_chain_step_by_id(step_id) is None
