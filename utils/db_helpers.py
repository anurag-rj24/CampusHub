def get_student_row(cursor, user_id, columns="student_id"):
    cursor.execute(f"SELECT {columns} FROM student WHERE user_id = %s", (user_id,))
    return cursor.fetchone()


def get_faculty_id(cursor, user_id):
    cursor.execute("SELECT faculty_id FROM faculty WHERE user_id = %s", (user_id,))
    row = cursor.fetchone()
    return row["faculty_id"] if row else 0


def get_faculty_subjects(cursor, faculty_id):
    cursor.execute(
        """
        SELECT s.subject_id, s.subject_code, s.subject_name
        FROM faculty_subject fs
        JOIN subject s ON fs.subject_id = s.subject_id
        WHERE fs.faculty_id = %s
        ORDER BY s.subject_code
        """,
        (faculty_id,),
    )
    return cursor.fetchall()


def fetch_departments(cursor, include_code=True):
    cols = "department_id, department_name, department_code" if include_code else "department_id, department_name"
    cursor.execute(f"SELECT {cols} FROM department ORDER BY department_name")
    return cursor.fetchall()


def fetch_subjects(cursor):
    cursor.execute("SELECT subject_id, subject_code, subject_name, department_id FROM subject ORDER BY subject_code")
    return cursor.fetchall()
