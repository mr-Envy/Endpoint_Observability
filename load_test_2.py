from database import initialize_database, create_company, bulk_create_endpoints, get_companies, get_connection
import sqlite3

def count_endpoints():
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT COUNT(*) FROM endpoints;")
    result = cursor.fetchall()
    connection.close()
    return result[0][0]

def create_real_test_data():
    initialize_database()
    companies = [
        "Google",
        "GitHub",
        "HTTPBin",
        "EnvyOps",
        "Microsoft"
    ]

    for company in companies:
        try:
            create_company(company)
        except sqlite3.IntegrityError:
            pass

    company_map = {}
    for company in get_companies():
        company_map[company[1]] = company[0]

    # Real-world and local service endpoints
    endpoints_to_create = [
        # Google
        (company_map["Google"], "Google Search Gateway", "https://www.google.com", 15, "GET", "{}", "", 5, "none", None, 1),
        (company_map["Google"], "Google Public DNS API", "https://dns.google/resolve?name=google.com", 30, "GET", "{}", "", 5, "none", None, 1),
        
        # GitHub
        (company_map["GitHub"], "GitHub Status Portal", "https://www.githubstatus.com", 60, "GET", "{}", "", 5, "none", None, 1),
        (company_map["GitHub"], "GitHub API Zen", "https://api.github.com/zen", 20, "GET", '{"User-Agent": "EnvyOps-Monitor"}', "", 5, "none", None, 1),
        
        # HTTPBin
        (company_map["HTTPBin"], "HTTPBin Mock JSON API", "https://httpbin.org/json", 15, "GET", "{}", "", 5, "none", None, 1),
        (company_map["HTTPBin"], "HTTPBin IP Address resolver", "https://httpbin.org/ip", 30, "GET", "{}", "", 5, "none", None, 1),
        (company_map["HTTPBin"], "HTTPBin Latency Delay simulator", "https://httpbin.org/delay/1", 45, "GET", "{}", "", 5, "none", None, 1),
        
        # EnvyOps
        (company_map["EnvyOps"], "Internal API Health", "http://api:8001/endpoints", 10, "GET", "{}", "", 5, "none", None, 1),
        (company_map["EnvyOps"], "Prometheus Metric Scraper", "http://prometheus:9090/metrics", 15, "GET", "{}", "", 5, "none", None, 1),
        (company_map["EnvyOps"], "Local Service Target 1", "http://target1:8002/health", 5, "GET", "{}", "", 5, "none", None, 1),
        (company_map["EnvyOps"], "Local Service Target 2", "http://target2:8002/health", 5, "GET", "{}", "", 5, "none", None, 1),
        
        # Microsoft
        (company_map["Microsoft"], "Bing Search Gateway", "https://www.bing.com", 30, "GET", "{}", "", 5, "none", None, 1),
        (company_map["Microsoft"], "Office 365 Portal", "https://portal.office.com", 60, "GET", "{}", "", 5, "none", None, 1),
    ]

    # Clear existing mock endpoints first to make it clean
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("DELETE FROM endpoints;")
    connection.commit()
    connection.close()

    if endpoints_to_create:
        bulk_create_endpoints(endpoints_to_create)

if __name__ == "__main__":
    create_real_test_data()
    print(f"Total endpoints loaded: {count_endpoints()}")
