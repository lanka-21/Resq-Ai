"""
DIAGNOSTIC ONLY - DO NOT MODIFY MYSQL
Compares the current database road graph with a proposed in-memory graph 
built from karnataka.pbf using driving+service, buffered boundary, 
and strict OSM tag inspection.
"""

import math
import time
from collections import Counter
import networkx as nx
from pyrosm import OSM
from shapely.geometry import Point
from database.connection import get_connection

PBF_FILE = "karnataka.pbf"
THRESHOLD_M = 500.0  # 500 meters for landslide snapping check

def haversine_distance_m(lat1, lon1, lat2, lon2):
    R = 6371000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = math.sin(delta_phi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(delta_lambda/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def get_landslides():
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT latitude, longitude FROM shivamogga_landslides")
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

def check_connectivity_and_components(nodes_dict, edges_list, landslides, graph_name):
    print(f"\n--- Analyzing {graph_name} ---")
    print(f"Nodes: {len(nodes_dict)}, Edges: {len(edges_list)}")
    
    G = nx.DiGraph()
    for nid in nodes_dict:
        G.add_node(nid)
    for u, v in edges_list:
        if u in nodes_dict and v in nodes_dict:
            G.add_edge(u, v)

    wcc = list(nx.weakly_connected_components(G))
    scc = list(nx.strongly_connected_components(G))
    print(f"Weakly Connected Components (WCC): {len(wcc)}")
    print(f"Strongly Connected Components (SCC): {len(scc)}")

    largest_scc_size = max(len(c) for c in scc) if scc else 0
    print(f"Largest SCC size: {largest_scc_size} nodes ({(largest_scc_size/len(nodes_dict))*100:.1f}% of graph)")

    reachable_count = 0
    nearest_distances = []

    for ls in landslides:
        lat, lon = float(ls['latitude']), float(ls['longitude'])
        min_dist = float('inf')
        
        for nid, (n_lat, n_lon) in nodes_dict.items():
            dist = haversine_distance_m(lat, lon, n_lat, n_lon)
            if dist < min_dist:
                min_dist = dist
                
        nearest_distances.append(min_dist)
        if min_dist <= THRESHOLD_M:
            reachable_count += 1

    print(f"Landslides mapped within {THRESHOLD_M}m: {reachable_count} / {len(landslides)}")
    if nearest_distances:
        nearest_distances.sort()
        print(f"Median snap distance: {nearest_distances[len(nearest_distances)//2]:.1f} m")
        print(f"Max snap distance: {nearest_distances[-1]:.1f} m")
        print(f"Landslides > 1km away: {sum(1 for d in nearest_distances if d > 1000)}")

def get_current_graph():
    conn = get_connection()
    nodes = {}
    edges = []
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT node_id, latitude, longitude FROM shivamogga_road_nodes")
        for row in cursor.fetchall():
            nodes[str(row['node_id'])] = (float(row['latitude']), float(row['longitude']))
            
        cursor.execute("SELECT from_node, to_node FROM shivamogga_road_edges")
        for row in cursor.fetchall():
            edges.append((str(row['from_node']), str(row['to_node'])))
    finally:
        cursor.close()
        conn.close()
    return nodes, edges

def build_proposed_graph():
    print("Loading PBF to build proposed graph (this takes ~30s)...")
    osm = OSM(PBF_FILE)
    boundaries = osm.get_boundaries(boundary_type="administrative")
    
    shivamogga_boundary = boundaries[
        boundaries['name'].str.contains('Shivamogga|Shimoga', case=False, na=False)
    ]
    boundary_polygon = shivamogga_boundary.geometry.iloc[0]
    
    # 5km buffer
    buffered_polygon = boundary_polygon.buffer(0.05)
    
    minx, miny, maxx, maxy = buffered_polygon.bounds
    osm_filtered = OSM(PBF_FILE, bounding_box=(minx, miny, maxx, maxy))
    
    # Use driving+service
    nodes_gdf, edges_gdf = osm_filtered.get_network(network_type="driving+service", nodes=True)
    
    # Filter to buffered polygon
    edges_gdf = edges_gdf[edges_gdf.intersects(buffered_polygon)]
    
    # --- NEW: Inspect road types and directionality ---
    print("\n--- Proposed Graph Road Type Breakdown (OSM Tags) ---")
    highway_counts = Counter(edges_gdf['highway']) if 'highway' in edges_gdf.columns else {}
    for hw, count in highway_counts.items():
        print(f"  {hw}: {count}")
        
    if 'oneway' in edges_gdf.columns:
        oneway_counts = Counter(str(val) for val in edges_gdf['oneway'])
        print("\nDirectionality Breakdown:")
        for ow, count in oneway_counts.items():
            print(f"  oneway={ow}: {count}")
    # ---------------------------------------------------

    valid_node_ids = set(edges_gdf['u'].astype(str)) | set(edges_gdf['v'].astype(str))
    nodes_gdf = nodes_gdf[nodes_gdf['id'].astype(str).isin(valid_node_ids)]
    
    nodes_dict = {}
    for _, row in nodes_gdf.iterrows():
        nodes_dict[str(row['id'])] = (float(row['lat']), float(row['lon']))
        
    edges_list = []
    for _, row in edges_gdf.iterrows():
        # We preserve directionality by only adding (u, v) as it appears in OSM
        edges_list.append((str(row['u']), str(row['v'])))
        
    return nodes_dict, edges_list

if __name__ == "__main__":
    start_time = time.time()
    landslides = get_landslides()
    print(f"Loaded {len(landslides)} real landslides from MySQL.")
    
    # 1. Check Current Graph
    curr_nodes, curr_edges = get_current_graph()
    check_connectivity_and_components(curr_nodes, curr_edges, landslides, "CURRENT MYSQL GRAPH")
    
    # 2. Build Proposed Graph
    prop_nodes, prop_edges = build_proposed_graph()
    check_connectivity_and_components(prop_nodes, prop_edges, landslides, "PROPOSED BUFFERED GRAPH (driving+service)")
    
    print(f"\nDiagnostic complete in {time.time() - start_time:.2f} seconds.")