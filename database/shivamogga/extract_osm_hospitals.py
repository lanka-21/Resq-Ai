"""
Extract Shivamogga hospitals from karnataka.pbf using Pyrosm.
Saves to the shivamogga_osm_hospitals table.
This script is idempotent (safe to run multiple times).
"""

import json
from pyrosm import OSM
from database.connection import get_connection

PBF_FILE = "karnataka.pbf"

def extract_shivamogga_osm_hospitals():
    print("Starting Shivamogga OSM hospital extraction...")
    print(f"Loading PBF file: {PBF_FILE} (this may take a moment)...")
    
    # Initialize Pyrosm
    osm = OSM(PBF_FILE)
    
    # 1. Get the Shivamogga boundary from the PBF file
    print("Fetching administrative boundaries from PBF...")
    boundaries = osm.get_boundaries(boundary_type="administrative")
    
    if boundaries is None or len(boundaries) == 0:
        raise ValueError("No administrative boundaries found in the PBF file.")

    # Filter to find Shivamogga/Shimoga boundary using the 'name' column
    shivamogga_boundary = boundaries[
        boundaries['name'].str.contains('Shivamogga|Shimoga', case=False, na=False)
    ]

    if len(shivamogga_boundary) == 0:
        # Let's print available district names to help debug if it still fails
        print("Available boundaries found in PBF:")
        print(boundaries[['name']].head(20).to_string())
        raise ValueError("Could not find Shivamogga boundary in the PBF file. Please check the district name.")

    # Extract the geometry (polygon) for Shivamogga
    # We take the first match (usually the district boundary)
    boundary_polygon = shivamogga_boundary.geometry.iloc[0]
    print(f"Found boundary: {shivamogga_boundary['name'].iloc[0]}")
    print("Extracting hospitals within this polygon...")

    # 2. Get hospitals/clinics within the boundary polygon
    # Pyrosm supports filtering by amenity and healthcare tags
    hospital_gdf = osm.get_data_by_custom_criteria(
        custom_filter={
            "amenity": ["hospital", "clinic", "doctors"],
            "healthcare": ["hospital", "clinic"]
        },
        filter_type="keep",
        keep_nodes=True,
        keep_ways=True,
        keep_relations=True
    )

    # Filter those results to only the ones inside the Shivamogga polygon
    if hospital_gdf is not None and len(hospital_gdf) > 0:
        # Ensure we have geometry before filtering
        if 'geometry' in hospital_gdf.columns:
            hospital_gdf = hospital_gdf[hospital_gdf.within(boundary_polygon)]
    else:
        print("No hospitals found with those tags in the entire PBF. Exiting.")
        return

    print(f"Found {len(hospital_gdf)} hospitals/clinics within Shivamogga.")

    if len(hospital_gdf) == 0:
        print("No hospitals found in Shivamogga. Exiting.")
        return

    # 3. Prepare records for MySQL
    records = []
    
    for _, row in hospital_gdf.iterrows():
        # Skip if geometry is missing
        if row.get('geometry') is None:
            continue

        # Extract centroid coordinates
        centroid = row['geometry'].centroid
        lat = float(centroid.y)
        lon = float(centroid.x)
        
        # Safely get tags
        osm_id = str(row.get('id', ''))
        
        # Handle cases where name is NaN
        name = row.get('name')
        if str(name) == 'nan' or not name:
            name = 'Unknown'
            
        amenity = row.get('amenity')
        if str(amenity) == 'nan': amenity = None
        
        healthcare = row.get('healthcare')
        if str(healthcare) == 'nan': healthcare = None
        
        # Build address string from available tags
        address_parts = [
            row.get('addr:housenumber'), row.get('addr:street'),
            row.get('addr:city'), row.get('addr:postcode')
        ]
        address = " ".join([str(p) for p in address_parts if str(p) != 'nan' and str(p).strip() != '']).strip()

        # Dump all tags to JSON for future use
        raw_tags = {str(k): str(v) for k, v in row.items() if k not in ['geometry', 'id'] and str(v) != 'nan'}
        
        records.append({
            'osm_id': osm_id,
            'name': name,
            'latitude': lat,
            'longitude': lon,
            'amenity': amenity,
            'healthcare': healthcare,
            'address': address if address else None,
            'raw_tags': json.dumps(raw_tags) if raw_tags else None
        })

    # 4. Insert/Upsert into MySQL
    if not records:
        print("No valid hospital records to save.")
        return

    connection = get_connection()
    try:
        cursor = connection.cursor()
        insert_query = """
            INSERT INTO shivamogga_osm_hospitals (
                osm_id, name, latitude, longitude, amenity, healthcare, address, raw_tags
            ) VALUES (
                %(osm_id)s, %(name)s, %(latitude)s, %(longitude)s, %(amenity)s, 
                %(healthcare)s, %(address)s, %(raw_tags)s
            )
            ON DUPLICATE KEY UPDATE
                name = VALUES(name),
                latitude = VALUES(latitude),
                longitude = VALUES(longitude),
                amenity = VALUES(amenity),
                healthcare = VALUES(healthcare),
                address = VALUES(address),
                raw_tags = VALUES(raw_tags)
        """
        cursor.executemany(insert_query, records)
        connection.commit()
        print(f"Successfully processed {len(records)} hospital records.")
        print(f"Database affected rows: {cursor.rowcount}")
        cursor.close()
    except Exception as e:
        connection.rollback()
        print(f"Error saving to DB: {e}")
        raise
    finally:
        connection.close()

    print("Extraction complete!")

if __name__ == "__main__":
    extract_shivamogga_osm_hospitals()