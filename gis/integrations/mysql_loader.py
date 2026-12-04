"""
Load the Shivamogga road network from MySQL into the ResQAI RoadNetwork class.
"""

import json
from typing import Optional
from database.connection import get_connection
from gis.routing.graph import RoadEdge, RoadNetwork, RoadNode

def load_shivamogga_road_network() -> RoadNetwork:
    """
    Fetch nodes and edges from MySQL and build the RoadNetwork.
    """
    print("Loading Shivamogga road network from MySQL...")
    network = RoadNetwork(bidirectional=False)
    
    connection = get_connection()
    try:
        # 1. Load Nodes
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT node_id, latitude, longitude FROM shivamogga_road_nodes")
        nodes = cursor.fetchall()
        
        for row in nodes:
            network.add_node(
                RoadNode(
                    node_id=str(row['node_id']),
                    latitude=float(row['latitude']),
                    longitude=float(row['longitude'])
                )
            )
        print(f"Loaded {len(nodes)} nodes.")

        # 2. Load Edges
        cursor.execute("""
            SELECT from_node, to_node, distance_km, travel_time_min, road_id, geometry 
            FROM shivamogga_road_edges
        """)
        edges = cursor.fetchall()
        
        for row in edges:
            # Parse the JSON geometry back into a tuple of (lat, lon) tuples
            geom_data = row['geometry']
            if geom_data:
                if isinstance(geom_data, str):
                    geom_list = json.loads(geom_data)
                else:
                    geom_list = geom_data  # In case MySQL returns it as a dict/list
                geometry = tuple((float(p[0]), float(p[1])) for p in geom_list)
            else:
                geometry = ()

            network.add_edge(
                RoadEdge(
                    from_node=str(row['from_node']),
                    to_node=str(row['to_node']),
                    distance_km=float(row['distance_km']),
                    travel_time_min=float(row['travel_time_min']),
                    blocked=False,
                    road_id=str(row['road_id']),
                    is_bidirectional=False, # OSM edges are already directional
                    geometry=geometry
                )
            )
        print(f"Loaded {len(edges)} edges.")
        
    finally:
        cursor.close()
        connection.close()

    print("Road network loaded successfully!")
    return network


if __name__ == "__main__":
    # Test the loader
    import time
    start = time.time()
    net = load_shivamogga_road_network()
    print(f"Total time: {time.time() - start:.2f} seconds")
    print(f"Total nodes in memory: {len(net.nodes)}")
    print(f"Total edges in memory: {len(net.edges)}")