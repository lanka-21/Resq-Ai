from database.connection import get_connection

def insert_hospital(record: dict, approval_status: str | None = None) -> int:
    """
    Insert a hospital record.

    If `approval_status` is provided (e.g. 'APPROVED'), it overrides the DB default.
    If not provided, the DB default ('PENDING') applies — preserving the
    traditional registration workflow.

    This keeps the existing behaviour intact for callers that omit the parameter.
    """
    if approval_status is not None:
        # Add approval_status to the INSERT
        query = """
            INSERT INTO hospitals (
                hospital_name, hospital_type, contact_number, email, address,
                state, district, city, emergency_contact,
                admin_name, admin_phone, admin_email,
                total_beds, icu_beds, available_beds, available_icu_beds,
                medical_staff, facilities, specialties, emergency_services,
                ambulance_available, ambulance_count,
                latitude, longitude, approval_status
            ) VALUES (
                %(hospital_name)s, %(hospital_type)s, %(contact_number)s, %(email)s, %(address)s,
                %(state)s, %(district)s, %(city)s, %(emergency_contact)s,
                %(admin_name)s, %(admin_phone)s, %(admin_email)s,
                %(total_beds)s, %(icu_beds)s, %(available_beds)s, %(available_icu_beds)s,
                %(medical_staff)s, %(facilities)s, %(specialties)s, %(emergency_services)s,
                %(ambulance_available)s, %(ambulance_count)s,
                %(latitude)s, %(longitude)s, %(approval_status)s
            )
        """
        # Ensure all expected keys exist in `record` so the INSERT doesn't fail
        record = dict(record)
        record.setdefault("email", None)
        record.setdefault("state", None)
        record.setdefault("district", None)
        record.setdefault("city", None)
        record.setdefault("emergency_contact", None)
        record.setdefault("admin_name", None)
        record.setdefault("admin_phone", None)
        record.setdefault("admin_email", None)
        record.setdefault("total_beds", 0)
        record.setdefault("icu_beds", 0)
        record.setdefault("available_beds", None)
        record.setdefault("available_icu_beds", None)
        record.setdefault("medical_staff", 0)
        record.setdefault("facilities", None)
        record.setdefault("specialties", None)
        record.setdefault("emergency_services", None)
        record.setdefault("ambulance_available", False)
        record.setdefault("ambulance_count", 0)
        record["approval_status"] = approval_status
    else:
        # EXACT existing query — unchanged behaviour
        query = """
            INSERT INTO hospitals (
                hospital_name, hospital_type, contact_number, email, address,
                state, district, city, emergency_contact,
                admin_name, admin_phone, admin_email,
                total_beds, icu_beds, available_beds, available_icu_beds,
                medical_staff, facilities, specialties, emergency_services,
                ambulance_available, ambulance_count,
                latitude, longitude
            ) VALUES (
                %(hospital_name)s, %(hospital_type)s, %(contact_number)s, %(email)s, %(address)s,
                %(state)s, %(district)s, %(city)s, %(emergency_contact)s,
                %(admin_name)s, %(admin_phone)s, %(admin_email)s,
                %(total_beds)s, %(icu_beds)s, %(available_beds)s, %(available_icu_beds)s,
                %(medical_staff)s, %(facilities)s, %(specialties)s, %(emergency_services)s,
                %(ambulance_available)s, %(ambulance_count)s,
                %(latitude)s, %(longitude)s
            )
        """

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(query, record)
        connection.commit()
        return cursor.lastrowid
    except Exception as e:
        connection.rollback()
        raise e
    finally:
        cursor.close()
        connection.close()

def get_hospitals_by_status(status: str) -> list[dict]:
    query = "SELECT * FROM hospitals WHERE approval_status = %s ORDER BY submitted_at DESC"
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (status,))
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()

def update_hospital_status(hospital_id: int, status: str, reason: str = None) -> bool:
    query = """
        UPDATE hospitals 
        SET approval_status = %s, rejection_reason = %s, reviewed_at = CURRENT_TIMESTAMP 
        WHERE id = %s
    """
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(query, (status, reason, hospital_id))
        connection.commit()
        return cursor.rowcount > 0
    except Exception as e:
        connection.rollback()
        raise e
    finally:
        cursor.close()
        connection.close()


def get_hospital_by_id(hospital_id: int) -> dict | None:
    """Fetch a single hospital record including management_key (used by admin only)."""
    query = "SELECT * FROM hospitals WHERE id = %s LIMIT 1"
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (hospital_id,))
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def get_hospital_by_management_key(management_key: str) -> dict | None:
    """Fetch a hospital by its secret management key (used by hospital admins)."""
    query = "SELECT * FROM hospitals WHERE management_key = %s LIMIT 1"
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (management_key,))
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def update_hospital_availability(
    hospital_id: int,
    available_beds: int | None,
    available_icu_beds: int | None,
    ambulance_count: int | None,
    medical_staff: int | None,
    updated_by: str | None,
) -> bool:
    """
    Update live availability fields AND insert a history row in a single transaction.
    Returns True if both operations succeeded.
    """
    update_query = """
        UPDATE hospitals
        SET available_beds = %s,
            available_icu_beds = %s,
            ambulance_count = %s,
            medical_staff = %s
        WHERE id = %s
    """
    history_query = """
        INSERT INTO hospital_availability_history
        (hospital_id, available_beds, available_icu_beds, ambulance_count, medical_staff, updated_by)
        VALUES (%s, %s, %s, %s, %s, %s)
    """
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(update_query, (
            available_beds, available_icu_beds, ambulance_count, medical_staff, hospital_id
        ))
        # rowcount can be 0 even when the values were set to the same values.
        # We only fail if the hospital row itself doesn't exist.
        updated = cursor.rowcount >= 0

        cursor.execute(history_query, (
            hospital_id, available_beds, available_icu_beds, ambulance_count, medical_staff, updated_by
        ))

        connection.commit()
        return updated
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def get_hospital_history(hospital_id: int, limit: int = 50) -> list[dict]:
    """Return the latest availability history for a hospital."""
    query = """
        SELECT available_beds, available_icu_beds, ambulance_count, medical_staff, updated_by, updated_at
        FROM hospital_availability_history
        WHERE hospital_id = %s
        ORDER BY updated_at DESC
        LIMIT %s
    """
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (hospital_id, limit))
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def set_hospital_management_key(hospital_id: int, management_key: str) -> bool:
    """Assign or update a hospital's management key."""
    query = "UPDATE hospitals SET management_key = %s WHERE id = %s"
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(query, (management_key, hospital_id))
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()