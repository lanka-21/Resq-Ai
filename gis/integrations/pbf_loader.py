"""
Extract the COMPLETE Shivamogga district road network from the local PBF file.
Includes every street, track, and residential road.
Saves to a local graphml file for FastAPI to load instantly.
"""

import osmnx as ox
import os
import time

PBF_FILE = "karnataka.pbf"
CACHE_FILE = "shivamogga_full_streets.graphml"

def extract_from_pbf():
    if os.path.exists(CACHE_FILE):
        print(f"Network file already exists at {CACHE_FILE}. Skipping extraction.")
        return

    print(f"Loading PBF file: {PBF_FILE} (this may take a moment)...")
    
    # 1. Get the Shivamogga boundary from the PBF
    # (We use Pyrosm to get the polygon, then OSMnx to extract the streets)
    from pyrosm import OSM
    osm = OSM(PBF_FILE)
    boundaries = osm.get_boundaries(boundary_type="administrative")
    shivamogga = boundaries[
        boundaries['name'].str.contains('Shivamogga|Shimoga', case=False, na=False)
    ]
    boundary_polygon = shivamogga.geometry.iloc[0]
    
    print("Boundary found. Extracting ALL road types (streets, tracks, residential)...")
    print("This will take about 30-60 seconds...")

    # 2. Extract the network using OSMnx's graph_from_polygon
    # We set custom_filter to include EVERYTHING that is a road
    # This is the magic line that gets village streets instead of just highways.
    G = ox.graph_from_polygon(
        boundary_polygon,
        custom_filter='["highway"~"motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service|track|road|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link"]',
        retain_all=True
    )

    print(f"Extracted graph with {len(G.nodes)} nodes and {len(G.edges)} edges.")
    
    # 3. Save to file
    ox.save_graphml(G, filepath=CACHE_FILE)
    print(f"Complete street network saved to {CACHE_FILE}!")
    print("FastAPI can now load this file in 2 seconds.")

if __name__ == "__main__":
    start_time = time.time()
    extract_from_pbf()
    print(f"Total time taken: {time.time() - start_time:.2f} seconds")