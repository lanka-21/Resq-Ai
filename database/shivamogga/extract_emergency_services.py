import json
from pyrosm import OSM
from database.connection import get_connection

PBF_FILE = "karnataka.pbf"

def extract_all_emergency_services():
    print("Extracting ALL Emergency Services from PBF...")
    osm = OSM(PBF_FILE)
    
    # 1. Get Shivamogga boundary
    boundaries = osm.get_boundaries(boundary_type="administrative")
    shivamogga = boundaries[boundaries['name'].str.contains('Shivamogga|Shimoga', case=False, na=False)]
    if len(shivamogga) == 0:
        raise ValueError("Shivamogga boundary not found.")
    boundary_polygon = shivamogga.geometry.iloc[0]

    print("Searching for Police, Fire, and Shelters...")
    
    # 2. Extract EVERYTHING that could be a police station, fire station, or shelter
    # We use a dictionary to catch all possible OSM tagging variations.
    filter_tags = {
        "amenity": ["police", "fire_station", "shelter", "social_facility", "community_centre"],
        "emergency": ["assembly_point", "ambulance_station", "fire_station"],
        "building": ["police", "fire_station"],
        "office": ["government"]
    }
    
    services_gdf = osm.get_data_by_custom_criteria(
        custom_filter=filter_tags,
        filter_type="keep",
        keep_nodes=True, keep_ways=True, keep_relations=False
    )

    if services_gdf is None or len(services_gdf) == 0:
        print("No emergency services found.")
        return

    # 3. Filter strictly to Shivamogga polygon
    services_gdf = services_gdf[services_gdf.within(boundary_polygon)]
    print(f"Found {len(services_gdf)} total emergency-related services in Shivamogga.")

    records = []
    for _, row in services_gdf.iterrows():
        geom = row.get('geometry')
        if geom is None: continue
        
        centroid = geom.centroid
        lat, lon = float(centroid.y), float(centroid.x)
        
        # Determine the actual type
        amenity = str(row.get('amenity', ''))
        emergency = str(row.get('emergency', ''))
        building = str(row.get('building', ''))
        office = str(row.get('office', ''))
        
        # Smart type detection
        service_type = 'shelter' # default
        if amenity == 'police' or building == 'police' or (office == 'government' and 'police' in str(row.get('name', '')).lower()):
            service_type = 'police'
        elif amenity == 'fire_station' or building == 'fire_station' or emergency == 'fire_station':
            service_type = 'fire_station'
        elif amenity == 'community_centre' or amenity == 'social_facility':
            service_type = 'shelter'
        elif emergency == 'assembly_point':
            service_type = 'shelter'

        name = str(row.get('name', f'{service_type.title()}'))
        if name == 'nan' or not name:
            name = f"{service_type.title()} Station"
            
        address_parts = [
            row.get('addr:housenumber'), row.get('addr:street'),
            row.get('addr:city'), row.get('addr:postcode')
        ]
        address = " ".join([str(p) for p in address_parts if str(p) != 'nan' and str(p).strip() != '']).strip()
        
        raw_tags = {str(k): str(v) for k, v in row.items() if k not in ['geometry', 'id'] and str(v) != 'nan'}

        records.append({
            'osm_id': str(row.get('id', '')),
            'name': name,
            'service_type': service_type,
            'latitude': lat,
            'longitude': lon,
            'address': address if address else None,
            'raw_tags': json.dumps(raw_tags) if raw_tags else None
        })

    # 4. Insert into MySQL
    connection = get_connection()
    try:
        cursor = connection.cursor()
        # Clear old data so we get a fresh, accurate list
        cursor.execute("TRUNCATE TABLE shivamogga_emergency_services")
        
        query = """
            INSERT INTO shivamogga_emergency_services 
            (osm_id, name, service_type, latitude, longitude, address, raw_tags) 
            VALUES (%(osm_id)s, %(name)s, %(service_type)s, %(latitude)s, %(longitude)s, %(address)s, %(raw_tags)s)
        """
        cursor.executemany(query, records)
        connection.commit()
        print(f"Successfully saved {len(records)} services to MySQL!")
    finally:
        cursor.close()
        connection.close()

if __name__ == "__main__":
    extract_all_emergency_services()