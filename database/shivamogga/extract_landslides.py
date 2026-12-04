"""
Extract Shivamogga landslide records from the main `landslides` table
and save them to the `shivamogga_landslides` table.

This script is idempotent (safe to run multiple times) because it uses
ON DUPLICATE KEY UPDATE based on the `source_record_id`.
"""

from database.connection import get_connection

# We identified three spelling variants in the GSI data for this district.
SHIVAMOGGA_SPELLINGS = ('Shivamoga', 'Shimoga', 'Shimogga')


def extract_shivamogga_landslides():
    print("Starting Shivamogga landslide extraction...")
    connection = get_connection()
    
    try:
        # 1. Read from the main table
        read_cursor = connection.cursor(dictionary=True)
        placeholders = ', '.join(['%s'] * len(SHIVAMOGGA_SPELLINGS))
        
        select_query = f"""
            SELECT 
                source, source_record_id, latitude, longitude, state, district,
                location_name, toposheet, activity, style, slide_type, material_type,
                triggering_factor, geology, depth_m, length_m, width_m, height_m,
                area_sqm, volume_cum, citation
            FROM landslides
            WHERE district IN ({placeholders})
        """
        
        read_cursor.execute(select_query, SHIVAMOGGA_SPELLINGS)
        records = read_cursor.fetchall()
        read_cursor.close()
        
        print(f"Found {len(records)} Shivamogga records in the main table.")
        
        if not records:
            print("No records found. Exiting.")
            return

        # 2. Insert/Upsert into the new table
        insert_cursor = connection.cursor()
        
        insert_query = """
            INSERT INTO shivamogga_landslides (
                source, source_record_id, latitude, longitude, state, district,
                location_name, toposheet, activity, style, slide_type, material_type,
                triggering_factor, geology, depth_m, length_m, width_m, height_m,
                area_sqm, volume_cum, citation
            ) VALUES (
                %(source)s, %(source_record_id)s, %(latitude)s, %(longitude)s, %(state)s, %(district)s,
                %(location_name)s, %(toposheet)s, %(activity)s, %(style)s, %(slide_type)s, %(material_type)s,
                %(triggering_factor)s, %(geology)s, %(depth_m)s, %(length_m)s, %(width_m)s, %(height_m)s,
                %(area_sqm)s, %(volume_cum)s, %(citation)s
            )
            ON DUPLICATE KEY UPDATE
                latitude = VALUES(latitude),
                longitude = VALUES(longitude),
                state = VALUES(state),
                district = VALUES(district),
                location_name = VALUES(location_name),
                toposheet = VALUES(toposheet),
                activity = VALUES(activity),
                style = VALUES(style),
                slide_type = VALUES(slide_type),
                material_type = VALUES(material_type),
                triggering_factor = VALUES(triggering_factor),
                geology = VALUES(geology),
                depth_m = VALUES(depth_m),
                length_m = VALUES(length_m),
                width_m = VALUES(width_m),
                height_m = VALUES(height_m),
                area_sqm = VALUES(area_sqm),
                volume_cum = VALUES(volume_cum),
                citation = VALUES(citation)
        """
        
        insert_cursor.executemany(insert_query, records)
        connection.commit()
        
        affected_rows = insert_cursor.rowcount
        insert_cursor.close()
        
        print(f"Successfully processed {len(records)} records.")
        print(f"Database affected rows (inserted + updated): {affected_rows}")
        print("Extraction complete!")

    except Exception as e:
        connection.rollback()
        print(f"Error during extraction: {e}")
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    extract_shivamogga_landslides()