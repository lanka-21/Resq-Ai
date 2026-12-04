"""
FINAL FIX: Extract COMPLETE Shivamogga streets from PBF.
Uses Pyrosm for fast geometry extraction and builds a graph with integer IDs.
"""

import os
import time
import osmnx as ox
import networkx as nx
from pyrosm import OSM
from shapely.geometry import LineString

PBF_FILE = "karnataka.pbf"
CACHE_FILE = "shivamogga_full_streets.graphml"

def extract_complete_network():
    if os.path.exists(CACHE_FILE):
        print(f"File {CACHE_FILE} already exists. Loading it...")
        return ox.load_graphml(CACHE_FILE)

    print("Loading PBF to find Shivamogga boundary...")
    osm = OSM(PBF_FILE)
    boundaries = osm.get_boundaries(boundary_type="administrative")
    
    shivamogga = boundaries[
        boundaries['name'].str.contains('Shivamogga|Shimoga', case=False, na=False)
    ]
    if len(shivamogga) == 0:
        raise ValueError("Shivamogga boundary not found in PBF!")
        
    polygon = shivamogga.geometry.iloc[0]
    minx, miny, maxx, maxy = polygon.bounds
    
    print("Extracting ALL streets (residential, tracks, service, etc.)...")
    osm_filtered = OSM(PBF_FILE, bounding_box=(minx, miny, maxx, maxy))
    
    road_types = [
        "motorway", "trunk", "primary", "secondary", "tertiary",
        "unclassified", "residential", "living_street", "service",
        "track", "road"
    ]
    
    ways = osm_filtered.get_data_by_custom_criteria(
        custom_filter={"highway": road_types},
        filter_type="keep",
        keep_nodes=True, keep_ways=True, keep_relations=False
    )
    
    if ways is None or len(ways) == 0:
        raise ValueError("No roads found in PBF!")
        
    print(f"Found {len(ways)} raw road segments. Building OSMnx graph...")

    # Build the OSMnx Graph manually using integer IDs
    G = nx.MultiDiGraph()
    
    for idx, row in ways.iterrows():
        geom = row.get('geometry')
        if not isinstance(geom, LineString):
            continue
            
        coords = list(geom.coords)
        if len(coords) < 2:
            continue
            
        # Create string IDs from coordinates
        start_str = f"{coords[0][0]}_{coords[0][1]}"
        end_str = f"{coords[-1][0]}_{coords[-1][1]}"
        
        # Convert to stable integer IDs for OSMnx (hash -> positive int)
        start_id = abs(hash(start_str)) % (10 ** 12)
        end_id = abs(hash(end_str)) % (10 ** 12)
        
        # Add nodes with integer IDs and the 'osmid' attribute as string
        G.add_node(start_id, x=coords[0][0], y=coords[0][1], osmid=str(start_id))
        G.add_node(end_id, x=coords[-1][0], y=coords[-1][1], osmid=str(end_id))
        
        # Add edge
        G.add_edge(
            start_id, 
            end_id,
            geometry=geom,
            length=float(row.get('length', 0.0)),
            highway=str(row.get('highway', 'unknown')),
            name=str(row.get('name', '')),
            oneway=bool(row.get('oneway', False))
        )

    print(f"Graph built: {len(G.nodes)} nodes and {len(G.edges)} edges.")
    
    ox.save_graphml(G, filepath=CACHE_FILE)
    print(f"SUCCESS! Saved to {CACHE_FILE}")
    
    return G

if __name__ == "__main__":
    start_time = time.time()
    extract_complete_network()
    print(f"Total time: {time.time() - start_time:.2f} seconds")