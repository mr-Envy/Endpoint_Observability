import pytest

def get_auth_headers(client, username, password):
    response = client.post("/login", json={"username": username, "password": password})
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

def test_login_auth(client):
    # Correct login
    response = client.post("/login", json={"username": "admin", "password": "admin123"})
    assert response.status_code == 200
    assert "access_token" in response.json()
    
    # Incorrect login
    response = client.post("/login", json={"username": "admin", "password": "wrongpassword"})
    assert response.status_code == 401

def test_rbac_write_blockade(client, clean_db):
    headers = get_auth_headers(client, "user_readonly", "user123")
    
    # Try to add a company (should fail since user is read_only role)
    response = client.post("/companies?name=NewCompany", headers=headers)
    assert response.status_code == 403
    assert "read-only user" in response.json()["detail"].lower()

def test_tenant_isolation_endpoints(client, clean_db):
    # Admin creates company A (ID 1) and company B (ID 2) in conftest
    # Let's get tokens
    admin_h = get_auth_headers(client, "admin", "admin123")
    user1_h = get_auth_headers(client, "user1", "user123")
    user2_h = get_auth_headers(client, "user2", "user123")
    
    # Admin creates Endpoint 1 under Company 1 (ID 1)
    response = client.post(
        "/endpoints?company_id=1&endpoint_name=Ep1&endpoint_url=https://httpbin.org/get&frequency_seconds=60&method=GET",
        headers=admin_h
    )
    assert response.status_code == 200
    ep1_id = client.get("/endpoints", headers=admin_h).json()[0][0]
    
    # Admin creates Endpoint 2 under Company 2 (ID 2)
    response = client.post(
        "/endpoints?company_id=2&endpoint_name=Ep2&endpoint_url=https://httpbin.org/status/200&frequency_seconds=60&method=GET",
        headers=admin_h
    )
    assert response.status_code == 200
    ep2_id = client.get("/endpoints", headers=admin_h).json()[1][0]
    
    # User 1 (scoped to Company 1) reads endpoints: should see ONLY Ep1
    endpoints_u1 = client.get("/endpoints", headers=user1_h).json()
    assert len(endpoints_u1) == 1
    assert endpoints_u1[0][2] == "Ep1"
    
    # User 2 (scoped to Company 2) reads endpoints: should see ONLY Ep2
    endpoints_u2 = client.get("/endpoints", headers=user2_h).json()
    assert len(endpoints_u2) == 1
    assert endpoints_u2[0][2] == "Ep2"
    
    # User 1 tries to delete User 2's endpoint (Ep2): should fail with 403 Forbidden
    response = client.delete(f"/endpoints/{ep2_id}", headers=user1_h)
    assert response.status_code == 403
    
    # User 1 tries to read User 2's endpoint (Ep2): should fail with 403
    response = client.get(f"/endpoints/{ep2_id}", headers=user1_h)
    assert response.status_code == 403
    
    # User 1 reads their own endpoint (Ep1): should pass
    response = client.get(f"/endpoints/{ep1_id}", headers=user1_h)
    assert response.status_code == 200
    
    # User 1 tries to edit User 2's endpoint: should fail with 403
    response = client.put(
        f"/endpoints/{ep2_id}?company_id=2&endpoint_name=Ep2Mod&endpoint_url=https://httpbin.org/status/200&frequency_seconds=60&method=GET",
        headers=user1_h
    )
    assert response.status_code == 403
    
    # Get non-existent endpoint
    response = client.get("/endpoints/99999", headers=admin_h)
    assert response.status_code == 404
    
    # Get non-existent token
    response = client.get("/tokens/99999", headers=admin_h)
    assert response.status_code == 404
    
    # Get non-existent chain
    response = client.get("/probe_chains/99999", headers=admin_h)
    assert response.status_code == 404
    
    # Get non-existent step
    response = client.get("/probe_chain_steps/99999", headers=admin_h)
    assert response.status_code == 404

