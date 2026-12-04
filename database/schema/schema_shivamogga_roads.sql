USE resqai;

-- 1. Road Nodes Table
-- Stores the intersection points (lat/lon) of the road network.
CREATE TABLE IF NOT EXISTS shivamogga_road_nodes (
    node_id VARCHAR(50) NOT NULL PRIMARY KEY, -- OSM Node ID (e.g., '123456789')
    latitude DECIMAL(10,7) NOT NULL,
    longitude DECIMAL(10,7) NOT NULL,
    
    -- Spatial index for fast nearest-node lookups
    INDEX idx_road_node_location (latitude, longitude)
);

-- 2. Road Edges Table
-- Stores the actual road segments connecting the nodes.
CREATE TABLE IF NOT EXISTS shivamogga_road_edges (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    from_node VARCHAR(50) NOT NULL,
    to_node VARCHAR(50) NOT NULL,
    
    distance_km DECIMAL(10,3) NOT NULL,
    travel_time_min DECIMAL(10,3) NOT NULL,
    
    -- OSM way ID (used for blocking roads later)
    road_id VARCHAR(100), 
    
    -- Store the actual road curve as a JSON array of [lat, lon] points
    -- This is what Leaflet will use to draw the polyline
    geometry JSON, 
    
    -- Indexes for fast A* graph loading
    INDEX idx_edge_from (from_node),
    INDEX idx_edge_to (to_node),
    INDEX idx_edge_road (road_id),
    
    -- Foreign keys to ensure data integrity
    FOREIGN KEY (from_node) REFERENCES shivamogga_road_nodes(node_id) ON DELETE CASCADE,
    FOREIGN KEY (to_node) REFERENCES shivamogga_road_nodes(node_id) ON DELETE CASCADE
);