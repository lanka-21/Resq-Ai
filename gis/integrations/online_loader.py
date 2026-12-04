"""
Download the Shivamogga network online using OSMnx.
Saves to a local file so FastAPI can load it instantly.
"""

import osmnx as ox
import os

CACHE_FILE = "shivamogga_district.graphml"

def download_and_save_network():
    if os.path.exists(CACHE_FILE):
        print(f"Network file already exists at {CACHE_FILE}. Skipping download.")
        return

    print("Downloading online OSM network for Shivamogga... (This takes 5-10 mins, do it once)")
    
    # Configure settings
    ox.settings.overpass_url = "https://overpass-api.de/api"
    ox.settings.timeout = 600
    
    # Get boundary
    gdf = ox.geocode_to_gdf("Shivamogga, Karnataka, India")
    polygon = gdf.geometry.iloc[0]

    # Download network
    G = ox.graph_from_polygon(polygon, network_type="drive_service", retain_all=True)
    
    # Save to file
    ox.save_graphml(G, filepath=CACHE_FILE)
    print(f"Network saved successfully to {CACHE_FILE}!")
    print(f"Nodes: {len(G.nodes)}, Edges: {len(G.edges)}")

def load_network_into_memory():
    """This is what FastAPI will call. It loads the saved file instantly."""
    if not os.path.exists(CACHE_FILE):
        raise FileNotFoundError("Road network file not found. Run download_and_save_network() first.")
    
    print("Loading network from file into memory...")
    G = ox.load_graphml(CACHE_FILE)
    print("Network loaded successfully!")
    return G

if __name__ == "__main__":
    download_and_save_network()