USE resqai;

-- 1. Shivamogga Landslides Table
-- Mirrors the main landslides table but specific to Shivamogga.
CREATE TABLE IF NOT EXISTS shivamogga_landslides (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    
    -- Source Information
    source VARCHAR(50) NOT NULL DEFAULT 'GSI_Bharatlas',
    source_record_id VARCHAR(100) NOT NULL UNIQUE, -- Maps to SLIDE_NO (Prevents duplicates)
    
    -- Location Data
    latitude DECIMAL(10,7) NOT NULL,
    longitude DECIMAL(10,7) NOT NULL,
    state VARCHAR(100),
    district VARCHAR(100), -- Will store the original spelling (e.g., Shivamoga, Shimoga)
    location_name VARCHAR(255), 
    toposheet VARCHAR(50),
    
    -- Classification & Impact
    activity VARCHAR(50),
    style VARCHAR(50),
    slide_type VARCHAR(100), 
    material_type VARCHAR(100),
    triggering_factor VARCHAR(100), 
    geology VARCHAR(255),
    
    -- Dimensions & Metrics
    depth_m DECIMAL(8,2), 
    length_m DECIMAL(10,2), 
    width_m DECIMAL(10,2), 
    height_m DECIMAL(10,2), 
    area_sqm DECIMAL(12,2), 
    volume_cum DECIMAL(12,2), 
    
    -- Metadata
    citation TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    
    INDEX idx_shivamogga_location (latitude, longitude),
    INDEX idx_shivamogga_district (district),
    INDEX idx_shivamogga_location_name (location_name)
);

-- 2. Shivamogga OSM Hospitals Table
-- Extracted from karnataka.pbf using Pyrosm.
CREATE TABLE IF NOT EXISTS shivamogga_osm_hospitals (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    
    osm_id VARCHAR(50) NOT NULL UNIQUE, -- Prevents duplicate OSM places
    name VARCHAR(255),
    
    latitude DECIMAL(10,7) NOT NULL,
    longitude DECIMAL(10,7) NOT NULL,
    
    amenity VARCHAR(50), 
    healthcare VARCHAR(50),
    address TEXT,
    
    -- Store raw OSM tags as JSON for flexibility
    raw_tags JSON,
    
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    
    INDEX idx_shivamogga_hosp_location (latitude, longitude)
);