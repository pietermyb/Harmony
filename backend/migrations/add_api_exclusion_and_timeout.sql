-- Migration: Add api_exclude_endpoints and api_timeout to vaults table
-- Date: 2026-02-19
-- Description: Adds support for excluding specific API endpoints and configuring timeout

-- Add api_exclude_endpoints column (array of text, default empty)
ALTER TABLE vaults 
ADD COLUMN IF NOT EXISTS api_exclude_endpoints TEXT[] DEFAULT '{}';

-- Add api_timeout column (float, default 30.0 seconds)
ALTER TABLE vaults 
ADD COLUMN IF NOT EXISTS api_timeout REAL DEFAULT 30.0;

-- Update existing API vaults to have the default values
UPDATE vaults 
SET api_exclude_endpoints = '{}', api_timeout = 30.0
WHERE api_exclude_endpoints IS NULL OR api_timeout IS NULL;
