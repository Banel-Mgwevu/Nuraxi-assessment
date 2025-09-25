-- PostgreSQL initialization script for Nuraxi
-- This script runs automatically when the PostgreSQL container starts

-- Enable useful extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";

-- Create optimized indexes after table creation
-- Note: Tables are created by SQLAlchemy, this adds additional optimizations

-- Set timezone to UTC for consistency
SET timezone = 'UTC';

-- Create a monitoring user (optional, for production monitoring)
-- CREATE USER nuraxi_monitor WITH PASSWORD 'monitor_password';
-- GRANT CONNECT ON DATABASE nuraxi TO nuraxi_monitor;
-- GRANT USAGE ON SCHEMA public TO nuraxi_monitor;
-- GRANT SELECT ON ALL TABLES IN SCHEMA public TO nuraxi_monitor;

-- Performance tuning for analytics workload
ALTER DATABASE nuraxi SET work_mem = '32MB';
ALTER DATABASE nuraxi SET maintenance_work_mem = '256MB';
ALTER DATABASE nuraxi SET effective_io_concurrency = 2;
ALTER DATABASE nuraxi SET random_page_cost = 1.1;

-- Log slow queries (for development)
ALTER DATABASE nuraxi SET log_min_duration_statement = 1000;
ALTER DATABASE nuraxi SET log_statement_stats = on;

-- Create a function to generate test data (development only)
CREATE OR REPLACE FUNCTION generate_test_events(
    p_user_id UUID,
    p_start_date DATE DEFAULT CURRENT_DATE - INTERVAL '30 days',
    p_end_date DATE DEFAULT CURRENT_DATE,
    p_events_per_day INTEGER DEFAULT 10
) 
RETURNS INTEGER AS $$
DECLARE
    current_date DATE;
    event_count INTEGER := 0;
    event_types TEXT[] := ARRAY['heart_rate', 'steps', 'sleep'];
    event_type TEXT;
    event_value NUMERIC;
    event_hour INTEGER;
BEGIN
    current_date := p_start_date;
    
    WHILE current_date <= p_end_date LOOP
        FOR i IN 1..p_events_per_day LOOP
            -- Select random event type
            event_type := event_types[1 + (RANDOM() * 2)::INTEGER];
            event_hour := 6 + (RANDOM() * 16)::INTEGER; -- Between 6 AM and 10 PM
            
            -- Generate realistic values based on event type
            CASE event_type
                WHEN 'heart_rate' THEN
                    event_value := 60 + (RANDOM() * 40)::NUMERIC; -- 60-100 BPM
                WHEN 'steps' THEN
                    event_value := (RANDOM() * 2000 + 500)::NUMERIC; -- 500-2500 steps per reading
                WHEN 'sleep' THEN
                    event_value := (RANDOM() * 120 + 30)::NUMERIC; -- 30-150 minutes per sleep segment
            END CASE;
            
            -- Insert the event (assuming events table exists)
            INSERT INTO events (user_id, timestamp, event_type, value)
            SELECT p_user_id, 
                   current_date + (event_hour || ' hours')::INTERVAL + (RANDOM() * 3600 || ' seconds')::INTERVAL,
                   event_type,
                   event_value
            WHERE EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'events');
            
            event_count := event_count + 1;
        END LOOP;
        
        current_date := current_date + INTERVAL '1 day';
    END LOOP;
    
    RETURN event_count;
END;
$$ LANGUAGE plpgsql;

-- Create a function to clean up old test data
CREATE OR REPLACE FUNCTION cleanup_test_data(days_to_keep INTEGER DEFAULT 30)
RETURNS INTEGER AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    DELETE FROM events 
    WHERE timestamp < CURRENT_DATE - (days_to_keep || ' days')::INTERVAL
    AND user_id::TEXT LIKE '00000000-%'; -- Only delete test UUIDs
    
    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    RETURN deleted_count;
END;
$$ LANGUAGE plpgsql;

-- Log initialization completion
DO $$ 
BEGIN 
    RAISE NOTICE 'Nuraxi PostgreSQL database initialized successfully at %', NOW();
END $$;