def test_step_parameter_validations(client, clean_db):
    admin_h = get_auth_headers(client, "admin", "admin123")
    
    # Create chain
    response = client.post("/probe_chains?company_id=1&chain_name=Chain1&frequency_seconds=60&enabled=true", headers=admin_h)
    assert response.status_code == 200
    chain_id = client.get("/probe_chains", headers=admin_h).json()[0][0]
    
    # Create Endpoint
    response = client.post(
        "/endpoints?company_id=1&endpoint_name=Ep1&endpoint_url=https://httpbin.org/get&frequency_seconds=60&method=GET",
        headers=admin_h
    )
    ep_id = client.get("/endpoints", headers=admin_h).json()[0][0]
    
    # Validation 1: step_number < 1 should get 400 Bad Request
    response = client.post(
        f"/probe_chain_steps?chain_id={chain_id}&step_number=0&endpoint_id={ep_id}",
        headers=admin_h
    )
    assert response.status_code == 400
    assert "at least 1" in response.json()["detail"]
    
    # Add valid step 1
    response = client.post(
        f"/probe_chain_steps?chain_id={chain_id}&step_number=1&endpoint_id={ep_id}",
        headers=admin_h
    )
    assert response.status_code == 200
    
    # Validation 2: duplicate step_number should get 400 Bad Request
    response = client.post(
        f"/probe_chain_steps?chain_id={chain_id}&step_number=1&endpoint_id={ep_id}",
        headers=admin_h
    )
    assert response.status_code == 400
    assert "already exists" in response.json()["detail"].lower()

def test_company_api_crud(client, clean_db):
    admin_h = get_auth_headers(client, "admin", "admin123")
    
    # Create Company
    response = client.post("/companies?name=CompanyAPI", headers=admin_h)
    assert response.status_code == 200
    
    # Get Companies
    companies = client.get("/companies", headers=admin_h).json()
    comp = next((c for c in companies if c["name"] == "CompanyAPI"), None)
    assert comp is not None
    comp_id = comp["id"]
    
    # Get single Company
    response = client.get(f"/companies/{comp_id}", headers=admin_h)
    assert response.status_code == 200
    assert response.json()["name"] == "CompanyAPI"
    
    # Update Company
    response = client.put(f"/companies/{comp_id}?name=CompanyAPIMod", headers=admin_h)
    assert response.status_code == 200
    assert client.get(f"/companies/{comp_id}", headers=admin_h).json()["name"] == "CompanyAPIMod"
    
    # Delete Company
    response = client.delete(f"/companies/{comp_id}", headers=admin_h)
    assert response.status_code == 200
    assert client.get(f"/companies/{comp_id}", headers=admin_h).status_code == 404

def test_token_api_crud(client, clean_db):
    admin_h = get_auth_headers(client, "admin", "admin123")
    
    # Create Token
    response = client.post(
        "/tokens?company_id=1&token_name=ApiToken&auth_type=bearer&encrypted_token=raw-token",
        headers=admin_h
    )
    assert response.status_code == 200
    
    # Get Tokens
    tokens = client.get("/tokens", headers=admin_h).json()
    assert len(tokens) > 0
    token_id = tokens[0][0]
    
    # Update Token
    response = client.put(
        f"/tokens/{token_id}?company_id=1&token_name=ApiTokenMod&auth_type=bearer&encrypted_token=new-token",
        headers=admin_h
    )
    assert response.status_code == 200
    
    # Delete Token
    response = client.delete(f"/tokens/{token_id}", headers=admin_h)
    assert response.status_code == 200

