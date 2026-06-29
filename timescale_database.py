from psycopg2.pool import SimpleConnectionPool
from psycopg2.extras import execute_values

db_pool = None

probe_buffer = []
BUFFER_SIZE = 10000

def initialize_pool():
    global db_pool

    db_pool = SimpleConnectionPool(
        5,
        50,
        host="timescaledb",
        port=5432,
        database="observability",
        user="postgres",
        password="postgres"
    )


def get_connection():
    return db_pool.getconn()

def release_connection(connection):
    db_pool.putconn(connection)


def refresh_materialized_views():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "REFRESH MATERIALIZED VIEW hourly_latency;"
        )

        cursor.execute(
            "REFRESH MATERIALIZED VIEW company_error_counts;"
        )

        connection.commit()

    finally:
        release_connection(connection)


def drop_table():
    try:
        connection=get_connection()
        cursor=connection.cursor()

        cursor.execute(
            """
            DROP TABLE probe_results CASCADE;
            """
            )
        connection.commit()
    finally:
        release_connection(connection)

def initialize_database():
    connection=get_connection()
    try:
        cursor=connection.cursor()

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS probe_results(
            id BIGSERIAL,
            company_name TEXT NOT NULL,
            endpoint_name TEXT NOT NULL,
            status_code INTEGER,
            latency_ms DOUBLE PRECISION,
            payload_size BIGINT,
            created_at TIMESTAMPTZ DEFAULT NOW())
            """
            )
        connection.commit()
        
    finally:
        release_connection(connection)

def create_hypertable():
    try:
        connection=get_connection()
        cursor=connection.cursor()

        cursor.execute(
        """
        SELECT create_hypertable(
        'probe_results',
        'created_at',
        if_not_exists=>TRUE
        );
        """
        )
        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_probe_created_at
        ON probe_results(created_at DESC);
        """)

        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_probe_company
        ON probe_results(company_name);
        """)

        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_probe_endpoint
        ON probe_results(endpoint_name);
        """)

        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_probe_company_endpoint
        ON probe_results(company_name, endpoint_name);
        """)
        connection.commit()
        
    finally:
        release_connection(connection)

def create_continuous_aggregate():
    try:
        connection=get_connection()
        cursor=connection.cursor()

        cursor.execute(
        """
        CREATE MATERIALIZED VIEW IF NOT EXISTS minute_metrics
        WITH (timescaledb.continuous) AS
        SELECT
            time_bucket('1 minute',created_at) AS bucket,
            company_name,
            endpoint_name,
            COUNT(*) AS request_count,
            AVG(latency_ms) as avg_latency,
            MAX(latency_ms) as max_latency

        FROM probe_results
        GROUP BY bucket,company_name,endpoint_name
        WITH NO DATA;
        """
        )
        try:
            cursor.execute("""
            SELECT add_continuous_aggregate_policy(
            'minute_metrics',
            start_offset => INTERVAL '1 hour',
            end_offset   => INTERVAL '1 minute',
            schedule_interval => INTERVAL '1 minute'
            );
            """
            )
        except Exception:
            pass
        connection.commit()
        
    finally:
        release_connection(connection)

def flush_probe_buffer():
    global probe_buffer

    if not probe_buffer:
        return

    connection = get_connection()

    try:
        cursor = connection.cursor()

        rows = probe_buffer
        probe_buffer = []

        execute_values(
            cursor,
            """
            INSERT INTO probe_results(
                company_name,
                endpoint_name,
                status_code,
                latency_ms,
                payload_size
            )
            VALUES %s
            """,
            rows
        )

        connection.commit()

    finally:
        release_connection(connection)

def insert_probe_result_buffered(company_name,endpoint_name,status_code,latency_ms,payload_size):
    probe_buffer.append((company_name,endpoint_name,status_code,latency_ms,payload_size))

    if len(probe_buffer) >= BUFFER_SIZE:
        flush_probe_buffer()

def create_hourly_latency_view():
    try:
        connection=get_connection()
        cursor=connection.cursor()

        cursor.execute(
            """
        CREATE MATERIALIZED VIEW IF NOT EXISTS hourly_latency AS
        SELECT
            time_bucket('1 hour',created_at) AS bucket,
            company_name,
            endpoint_name,

            percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_latency
        FROM probe_results
        GROUP BY bucket, company_name, endpoint_name;
        """
        )

        connection.commit()
        
    finally:
        release_connection(connection)

def create_error_counts_view():
    try:
        connection=get_connection()
        cursor=connection.cursor()

        cursor.execute(
            """
        CREATE MATERIALIZED VIEW IF NOT EXISTS company_error_counts AS
        SELECT
            company_name,
            COUNT(*) FILTER (WHERE status_code >= 400 AND status_code < 500) AS errors_4xx,
            COUNT(*) FILTER (WHERE status_code >= 500) AS errors_5xx
        FROM probe_results
        GROUP BY company_name;
        """
        )

        connection.commit()
        
    finally:
        release_connection(connection)

def create_prepared_queries():
    try:
        connection=get_connection()
        cursor=connection.cursor()
        cursor.execute("""
        CREATE OR REPLACE VIEW top_slow_endpoints AS
        SELECT
            company_name,
            endpoint_name,
            AVG(latency_ms) AS avg_latency
        FROM probe_results
        GROUP BY company_name, endpoint_name
        ORDER BY avg_latency DESC;
        """)

        cursor.execute("""
        CREATE OR REPLACE VIEW company_request_counts AS
        SELECT
            company_name,
            COUNT(*) AS total_requests
        FROM probe_results
        GROUP BY company_name;
        """)

        cursor.execute("""
        CREATE OR REPLACE VIEW endpoint_availability AS
        SELECT
            company_name,
            endpoint_name,
            ROUND(
                100.0 * SUM(
                    CASE WHEN status_code < 400 THEN 1 ELSE 0 END
                ) / COUNT(*),
                2
            ) AS availability_percent
        FROM probe_results
        GROUP BY company_name, endpoint_name;
        """)
        connection.commit()
    finally:
        release_connection(connection)

if __name__=="__main__":
    initialize_pool()

    initialize_database()
    create_hypertable()
    create_continuous_aggregate()
    create_hourly_latency_view()
    create_error_counts_view()

    print("TimescaleDB setup complete")