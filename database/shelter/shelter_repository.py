from database.connection import get_connection


# ================================================
# INSERT (Registration)
# ================================================
def insert_shelter(record: dict, approval_status: str | None = None) -> int:
    """
    Insert a shelter record.

    If `approval_status` is provided (e.g. 'APPROVED'), it overrides the DB default.
    If not provided, the DB default ('PENDING') applies — preserving the
    traditional registration workflow.
    """
    if approval_status is not None:
        query = """
            INSERT INTO shelters (
                shelter_name, shelter_type, contact_number, emergency_contact, email,
                address, state, district, city,
                admin_name, admin_phone, admin_email,
                total_capacity, available_capacity, total_rooms, available_rooms,
                food_status, water_status, sanitation_status, medical_aid, power_backup,
                operational_status, latitude, longitude, approval_status
            ) VALUES (
                %(shelter_name)s, %(shelter_type)s, %(contact_number)s, %(emergency_contact)s, %(email)s,
                %(address)s, %(state)s, %(district)s, %(city)s,
                %(admin_name)s, %(admin_phone)s, %(admin_email)s,
                %(total_capacity)s, %(available_capacity)s, %(total_rooms)s, %(available_rooms)s,
                %(food_status)s, %(water_status)s, %(sanitation_status)s, %(medical_aid)s, %(power_backup)s,
                %(operational_status)s, %(latitude)s, %(longitude)s, %(approval_status)s
            )
        """
        # Ensure all expected keys exist so the extended INSERT doesn't fail
        record = dict(record)
        record.setdefault("emergency_contact", None)
        record.setdefault("email", None)
        record.setdefault("state", None)
        record.setdefault("district", None)
        record.setdefault("city", None)
        record.setdefault("admin_name", None)
        record.setdefault("admin_phone", None)
        record.setdefault("admin_email", None)
        record.setdefault("total_capacity", 0)
        record.setdefault("available_capacity", 0)
        record.setdefault("total_rooms", 0)
        record.setdefault("available_rooms", 0)
        record.setdefault("food_status", "Available")
        record.setdefault("water_status", "Available")
        record.setdefault("sanitation_status", "Available")
        record.setdefault("medical_aid", False)
        record.setdefault("power_backup", False)
        record.setdefault("operational_status", "ACTIVE")
        record["approval_status"] = approval_status
    else:
        # EXACT existing query — unchanged behaviour for traditional registration
        query = """
            INSERT INTO shelters (
                shelter_name, shelter_type, contact_number, emergency_contact, email,
                address, state, district, city,
                admin_name, admin_phone, admin_email,
                total_capacity, available_capacity, total_rooms, available_rooms,
                food_status, water_status, sanitation_status, medical_aid, power_backup,
                operational_status, latitude, longitude
            ) VALUES (
                %(shelter_name)s, %(shelter_type)s, %(contact_number)s, %(emergency_contact)s, %(email)s,
                %(address)s, %(state)s, %(district)s, %(city)s,
                %(admin_name)s, %(admin_phone)s, %(admin_email)s,
                %(total_capacity)s, %(available_capacity)s, %(total_rooms)s, %(available_rooms)s,
                %(food_status)s, %(water_status)s, %(sanitation_status)s, %(medical_aid)s, %(power_backup)s,
                %(operational_status)s, %(latitude)s, %(longitude)s
            )
        """

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(query, record)
        connection.commit()
        return cursor.lastrowid
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


# ================================================
# FETCH BY STATUS
# ================================================
def get_shelters_by_status(status: str) -> list[dict]:
    """Return all shelters with the given approval status."""
    query = "SELECT * FROM shelters WHERE approval_status = %s ORDER BY submitted_at DESC"
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (status,))
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


# ================================================
# FETCH BY ID / MANAGEMENT KEY
# ================================================
def get_shelter_by_id(shelter_id: int) -> dict | None:
    query = "SELECT * FROM shelters WHERE id = %s LIMIT 1"
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (shelter_id,))
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def get_shelter_by_management_key(management_key: str) -> dict | None:
    query = "SELECT * FROM shelters WHERE management_key = %s LIMIT 1"
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (management_key,))
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


# ================================================
# APPROVE / REJECT
# ================================================
def update_shelter_status(shelter_id: int, status: str, reason: str = None) -> bool:
    query = """
        UPDATE shelters
        SET approval_status = %s, rejection_reason = %s, reviewed_at = CURRENT_TIMESTAMP
        WHERE id = %s
    """
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(query, (status, reason, shelter_id))
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


# ================================================
# LIVE AVAILABILITY UPDATE + HISTORY
# ================================================
def update_shelter_availability(
    shelter_id: int,
    available_capacity: int | None,
    available_rooms: int | None,
    food_status: str | None,
    water_status: str | None,
    sanitation_status: str | None,
    operational_status: str | None,
    updated_by: str | None,
) -> bool:
    """
    Update live fields AND insert a history row in a single transaction.
    """
    update_query = """
        UPDATE shelters
        SET available_capacity = %s,
            available_rooms = %s,
            food_status = %s,
            water_status = %s,
            sanitation_status = %s,
            operational_status = %s
        WHERE id = %s
    """
    history_query = """
        INSERT INTO shelter_availability_history
        (shelter_id, available_capacity, available_rooms, food_status, water_status,
         sanitation_status, operational_status, updated_by)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(update_query, (
            available_capacity, available_rooms, food_status, water_status,
            sanitation_status, operational_status, shelter_id
        ))
        updated = cursor.rowcount >= 0  # Same-row update still counts as success

        cursor.execute(history_query, (
            shelter_id, available_capacity, available_rooms, food_status, water_status,
            sanitation_status, operational_status, updated_by
        ))
        connection.commit()
        return updated
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


# ================================================
# HISTORY
# ================================================
def get_shelter_history(shelter_id: int, limit: int = 50) -> list[dict]:
    query = """
        SELECT available_capacity, available_rooms, food_status, water_status,
               sanitation_status, operational_status, updated_by, updated_at
        FROM shelter_availability_history
        WHERE shelter_id = %s
        ORDER BY updated_at DESC
        LIMIT %s
    """
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (shelter_id, limit))
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


# ================================================
# MANAGEMENT KEY
# ================================================
def set_shelter_management_key(shelter_id: int, management_key: str) -> bool:
    query = "UPDATE shelters SET management_key = %s WHERE id = %s"
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(query, (management_key, shelter_id))
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()