def test_probe_chains_and_steps_api_crud(client, clean_db):
    admin_h = get_auth_headers(client, "admin", "admin123")
    
    # Create chain
    response = client.post("/probe_chains?company_id=1&chain_name=ChainCRUD&frequency_seconds=30&enabled=true", headers=admin_h)
    assert response.status_code == 200
    
    chains = client.get("/probe_chains", headers=admin_h).json()
    assert len(chains) > 0
    chain_id = chains[0][0]
    
    # Get chain by id
    response = client.get(f"/probe_chains/{chain_id}", headers=admin_h)
    assert response.status_code == 200
    
    # Update chain
    response = client.put(f"/probe_chains/{chain_id}?company_id=1&chain_name=ChainCRUDMod&frequency_seconds=60&enabled=false", headers=admin_h)
    assert response.status_code == 200
    
    # Create Endpoint
    response = client.post(
        "/endpoints?company_id=1&endpoint_name=ChainEp&endpoint_url=https://httpbin.org/get&frequency_seconds=60&method=GET",
        headers=admin_h
    )
    ep_id = client.get("/endpoints", headers=admin_h).json()[0][0]
    
    # Create Step
    response = client.post(f"/probe_chain_steps?chain_id={chain_id}&step_number=1&endpoint_id={ep_id}", headers=admin_h)
    assert response.status_code == 200
    
    steps = client.get(f"/probe_chains/{chain_id}/steps", headers=admin_h).json()
    assert len(steps) == 1
    step_id = steps[0][0]
    
    # Get Step by id
    response = client.get(f"/probe_chain_steps/{step_id}", headers=admin_h)
    assert response.status_code == 200
    
    # Update Step
    response = client.put(f"/probe_chain_steps/{step_id}?chain_id={chain_id}&step_number=2&endpoint_id={ep_id}&extract_json_path=$.key&store_as=var", headers=admin_h)
    assert response.status_code == 200
    
    # Delete Step
    response = client.delete(f"/probe_chain_steps/{step_id}", headers=admin_h)
    assert response.status_code == 200
    
    # Delete Chain
    response = client.delete(f"/probe_chains/{chain_id}", headers=admin_h)
    assert response.status_code == 200

from unittest.mock import patch

@patch("api.get_weekly_sla_report_data")
def test_audit_logs_and_sla_report_api(mock_get_sla, client, clean_db):
    mock_get_sla.return_value = [
        {
            "company_name": "Test Company A",
            "endpoint_name": "Ep1",
            "uptime_pct": 99.5,
            "avg_latency": 150.2,
            "max_latency": 320.0
        }
    ]
    admin_h = get_auth_headers(client, "admin", "admin123")
    
    # Read Audit Logs
    response = client.get("/audit-logs", headers=admin_h)
    assert response.status_code == 200
    assert isinstance(response.json(), list)
    
    # Read Audit Logs with scoped user (applies filter)
    user_h = get_auth_headers(client, "user1", "user123")
    response = client.get("/audit-logs", headers=user_h)
    assert response.status_code == 200
    
    # Download SLA PDF report (authenticated)
    response = client.get("/sla-report/download", headers=admin_h)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    
    # Download SLA PDF report (unauthenticated)
    client.cookies.clear()
    response = client.get("/sla-report/download")
    assert response.status_code == 401

def test_miscellaneous_api_routes(client, clean_db):
    admin_h = get_auth_headers(client, "admin", "admin123")
    
    # Serve UI root
    response = client.get("/")
    assert response.status_code == 200
    
    # Serve robots.txt
    response = client.get("/robots.txt")
    assert response.status_code == 200
    assert "User-agent" in response.text
    
    # Logout API
    response = client.post("/logout")
    assert response.status_code == 200
    
    # Create duplicate company
    response = client.post("/companies?name=CompanyAPI", headers=admin_h)
    assert response.status_code == 200
    response = client.post("/companies?name=CompanyAPI", headers=admin_h)
    assert response.status_code == 400  # duplicate should fail
    
    # Delete non-existent company
    response = client.delete("/companies/99999", headers=admin_h)
    assert response.status_code == 404
    
    # Delete non-existent endpoint
    response = client.delete("/endpoints/99999", headers=admin_h)
    assert response.status_code == 404
    
    # Delete non-existent token
    response = client.delete("/tokens/99999", headers=admin_h)
    assert response.status_code == 404
    
    # Delete non-existent chain
    response = client.delete("/probe_chains/99999", headers=admin_h)
    assert response.status_code == 404
    
    # Delete non-existent step
    response = client.delete("/probe_chain_steps/99999", headers=admin_h)
    assert response.status_code == 404


