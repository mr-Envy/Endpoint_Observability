# Zero-Knowledge Self-Study Guide: How to Build This Platform From Scratch

Welcome! If you feel like the AI did the heavy lifting and you wouldn't know how to start this project again from a blank screen, **this guide is for you**. 

We will explain every concept using real-world analogies, break down the logic behind the engineering decisions, and show you exactly how the code works line-by-line. By the end of this guide, you will understand the platform well enough to build it yourself and explain it to any interviewer.

---

## Part 1: The Mental Models (Programming for Beginners)

Before looking at code, let's understand the core building blocks:

### 1. Variables: The Cardboard Boxes
Think of a **variable** as a cardboard box with a label on it. You put a value inside the box, and whenever you use the label, Python looks inside the box to read the value.
```python
# We create a box labeled "timeout_limit" and put the number 5 inside it.
timeout_limit = 5
```

### 2. Functions: The Kitchen Recipes
A **function** is a recipe. It's a set of instructions that you write once, give a name, and can reuse as many times as you want.
```python
# "def" means we are defining a recipe named "calculate_double"
def calculate_double(number):
    return number * 2

# We call the recipe and pass it the number 4
result = calculate_double(4)  # result is now 8
```

### 3. APIs: The Restaurant Waiter
An **API** (Application Programming Interface) is like a waiter in a restaurant. 
- You (the client/frontend UI) sit at a table and look at the menu.
- You tell the waiter (API) what you want: *"I want to add a new endpoint to monitor."*
- The waiter takes your request to the kitchen (FastAPI backend and database), gets the food (processes the request), and brings it back to you: *"Here is a 200 OK success message."*

### 4. Databases: SQLite vs. TimescaleDB
- **SQLite** is like an **Excel Spreadsheet file** stored on your hard drive. It is excellent for storing simple, structured lists (like a list of users, passwords, and target website URLs). It's small, fast for single lookups, and requires zero installation.
- **TimescaleDB** is like a **giant logbook in a shipping warehouse**. Every second, thousands of items are logged. A regular spreadsheet would crash under this load. TimescaleDB partitions this logbook by time, making it incredibly fast to write new telemetry logs and query historical averages (SLA reports).

### 5. Synchronous vs. Asynchronous (The Coffee Shop Analogy)
- **Synchronous**: You walk into a coffee shop, order, and the barista makes your drink while the line of 100 people behind you waits. If your drink takes 5 minutes, the line doesn't move.
- **Asynchronous (`async/await`)**: You walk in, order, get a buzzer, and stand to the side. The barista immediately takes the next person's order. When your buzzer goes off, you pick up your drink. In `app.py`, this allows us to probe 100 websites at the same time without waiting for each one to finish first.

---

## Part 2: Phase-by-Phase Construction & Coding Tutorials

Here is how you build the platform from scratch, step-by-step.

### Phase 1: The Minimum Viable Probe
*The Goal: Write a Python script that checks if a list of websites is online.*

#### The Logic
We need to measure how fast a website responds (latency). To do this:
1. Capture the current time.
2. Send an HTTP request (a network handshake) to the website.
3. Capture the time when the response comes back.
4. Subtract the start time from the end time to get the latency in milliseconds.

#### The Code (`app.py` - Phase 1)
```python
import asyncio
import time
import httpx  # A library that lets Python make web requests

async def probe_url(url: str):
    # 1. Start the stopwatch
    start_time = time.monotonic()
    
    # 2. Rationale: Use an async HTTP client to make the network request
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(url, timeout=5)
            # 3. Stop the stopwatch
            latency = (time.monotonic() - start_time) * 1000
            print(f"Success! {url} responded in {latency:.1f}ms with code {response.status_code}")
        except Exception as e:
            # Rationale: If the network is down, the request fails. We catch that error here.
            print(f"Failed to check {url}: {e}")

# Run the probe
asyncio.run(probe_url("https://dns.google/"))
```

---

### Phase 2: The Configuration Store
*The Goal: Let users add and delete targets dynamically using a database.*

#### The Logic
We don't want to hardcode website URLs inside our scripts. Instead, we want to store them in a database so they persist even if our scripts are shut down. We will use a database library called `sqlite3` which is built into Python.

#### The Code (`database.py` - Phase 2)
```python
import sqlite3

def create_db_table():
    # 1. Connect to the SQLite file (creates it if missing)
    connection = sqlite3.connect("app.db")
    cursor = connection.cursor()
    
    # 2. Rationale: Create the schema to hold our targets
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS targets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT,
            url TEXT
        )
    """)
    connection.commit()
    connection.close()

def add_target(company: str, url: str):
    # Rationale: Standard SQL command to insert data safely.
    # We use "?" placeholders to protect against SQL Injection hacks.
    connection = sqlite3.connect("app.db")
    cursor = connection.cursor()
    cursor.execute("INSERT INTO targets (company_name, url) VALUES (?, ?)", (company, url))
    connection.commit()
    connection.close()
```

