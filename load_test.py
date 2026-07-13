from database import create_company
from database import bulk_create_endpoints
from database import get_companies
from database import get_connection
import sqlite3

def count_endpoints():
    connection=get_connection()
    cursor=connection.cursor()

    cursor.execute(
        """
        SELECT COUNT(*) FROM endpoints;
        """
    )
    result=cursor.fetchall()
    connection.close()
    return result

def create_load_test_data():

    companies = [
    "Health",
    "Small",
    "Medium",
    "Large",
    "Slow"
    ]

    for company in companies:
        try:
            create_company(company)
        except sqlite3.IntegrityError:
            pass

    company_map = {}

    for company in get_companies():
        company_map[company[1]] = company[0]

    targets = [
    "target1",
    "target2",
    "target3",
    "target4",
    "target5"
    ]

    endpoint_types = [
    ("Health", "/health"),
    ("Small", "/small"),
    ("Medium", "/medium"),
    ("Large", "/large")
    ]

    endpoints_to_create = []

    for i in range(100):

        company_name, path = endpoint_types[i % len(endpoint_types)]

        target = targets[
            (i // len(endpoint_types))
            % len(targets)
        ]

        endpoint_url = (
            f"http://{target}:8002{path}"
        )

        endpoints_to_create.append((
            company_map[company_name],
            f"load_test_{i}",
            endpoint_url,
            1,
            "GET",
            "{}",
            "",
            5,
            "none",
            None,
            1
        ))

    if endpoints_to_create:
        bulk_create_endpoints(endpoints_to_create)

if __name__ == "__main__":
    create_load_test_data()
    print(count_endpoints())