---

### Phase 3: The Ingestion Buffer (Redis Streams)
*The Goal: Decouple check operations from database writes to prevent performance bottlenecks.*

#### The Logic
Writing directly to a hard drive database (like SQLite or Postgres) on every single check takes time. If we are checking 1,000 websites every second, the database won't keep up, causing the app to freeze.
To solve this:
1. The Probe Engine checks the website, formats the result into a light message, and throws it into **Redis** (which runs in-memory and is extremely fast).
2. A separate **Consumer Worker** reads messages from Redis in batches (e.g. 500 at a time) and performs a **bulk insert** into TimescaleDB.

#### The Ingestion Pipeline Code
```python
# app.py (Publishing to Redis Stream)
import redis
r = redis.Redis(host="localhost", port=6379)

def send_to_queue(url, latency):
    # "xadd" adds a message to the "probe_results" stream queue
    r.xadd("probe_results", {"url": url, "latency": latency})

# api.py (Consuming from Redis Stream in batches)
def read_queue_batch():
    # "xread" reads up to 1000 messages from the queue
    messages = r.xread({"probe_results": "0"}, count=1000, block=2000)
    # Bulk insert the gathered data into TimescaleDB here...
```

---

### Phase 4: Chaining & Authentication
*The Goal: Run sequenced multi-step calls and protect data boundaries.*

#### The Logic for Sequenced Probes
Some endpoints require authentication tokens. You cannot call `GET /user-profile` without first calling `POST /login` to obtain an access token.
1. Call Step 1 (the login endpoint).
2. Read the response. We use a library called `jsonpath-ng` to search the response payload for a token field (e.g., `$.access_token`).
3. Save that token in our memory context.
4. Substitute the token into Step 2's request headers: `Authorization: Bearer {{token}}`.

#### The Logic for JWT Session Scoping
We cannot let "Company A" view "Company B's" API tokens or performance logs.
1. When a user logs in, we generate a signed string called a **JWT token** containing their user info (username and company ID).
2. We place this token inside an **HTTP-only cookie** in their browser.
3. Every time they visit a page or make an API request, the backend reads the cookie, decodes the JWT, and verifies their identity.
4. If they try to request details for endpoint `ID 5`, the backend queries SQLite: `SELECT * FROM endpoints WHERE id = 5`. It verifies if `endpoint.company_id == user.company_id`. If they don't match, it returns a `403 Forbidden` error.

---

### Phase 5: Verification & Deployments
*The Goal: Write automated tests and configure canary rollouts.*

#### The Logic for Automated Testing
How do we know our code isn't broken? We write **unit tests**.
A unit test is a separate script that acts like a fake user. It calls our login APIs, tries to read data, and asserts that the server responds with the expected status codes. If a developer breaks the login logic in the future, running the tests will immediately alert them.

#### The Logic for Blue-Green Deployments
We want to upgrade our API server without causing downtime.
- **Blue Environment**: The currently active server handling live users on port 8000.
- **Green Environment**: The new version of the code we want to deploy, running on an isolated port (8002).
- **Health Verification**: We run a script that sends test HTTP requests to the Green server.
  - If Green responds with `200 OK` (healthy), we update our router to direct live users to Green, and shut down Blue.
  - If Green fails or crashes, the script immediately runs **Auto-Rollback** (shutting down Green and keeping Blue active), ensuring users never experience an outage.

---

## Part 4: Mental Models for Debugging (Troubleshooting)

When your code doesn't work, don't panic! Follow this structured guide to find the bug:

### 1. Read the Stack Trace (Traceback)
When Python crashes, it prints a traceback. **Look at the very last line first**. It tells you exactly *what* went wrong:
- `ModuleNotFoundError`: You forgot to install a library. Run `pip install <library_name>`.
- `KeyError`: You tried to read a field from a dictionary/JSON that doesn't exist. Check if you misspelled the key.
- `SyntaxError`: You missed a colon `:`, quote, or parenthesis.

### 2. Add Print Statements
If a function isn't behaving as expected, print the values of variables to the console:
```python
def calculate_uptime(success_probes, total_probes):
    print(f"DEBUG: Success={success_probes}, Total={total_probes}")
    return (success_probes / total_probes) * 100
```
This lets you check the variables live during execution!
