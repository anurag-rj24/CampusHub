import mysql.connector
from database.connection import create_connection
from utils.password import hash_password
from utils.expand_database import expand_db

def init_database():
    conn = create_connection()
    cur = conn.cursor(dictionary=True)
    h = hash_password('test123')

    print("[*] Creating core ERP tables...")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS department (
            department_id INT AUTO_INCREMENT PRIMARY KEY,
            department_name VARCHAR(150) NOT NULL,
            department_code VARCHAR(20) NOT NULL UNIQUE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS course (
            course_id INT AUTO_INCREMENT PRIMARY KEY,
            course_name VARCHAR(150) NOT NULL,
            course_code VARCHAR(30) NOT NULL UNIQUE,
            duration_years INT DEFAULT 4,
            department_id INT NOT NULL,
            degree_level ENUM('DIPLOMA', 'UG', 'PG', 'PHD') DEFAULT 'UG',
            FOREIGN KEY (department_id) REFERENCES department(department_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS subject (
            subject_id INT AUTO_INCREMENT PRIMARY KEY,
            subject_code VARCHAR(30) NOT NULL UNIQUE,
            subject_name VARCHAR(150) NOT NULL,
            credits INT DEFAULT 3,
            semester INT DEFAULT 1,
            department_id INT NOT NULL,
            subject_type ENUM('THEORY', 'LAB', 'TUTORIAL') DEFAULT 'THEORY',
            FOREIGN KEY (department_id) REFERENCES department(department_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            first_name VARCHAR(100) NOT NULL,
            middle_name VARCHAR(100) DEFAULT NULL,
            last_name VARCHAR(100) NOT NULL,
            email VARCHAR(150) NOT NULL UNIQUE,
            phone VARCHAR(20) DEFAULT NULL,
            password_hash VARCHAR(255) NOT NULL,
            role ENUM('STUDENT', 'FACULTY', 'ADMIN', 'SUPER_HEAD') NOT NULL,
            status ENUM('ACTIVE', 'INACTIVE') DEFAULT 'ACTIVE',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP NULL DEFAULT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS student (
            student_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT NOT NULL UNIQUE,
            enrollment_number VARCHAR(50) UNIQUE DEFAULT NULL,
            date_of_birth DATE NOT NULL,
            gender ENUM('MALE', 'FEMALE', 'OTHER') NOT NULL,
            blood_group VARCHAR(10) DEFAULT NULL,
            father_name VARCHAR(150) DEFAULT NULL,
            mother_name VARCHAR(150) DEFAULT NULL,
            previous_qualification VARCHAR(100) DEFAULT NULL,
            previous_percentage DECIMAL(5,2) DEFAULT NULL,
            admission_date DATE NOT NULL,
            department_id INT NOT NULL,
            address TEXT NOT NULL,
            city VARCHAR(100) DEFAULT NULL,
            state VARCHAR(100) DEFAULT NULL,
            pincode VARCHAR(20) DEFAULT NULL,
            emergency_contact VARCHAR(20) DEFAULT NULL,
            student_status ENUM('ACTIVE', 'GRADUATED', 'SUSPENDED', 'DROPPED') DEFAULT 'ACTIVE',
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
            FOREIGN KEY (department_id) REFERENCES department(department_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS faculty (
            faculty_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT NOT NULL UNIQUE,
            department_id INT NOT NULL,
            date_of_birth DATE NOT NULL,
            gender ENUM('MALE', 'FEMALE', 'OTHER') NOT NULL,
            blood_group VARCHAR(10) DEFAULT NULL,
            father_name VARCHAR(150) DEFAULT NULL,
            mother_name VARCHAR(150) DEFAULT NULL,
            address TEXT NOT NULL,
            city VARCHAR(100) DEFAULT NULL,
            state VARCHAR(100) DEFAULT NULL,
            pincode VARCHAR(20) DEFAULT NULL,
            designation VARCHAR(100) NOT NULL,
            qualification VARCHAR(150) NOT NULL,
            specialization VARCHAR(150) DEFAULT NULL,
            joining_date DATE NOT NULL,
            salary DECIMAL(12,2) DEFAULT 0.0,
            employment_type ENUM('FULL_TIME', 'PART_TIME', 'CONTRACT') DEFAULT 'FULL_TIME',
            emergency_contact VARCHAR(20) DEFAULT NULL,
            status ENUM('ACTIVE', 'INACTIVE', 'RETIRED') DEFAULT 'ACTIVE',
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
            FOREIGN KEY (department_id) REFERENCES department(department_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS admin (
            admin_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT NOT NULL UNIQUE,
            department_id INT DEFAULT NULL,
            designation VARCHAR(100) NOT NULL,
            date_of_birth DATE NOT NULL,
            gender ENUM('MALE', 'FEMALE', 'OTHER') NOT NULL,
            blood_group VARCHAR(10) DEFAULT NULL,
            father_name VARCHAR(150) DEFAULT NULL,
            mother_name VARCHAR(150) DEFAULT NULL,
            address TEXT NOT NULL,
            city VARCHAR(100) DEFAULT NULL,
            state VARCHAR(100) DEFAULT NULL,
            pincode VARCHAR(20) DEFAULT NULL,
            qualification VARCHAR(150) NOT NULL,
            joining_date DATE NOT NULL,
            salary DECIMAL(12,2) DEFAULT 0.0,
            employment_type ENUM('FULL_TIME', 'PART_TIME', 'CONTRACT') DEFAULT 'FULL_TIME',
            emergency_contact VARCHAR(20) DEFAULT NULL,
            status ENUM('ACTIVE', 'INACTIVE', 'RETIRED') DEFAULT 'ACTIVE',
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
            FOREIGN KEY (department_id) REFERENCES department(department_id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS super_head (
            super_head_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT NOT NULL UNIQUE,
            designation VARCHAR(100) NOT NULL,
            date_of_birth DATE NOT NULL,
            gender ENUM('MALE', 'FEMALE', 'OTHER') NOT NULL,
            blood_group VARCHAR(10) DEFAULT NULL,
            father_name VARCHAR(150) DEFAULT NULL,
            mother_name VARCHAR(150) DEFAULT NULL,
            address TEXT NOT NULL,
            city VARCHAR(100) DEFAULT NULL,
            state VARCHAR(100) DEFAULT NULL,
            pincode VARCHAR(20) DEFAULT NULL,
            qualification VARCHAR(150) NOT NULL,
            joining_date DATE NOT NULL,
            salary DECIMAL(12,2) DEFAULT 0.0,
            emergency_contact VARCHAR(20) DEFAULT NULL,
            status ENUM('ACTIVE', 'INACTIVE', 'RETIRED') DEFAULT 'ACTIVE',
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS class_session (
            session_id INT AUTO_INCREMENT PRIMARY KEY,
            subject_id INT NOT NULL,
            faculty_id BIGINT NOT NULL,
            session_date DATE NOT NULL,
            start_time TIME NOT NULL,
            end_time TIME NOT NULL,
            room_no VARCHAR(50) DEFAULT '101',
            session_type ENUM('LECTURE', 'LAB', 'TUTORIAL') DEFAULT 'LECTURE',
            FOREIGN KEY (subject_id) REFERENCES subject(subject_id) ON DELETE CASCADE,
            FOREIGN KEY (faculty_id) REFERENCES faculty(faculty_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS faculty_subject (
            faculty_id BIGINT NOT NULL,
            subject_id INT NOT NULL,
            assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (faculty_id, subject_id),
            FOREIGN KEY (faculty_id) REFERENCES faculty(faculty_id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES subject(subject_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            attendance_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            student_id BIGINT NOT NULL,
            session_id INT NOT NULL,
            status ENUM('PRESENT', 'ABSENT', 'LATE', 'EXCUSED') NOT NULL DEFAULT 'ABSENT',
            remarks VARCHAR(255) DEFAULT NULL,
            marked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_att (student_id, session_id),
            FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE,
            FOREIGN KEY (session_id) REFERENCES class_session(session_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS marks (
            marks_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            student_id BIGINT NOT NULL,
            subject_id INT NOT NULL,
            faculty_id BIGINT NOT NULL,
            cca1 INT DEFAULT 0,
            cca2 INT DEFAULT 0,
            cca3 INT DEFAULT 0,
            midterm INT DEFAULT 0,
            final_exam INT DEFAULT 0,
            total_marks INT DEFAULT 0,
            academic_year VARCHAR(20) DEFAULT '2026-2027',
            semester INT DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES subject(subject_id) ON DELETE CASCADE,
            FOREIGN KEY (faculty_id) REFERENCES faculty(faculty_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS company (
            company_id INT AUTO_INCREMENT PRIMARY KEY,
            company_name VARCHAR(150) NOT NULL,
            industry_type VARCHAR(100) NOT NULL,
            location VARCHAR(100) NOT NULL,
            company_description TEXT DEFAULT NULL,
            website VARCHAR(200) DEFAULT NULL,
            contact_email VARCHAR(150) DEFAULT NULL,
            contact_phone VARCHAR(50) DEFAULT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS drive (
            drive_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            company_id INT NOT NULL,
            drive_title VARCHAR(200) NOT NULL,
            drive_date DATE NOT NULL,
            job_role VARCHAR(150) NOT NULL,
            job_location VARCHAR(150) NOT NULL,
            package_in_lpa DECIMAL(8,2) DEFAULT 0.0,
            role_description TEXT DEFAULT NULL,
            minimum_cgpa DECIMAL(4,2) DEFAULT NULL,
            minimum_10th_percentage DECIMAL(5,2) DEFAULT NULL,
            minimum_12th_percentage DECIMAL(5,2) DEFAULT NULL,
            maximum_backlogs INT DEFAULT 0,
            eligible_degree VARCHAR(100) DEFAULT 'B.Tech',
            eligible_branch VARCHAR(100) DEFAULT 'CSE',
            application_deadline DATE DEFAULT NULL,
            created_by BIGINT DEFAULT NULL,
            drive_status ENUM('UPCOMING', 'OPEN', 'CLOSED', 'CANCELLED') DEFAULT 'OPEN',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (company_id) REFERENCES company(company_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS student_application (
            application_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            student_id BIGINT NOT NULL,
            drive_id BIGINT NOT NULL,
            status ENUM('APPLIED', 'SHORTLISTED', 'REJECTED', 'SELECTED') DEFAULT 'APPLIED',
            remarks TEXT DEFAULT NULL,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE,
            FOREIGN KEY (drive_id) REFERENCES drive(drive_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS leave_request (
            request_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT NOT NULL,
            from_date DATE NOT NULL,
            to_date DATE NOT NULL,
            reason TEXT NOT NULL,
            leave_type ENUM('CASUAL', 'MEDICAL', 'ACADEMIC', 'OTHER') DEFAULT 'CASUAL',
            curr_status ENUM('INITIAL_STAGE', 'PROCESSING', 'APPROVED', 'REJECTED') DEFAULT 'INITIAL_STAGE',
            reviewed_by BIGINT DEFAULT NULL,
            reviewer_comment TEXT DEFAULT NULL,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TIMESTAMP NULL DEFAULT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS notice (
            notice_id INT AUTO_INCREMENT PRIMARY KEY,
            title VARCHAR(200) NOT NULL,
            content TEXT NOT NULL,
            release_date DATE NOT NULL,
            valid_till DATE DEFAULT NULL,
            target_role ENUM('STUDENT', 'FACULTY', 'ADMIN', 'ALL') DEFAULT 'ALL',
            created_by BIGINT DEFAULT NULL,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            log_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT NOT NULL,
            action VARCHAR(50) NOT NULL,
            table_name VARCHAR(100) DEFAULT NULL,
            record_id BIGINT DEFAULT NULL,
            description TEXT DEFAULT NULL,
            ip_address VARCHAR(50) DEFAULT '127.0.0.1',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)
    cur.execute("ALTER TABLE audit_log MODIFY action VARCHAR(50) NOT NULL;")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS student_enrollment (
            enrollment_id INT AUTO_INCREMENT PRIMARY KEY,
            student_id BIGINT NOT NULL,
            course_id INT NOT NULL,
            academic_year VARCHAR(20) NOT NULL,
            semester INT DEFAULT 1,
            enrollment_date DATE NOT NULL,
            status ENUM('ACTIVE', 'COMPLETED', 'DROPPED') DEFAULT 'ACTIVE',
            completion_date DATE DEFAULT NULL,
            enrolled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE,
            FOREIGN KEY (course_id) REFERENCES course(course_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS syllabus_tracker (
            tracker_id INT AUTO_INCREMENT PRIMARY KEY,
            subject_id INT NOT NULL UNIQUE,
            total_units INT DEFAULT 5,
            completed_units INT DEFAULT 4,
            completion_pct DECIMAL(5,2) DEFAULT 80.00,
            last_updated DATE DEFAULT NULL,
            FOREIGN KEY (subject_id) REFERENCES subject(subject_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS lost_found_item (
            item_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            item_type ENUM('LOST', 'FOUND') NOT NULL,
            title VARCHAR(200) NOT NULL,
            category VARCHAR(100) NOT NULL,
            description TEXT,
            location VARCHAR(200) NOT NULL,
            current_custody VARCHAR(200) DEFAULT NULL,
            reported_by BIGINT NOT NULL,
            contact_info VARCHAR(150) DEFAULT NULL,
            item_status ENUM('AVAILABLE', 'SUBMITTED_TO_DEPT', 'CLAIMED', 'RESOLVED') DEFAULT 'AVAILABLE',
            reported_date DATE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (reported_by) REFERENCES users(user_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS library_book (
            book_id INT AUTO_INCREMENT PRIMARY KEY,
            isbn VARCHAR(50) NOT NULL,
            title VARCHAR(255) NOT NULL,
            author VARCHAR(150) NOT NULL,
            category VARCHAR(100) NOT NULL,
            shelf_location VARCHAR(100) NOT NULL,
            available_copies INT DEFAULT 1,
            total_copies INT DEFAULT 1
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS library_issue (
            issue_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            student_id BIGINT NOT NULL,
            book_id INT NOT NULL,
            issue_date DATE NOT NULL,
            due_date DATE NOT NULL,
            return_date DATE DEFAULT NULL,
            status VARCHAR(50) DEFAULT 'ISSUED',
            fine_amount DECIMAL(10,2) DEFAULT 0.00,
            FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE,
            FOREIGN KEY (book_id) REFERENCES library_book(book_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS cbcs_elective_choice (
            choice_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            student_id BIGINT NOT NULL,
            academic_year VARCHAR(20) NOT NULL,
            semester INT NOT NULL,
            elective_type VARCHAR(50) NOT NULL,
            subject_id INT NOT NULL,
            status VARCHAR(50) DEFAULT 'SUBMITTED',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_cbcs_choice (student_id, academic_year, semester, elective_type),
            FOREIGN KEY (student_id) REFERENCES student(student_id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES subject(subject_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS student_support_ticket (
            ticket_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT NOT NULL,
            category VARCHAR(100) NOT NULL,
            subject VARCHAR(255) NOT NULL,
            description TEXT NOT NULL,
            priority VARCHAR(50) DEFAULT 'MEDIUM',
            status VARCHAR(50) DEFAULT 'OPEN',
            admin_response TEXT DEFAULT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            resolved_at TIMESTAMP NULL DEFAULT NULL,
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS faculty_study_material (
            material_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            faculty_id BIGINT NOT NULL,
            subject_id INT NOT NULL,
            title VARCHAR(255) NOT NULL,
            category VARCHAR(100) NOT NULL,
            file_name VARCHAR(255) NOT NULL,
            file_size VARCHAR(50) DEFAULT '2.4 MB',
            description TEXT,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (faculty_id) REFERENCES faculty(faculty_id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES subject(subject_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS faculty_document (
            doc_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            faculty_id BIGINT NOT NULL,
            doc_type VARCHAR(100) NOT NULL,
            title VARCHAR(255) NOT NULL,
            issued_by VARCHAR(200) DEFAULT 'University Administration',
            issue_year VARCHAR(20) DEFAULT '2024',
            file_name VARCHAR(255) NOT NULL,
            verification_status VARCHAR(50) DEFAULT 'VERIFIED',
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (faculty_id) REFERENCES faculty(faculty_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS faculty_quiz (
            quiz_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            faculty_id BIGINT NOT NULL,
            subject_id INT NOT NULL,
            title VARCHAR(255) NOT NULL,
            quiz_type VARCHAR(50) DEFAULT 'QUIZ',
            duration_mins INT DEFAULT 30,
            total_marks INT DEFAULT 20,
            total_questions INT DEFAULT 15,
            scheduled_date DATE NOT NULL,
            status VARCHAR(50) DEFAULT 'SCHEDULED',
            description TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (faculty_id) REFERENCES faculty(faculty_id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES subject(subject_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS faculty_online_class (
            class_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            faculty_id BIGINT NOT NULL,
            subject_id INT NOT NULL,
            topic VARCHAR(255) NOT NULL,
            platform VARCHAR(100) DEFAULT 'CAMPUSHUB_LIVE',
            meeting_url VARCHAR(500),
            scheduled_date DATE NOT NULL,
            start_time VARCHAR(50),
            end_time VARCHAR(50),
            passcode VARCHAR(100),
            status VARCHAR(50) DEFAULT 'UPCOMING',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (faculty_id) REFERENCES faculty(faculty_id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES subject(subject_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS faculty_support_task (
            task_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            faculty_id BIGINT NOT NULL,
            category VARCHAR(100) NOT NULL,
            title VARCHAR(255) NOT NULL,
            description TEXT NOT NULL,
            priority VARCHAR(50) DEFAULT 'MEDIUM',
            due_date DATE DEFAULT NULL,
            status VARCHAR(50) DEFAULT 'PENDING',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (faculty_id) REFERENCES faculty(faculty_id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)

    conn.commit()
    print("[+] Core and extended portal tables created.")

    cur.execute("SELECT COUNT(*) AS c FROM department")
    if cur.fetchone()["c"] == 0:
        print("[*] Seeding departments, courses, and subjects...")
        cur.execute("""
            INSERT INTO department (department_name, department_code) VALUES
            ('Computer Science & Engineering', 'CSE'),
            ('Information Technology', 'IT'),
            ('Electronics & Communication', 'ECE')
        """)
        conn.commit()

        cur.execute("""
            INSERT INTO course (course_name, course_code, duration_years, department_id, degree_level) VALUES
            ('B.Tech Computer Science & Engineering', 'BTECH_CSE', 4, 1, 'UG'),
            ('B.Tech Information Technology', 'BTECH_IT', 4, 2, 'UG')
        """)
        conn.commit()

        cur.execute("""
            INSERT INTO subject (subject_code, subject_name, credits, semester, department_id, subject_type) VALUES
            ('CSE3001', 'Artificial Intelligence & Machine Learning', 4, 3, 1, 'THEORY'),
            ('CSE3002', 'Cloud Computing & DevOps Architecture', 4, 3, 1, 'THEORY'),
            ('CSE2011', 'Computer Networks & Network Security', 3, 3, 1, 'THEORY'),
            ('CS301', 'Data Structures & Algorithms', 4, 3, 1, 'THEORY'),
            ('CS302', 'Database Management Systems', 4, 3, 1, 'THEORY'),
            ('CS303', 'DBMS Laboratory', 2, 3, 1, 'LAB'),
            ('PE401', 'Deep Learning & Computer Vision', 3, 5, 1, 'THEORY'),
            ('PE402', 'Blockchain & Distributed Ledgers', 3, 5, 1, 'THEORY'),
            ('OE401', 'FinTech & Quantitative Finance', 3, 5, 2, 'THEORY'),
            ('OE402', 'Renewable Energy & Smart Grids', 3, 5, 3, 'THEORY')
        """)
        conn.commit()

    cur.execute("SELECT COUNT(*) AS c FROM users")
    if cur.fetchone()["c"] == 0:
        print("[*] Seeding demo accounts (password: test123)...")
        cur.execute("""
            INSERT INTO users (first_name, last_name, email, phone, password_hash, role, status)
            VALUES ('Dr. Rajesh', 'Verma', 'director@campushub.com', '+91 9876543210', %s, 'SUPER_HEAD', 'ACTIVE')
        """, (h,))
        sh_uid = cur.lastrowid
        cur.execute("""
            INSERT INTO super_head (user_id, designation, date_of_birth, gender, qualification, joining_date, salary, address, city, state, pincode)
            VALUES (%s, 'Director & Super Head', '1975-08-15', 'MALE', 'Ph.D. in Computer Science', '2015-01-01', 250000.0, 'Campus Admin Block', 'New Delhi', 'Delhi', '110001')
        """, (sh_uid,))

        cur.execute("""
            INSERT INTO users (first_name, last_name, email, phone, password_hash, role, status)
            VALUES ('Vikram', 'Malhotra', 'admin@campushub.com', '+91 9876543211', %s, 'ADMIN', 'ACTIVE')
        """, (h,))
        admin_uid = cur.lastrowid
        cur.execute("""
            INSERT INTO admin (user_id, department_id, designation, date_of_birth, gender, qualification, joining_date, salary, address, city, state, pincode)
            VALUES (%s, 1, 'System Administrator', '1988-03-20', 'MALE', 'M.Tech CSE', '2019-06-15', 95000.0, 'Campus Staff Quarters A-12', 'New Delhi', 'Delhi', '110001')
        """, (admin_uid,))

        cur.execute("""
            INSERT INTO users (first_name, last_name, email, phone, password_hash, role, status)
            VALUES ('Dr. Amit', 'Sharma', 'faculty@campushub.com', '+91 9876543212', %s, 'FACULTY', 'ACTIVE')
        """, (h,))
        fac_uid = cur.lastrowid
        cur.execute("""
            INSERT INTO faculty (user_id, department_id, designation, qualification, specialization, date_of_birth, gender, joining_date, salary, address, city, state, pincode)
            VALUES (%s, 1, 'Associate Professor', 'Ph.D. in AI/ML', 'Data Science & Databases', '1982-11-10', 'MALE', '2018-07-01', 120000.0, 'Campus Staff Quarters B-04', 'New Delhi', 'Delhi', '110001')
        """, (fac_uid,))
        fac_id = cur.lastrowid

        cur.execute("""
            INSERT INTO users (first_name, last_name, email, phone, password_hash, role, status)
            VALUES ('Aarav', 'Patel', 'student@campushub.com', '+91 9876543213', %s, 'STUDENT', 'ACTIVE')
        """, (h,))
        stud_uid = cur.lastrowid
        cur.execute("""
            INSERT INTO student (user_id, enrollment_number, date_of_birth, gender, blood_group, father_name, mother_name, previous_qualification, previous_percentage, admission_date, department_id, address, city, state, pincode, student_status)
            VALUES (%s, 'PRN-2024-CSE-101', '2004-05-14', 'MALE', 'O+', 'Suresh Patel', 'Meena Patel', 'Class 12th CBSE', 92.4, '2023-08-01', 1, 'Hostel Room 304, Block C', 'New Delhi', 'Delhi', '110001', 'ACTIVE')
        """, (stud_uid,))
        student_id = cur.lastrowid

        cur.execute("""
            INSERT INTO student_enrollment (student_id, course_id, academic_year, semester, enrollment_date, status)
            VALUES (%s, 1, '2026-2027', 3, '2023-08-01', 'ACTIVE')
        """, (student_id,))

        cur.execute("SELECT subject_id, subject_code FROM subject ORDER BY subject_id LIMIT 5")
        sub_rows = cur.fetchall()
        for sr in sub_rows:
            cur.execute("INSERT IGNORE INTO faculty_subject (faculty_id, subject_id) VALUES (%s, %s)", (fac_id, sr['subject_id']))
            cur.execute("INSERT IGNORE INTO syllabus_tracker (subject_id, total_units, completed_units, completion_pct, last_updated) VALUES (%s, 5, 4, 85.0, CURRENT_DATE)", (sr['subject_id'],))

        if sub_rows:
            for idx, sr in enumerate(sub_rows[:3]):
                cur.execute("""
                    INSERT INTO class_session (subject_id, faculty_id, session_date, start_time, end_time, room_no, session_type)
                    VALUES (%s, %s, DATE_SUB(CURRENT_DATE, INTERVAL %s DAY), '09:00:00', '10:00:00', 'LH-302', 'LECTURE')
                """, (sr['subject_id'], fac_id, idx + 1))
                sess_id = cur.lastrowid
                cur.execute("""
                    INSERT INTO attendance (student_id, session_id, status, remarks)
                    VALUES (%s, %s, 'PRESENT', 'Regular attendance')
                """, (student_id, sess_id))

                cur.execute("""
                    INSERT INTO marks (student_id, subject_id, faculty_id, cca1, cca2, cca3, midterm, final_exam, total_marks, academic_year, semester)
                    VALUES (%s, %s, %s, 9, 8, 9, 18, 44, 88, '2026-2027', 3)
                """, (student_id, sr['subject_id'], fac_id))

        cur.execute("""
            INSERT INTO company (company_name, industry_type, location, company_description, website, contact_email)
            VALUES ('Google India', 'Cloud & AI Engineering', 'Bengaluru', 'Global technology leader in search, cloud, and AI systems.', 'https://careers.google.com', 'university-recruiting@google.com'),
                   ('Microsoft IDC', 'Enterprise Software', 'Hyderabad', 'Building intelligent cloud and productivity platforms.', 'https://careers.microsoft.com', 'campus@microsoft.com')
        """)
        comp_id = cur.lastrowid
        cur.execute("""
            INSERT INTO drive (company_id, drive_title, drive_date, job_role, job_location, package_in_lpa, role_description, minimum_cgpa, minimum_10th_percentage, minimum_12th_percentage, maximum_backlogs, eligible_degree, eligible_branch, application_deadline, created_by, drive_status)
            VALUES (%s, 'Software Engineer - University Grad 2027', '2026-12-20', 'Software Development Engineer', 'Hyderabad / Bengaluru', 32.50, 'Full-stack & distributed systems role for B.Tech CSE/IT graduates.', 7.50, 75.00, 75.00, 0, 'B.Tech', 'CSE / IT', '2026-12-15', %s, 'OPEN')
        """, (comp_id, admin_uid))

        cur.execute("""
            INSERT INTO notice (title, content, release_date, valid_till, target_role, created_by, is_active)
            VALUES ('Mid-Term Examination Schedule Announced', 'Mid-Term examinations for all B.Tech branches will commence from November 15, 2026. Hall tickets are accessible under your Examination portal.', '2026-10-15', '2026-11-20', 'ALL', %s, TRUE),
                   ('Campus Recruitment Drive - Google & Microsoft', 'Pre-placement talks for final and pre-final year students will be hosted on October 28, 2026 at the Main Auditorium.', '2026-10-18', '2026-10-29', 'STUDENT', %s, TRUE)
        """, (admin_uid, admin_uid))

        cur.execute("""
            INSERT INTO lost_found_item (item_type, title, category, description, location, current_custody, reported_by, contact_info, item_status, reported_date)
            VALUES ('FOUND', 'Silver Dell Laptop Charger (65W USB-C)', 'Electronics', 'Found near seat B-14 in Central Reading Hall with a blue Velcro strap.', 'Central Library - 2nd Floor', 'Central Security Desk (Gate 1)', %s, 'security@campushub.com', 'AVAILABLE', CURRENT_DATE),
                   ('LOST', 'Blue University ID Card & Lanyard', 'Documents / ID', 'Misplaced near Canteen Block after afternoon lab.', 'Main Cafeteria Courtyard', 'Owner Searching', %s, 'student@campushub.com', 'AVAILABLE', CURRENT_DATE)
        """, (admin_uid, stud_uid))

        cur.execute("""
            INSERT INTO library_book (isbn, title, author, category, shelf_location, available_copies, total_copies)
            VALUES ('978-0262046305', 'Introduction to Algorithms (CLRS 4th Ed.)', 'Thomas H. Cormen', 'Computer Science', 'Rack CS-A12', 4, 6),
                   ('978-0134685991', 'Effective Java (3rd Edition)', 'Joshua Bloch', 'Software Engineering', 'Rack CS-B04', 3, 5),
                   ('978-0262035613', 'Deep Learning', 'Ian Goodfellow, Yoshua Bengio', 'Artificial Intelligence', 'Rack AI-C02', 2, 3)
        """)
        book_id = cur.lastrowid
        cur.execute("""
            INSERT INTO library_issue (student_id, book_id, issue_date, due_date, status, fine_amount)
            VALUES (%s, %s, DATE_SUB(CURRENT_DATE, INTERVAL 5 DAY), DATE_ADD(CURRENT_DATE, INTERVAL 9 DAY), 'ISSUED', 0.00)
        """, (student_id, book_id))

        if sub_rows:
            cur.execute("""
                INSERT INTO faculty_study_material (faculty_id, subject_id, title, category, file_name, file_size, description)
                VALUES (%s, %s, 'Unit 1-3 Heuristic Search & A* Notes', 'LECTURE_NOTES', 'AI_Unit1_3_Notes.pdf', '3.2 MB', 'Comprehensive lecture slides and worked examples on BFS, DFS, Greedy Best-First, and A* Search.')
            """, (fac_id, sub_rows[0]['subject_id']))

            cur.execute("""
                INSERT INTO faculty_quiz (faculty_id, subject_id, title, quiz_type, duration_mins, total_marks, total_questions, scheduled_date, status, description)
                VALUES (%s, %s, 'AI Search & Logic Checkpoint Quiz', 'QUIZ', 25, 20, 15, DATE_ADD(CURRENT_DATE, INTERVAL 3 DAY), 'SCHEDULED', 'Covers Unit 1 and Unit 2.')
            """, (fac_id, sub_rows[0]['subject_id']))

            cur.execute("""
                INSERT INTO faculty_online_class (faculty_id, subject_id, topic, platform, meeting_url, scheduled_date, start_time, end_time, passcode, status)
                VALUES (%s, %s, 'Bayesian Networks & Probabilistic Inference', 'CAMPUSHUB_LIVE', 'https://meet.campushub.edu/ai-3001', DATE_ADD(CURRENT_DATE, INTERVAL 1 DAY), '11:00 AM', '12:00 PM', 'AI2026', 'UPCOMING')
            """, (fac_id, sub_rows[0]['subject_id']))

        cur.execute("""
            INSERT INTO faculty_document (faculty_id, doc_type, title, issued_by, issue_year, file_name, verification_status)
            VALUES (%s, 'DEGREE_CERTIFICATE', 'Ph.D. Degree Certificate - AI & Machine Learning', 'IIT Delhi', '2018', 'PhD_Certificate_AmitSharma.pdf', 'VERIFIED')
        """, (fac_id,))

        cur.execute("""
            INSERT INTO faculty_support_task (faculty_id, category, title, description, priority, due_date, status)
            VALUES (%s, 'LAB_EQUIPMENT', 'GPU Workstation Driver Update in Lab-402', 'Update CUDA toolkit on 12 lab nodes before practical exams.', 'MEDIUM', DATE_ADD(CURRENT_DATE, INTERVAL 5 DAY), 'PENDING')
        """, (fac_id,))

        cur.execute("""
            INSERT INTO student_support_ticket (user_id, category, subject, description, priority, status, admin_response)
            VALUES (%s, 'ACADEMIC', 'Bonafide Certificate Request for Internship', 'Requesting an official bonafide certificate for summer internship verification.', 'LOW', 'RESOLVED', 'Approved and available for pickup at Registrar Window 2.')
        """, (stud_uid,))

        conn.commit()
        print("[+] Demo accounts, subjects, marks, attendance, drives, library & faculty data seeded.")

    cur.close()
    conn.close()

    print("[*] Running expand_database...")
    expand_db()

    seed_admin_extensions(h)
    print("[+] All database tables and demo credentials are fully initialized!")


def _ensure_column(cur, table_name, col_name, col_def):
    cur.execute(
        "SELECT COUNT(*) AS c FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
        (table_name, col_name),
    )
    if cur.fetchone()["c"] == 0:
        cur.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")


def seed_admin_extensions(password_hash):
    conn = create_connection()
    cur = conn.cursor(dictionary=True)

    _ensure_column(cur, "department", "hod_faculty_id", "BIGINT DEFAULT NULL")
    _ensure_column(cur, "department", "description", "TEXT DEFAULT NULL")
    _ensure_column(cur, "marks", "is_published", "BOOLEAN DEFAULT TRUE")
    _ensure_column(cur, "student_support_ticket", "assigned_department_id", "INT DEFAULT NULL")
    _ensure_column(cur, "student_support_ticket", "assigned_to", "VARCHAR(150) DEFAULT NULL")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS system_setting (
            setting_key VARCHAR(100) PRIMARY KEY,
            setting_value VARCHAR(255) NOT NULL,
            category VARCHAR(50) DEFAULT 'GENERAL',
            label VARCHAR(150) NOT NULL,
            description TEXT DEFAULT NULL,
            updated_by BIGINT DEFAULT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    """)
    conn.commit()

    default_settings = [
        ("university_name", "CampusHub Institute of Technology", "GENERAL", "Institution Name", "Displayed across portals, hall tickets, and transcripts."),
        ("current_academic_year", "2026-2027", "ACADEMIC", "Current Academic Year", "Active institutional academic cycle."),
        ("active_semester", "3", "ACADEMIC", "Active Semester", "Current running odd/even semester number."),
        ("min_attendance_threshold", "75", "ATTENDANCE", "Minimum Attendance Threshold (%)", "Minimum attendance required for exam hall-ticket eligibility."),
        ("exam_result_visibility", "PUBLISHED", "EXAMINATION", "Exam Result Visibility", "Controls whether published marks are visible to students."),
        ("registration_open", "ENABLED", "ACCESS", "New Account Provisioning", "Controls self-service and administrative onboarding status."),
        ("maintenance_mode", "DISABLED", "SECURITY", "Portal Maintenance Mode", "Restricts non-admin access during scheduled maintenance."),
        ("session_timeout_minutes", "60", "SECURITY", "Session Timeout (Minutes)", "Idle session expiration policy for all portal users."),
    ]
    for key, val, cat, lbl, desc in default_settings:
        cur.execute("""
            INSERT IGNORE INTO system_setting (setting_key, setting_value, category, label, description)
            VALUES (%s, %s, %s, %s, %s)
        """, (key, val, cat, lbl, desc))
    conn.commit()

    cur.execute("SELECT department_id, department_code FROM department ORDER BY department_id")
    dept_map = {d["department_code"]: d["department_id"] for d in cur.fetchall()}
    cse_id = dept_map.get("CSE", 1)
    it_id = dept_map.get("IT", cse_id)
    ece_id = dept_map.get("ECE", cse_id)

    extra_subjects = [
        ("IT301", "Web Engineering & Distributed Systems", 4, 3, it_id, "THEORY"),
        ("IT302", "Information Security & Cryptography", 3, 4, it_id, "THEORY"),
        ("EC301", "Digital Signal Processing", 4, 3, ece_id, "THEORY"),
        ("EC302", "VLSI Design & Embedded Systems", 4, 4, ece_id, "LAB"),
    ]
    for scode, sname, cr, sem, did, stype in extra_subjects:
        cur.execute("""
            INSERT IGNORE INTO subject (subject_code, subject_name, credits, semester, department_id, subject_type)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (scode, sname, cr, sem, did, stype))
    conn.commit()

    extra_faculty = [
        ("Dr. Priya", "Nair", "priya.nair@campushub.com", "+91 9811022001", cse_id, "Professor & HOD", "Ph.D. in Distributed Systems", "Cloud & Microservices", "1979-04-12", "FEMALE", "2016-07-01", 155000.0, "FULL_TIME"),
        ("Prof. Rohan", "Kulkarni", "rohan.kulkarni@campushub.com", "+91 9811022002", it_id, "Associate Professor & HOD", "Ph.D. in Cybersecurity", "Network & App Security", "1983-09-21", "MALE", "2018-01-15", 132000.0, "FULL_TIME"),
        ("Dr. Meera", "Deshmukh", "meera.deshmukh@campushub.com", "+91 9811022003", ece_id, "Professor & HOD", "Ph.D. in VLSI Design", "Embedded AI & VLSI", "1978-12-03", "FEMALE", "2015-08-10", 160000.0, "FULL_TIME"),
        ("Ananya", "Iyer", "ananya.iyer@campushub.com", "+91 9811022004", cse_id, "Assistant Professor", "M.Tech Computer Science", "Algorithms & Theory", "1991-06-18", "FEMALE", "2022-07-18", 82000.0, "PART_TIME"),
    ]
    for fn, ln, email, phone, did, desig, qual, spec, dob, gen, jdate, sal, emp_type in extra_faculty:
        cur.execute("SELECT user_id FROM users WHERE email = %s", (email,))
        if not cur.fetchone():
            cur.execute("""
                INSERT INTO users (first_name, last_name, email, phone, password_hash, role, status)
                VALUES (%s, %s, %s, %s, %s, 'FACULTY', 'ACTIVE')
            """, (fn, ln, email, phone, password_hash))
            uid = cur.lastrowid
            cur.execute("""
                INSERT INTO faculty (user_id, department_id, designation, qualification, specialization, date_of_birth, gender, joining_date, salary, employment_type, address, city, state, pincode, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Faculty Quarters Campus East', 'New Delhi', 'Delhi', '110001', 'ACTIVE')
            """, (uid, did, desig, qual, spec, dob, gen, jdate, sal, emp_type))
    conn.commit()

    cur.execute("SELECT department_id, hod_faculty_id FROM department")
    for d in cur.fetchall():
        if not d["hod_faculty_id"]:
            cur.execute("SELECT faculty_id FROM faculty WHERE department_id = %s ORDER BY salary DESC LIMIT 1", (d["department_id"],))
            f_row = cur.fetchone()
            if f_row:
                cur.execute("UPDATE department SET hod_faculty_id = %s WHERE department_id = %s", (f_row["faculty_id"], d["department_id"]))
    conn.commit()

    cur.execute("SELECT subject_id, department_id FROM subject")
    for sub in cur.fetchall():
        cur.execute("SELECT faculty_id FROM faculty WHERE department_id = %s LIMIT 1", (sub["department_id"],))
        f_row = cur.fetchone()
        if f_row:
            cur.execute("INSERT IGNORE INTO faculty_subject (faculty_id, subject_id) VALUES (%s, %s)", (f_row["faculty_id"], sub["subject_id"]))
    conn.commit()

    extra_students = [
        ("Diya", "Kapoor", "diya.kapoor@campushub.com", "+91 9822011001", "PRN-2024-CSE-102", "2004-08-22", "FEMALE", "A+", "Rajiv Kapoor", "Sunita Kapoor", "Class 12th CBSE", 94.6, cse_id, "ACTIVE"),
        ("Kabir", "Mehta", "kabir.mehta@campushub.com", "+91 9822011002", "PRN-2024-CSE-103", "2004-02-11", "MALE", "B+", "Vikash Mehta", "Neha Mehta", "Class 12th ICSE", 86.2, cse_id, "ACTIVE"),
        ("Ishita", "Rao", "ishita.rao@campushub.com", "+91 9822011003", "PRN-2024-IT-201", "2004-11-05", "FEMALE", "O-", "Prakash Rao", "Kavita Rao", "Class 12th State", 91.0, it_id, "ACTIVE"),
        ("Siddharth", "Joshi", "siddharth.joshi@campushub.com", "+91 9822011004", "PRN-2024-IT-202", "2003-12-19", "MALE", "AB+", "Mahesh Joshi", "Pooja Joshi", "Class 12th CBSE", 81.5, it_id, "ACTIVE"),
        ("Nandini", "Verma", "nandini.verma@campushub.com", "+91 9822011005", "PRN-2024-ECE-301", "2004-07-30", "FEMALE", "B-", "Alok Verma", "Rekha Verma", "Class 12th CBSE", 89.4, ece_id, "ACTIVE"),
        ("Arjun", "Malik", "arjun.malik@campushub.com", "+91 9822011006", "PRN-2023-ECE-302", "2003-04-09", "MALE", "A-", "Deepak Malik", "Seema Malik", "Diploma ECE", 78.0, ece_id, "SUSPENDED"),
    ]
    for fn, ln, email, phone, prn, dob, gen, bg, father, mother, pqual, ppct, did, sstatus in extra_students:
        cur.execute("SELECT user_id FROM users WHERE email = %s", (email,))
        if not cur.fetchone():
            ustatus = "ACTIVE" if sstatus == "ACTIVE" else "INACTIVE"
            cur.execute("""
                INSERT INTO users (first_name, last_name, email, phone, password_hash, role, status)
                VALUES (%s, %s, %s, %s, %s, 'STUDENT', %s)
            """, (fn, ln, email, phone, password_hash, ustatus))
            uid = cur.lastrowid
            cur.execute("""
                INSERT INTO student (user_id, enrollment_number, date_of_birth, gender, blood_group, father_name, mother_name, previous_qualification, previous_percentage, admission_date, department_id, address, city, state, pincode, student_status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, '2024-08-01', %s, 'Campus Hostel Block B', 'New Delhi', 'Delhi', '110001', %s)
            """, (uid, prn, dob, gen, bg, father, mother, pqual, ppct, did, sstatus))
            sid = cur.lastrowid
            cur.execute("SELECT course_id FROM course WHERE department_id = %s LIMIT 1", (did,))
            c_row = cur.fetchone()
            cid = c_row["course_id"] if c_row else 1
            cur.execute("""
                INSERT INTO student_enrollment (student_id, course_id, academic_year, semester, enrollment_date, status)
                VALUES (%s, %s, '2026-2027', 3, '2024-08-01', 'ACTIVE')
            """, (sid, cid))
    conn.commit()

    cur.execute("SELECT COUNT(*) AS c FROM attendance")
    if cur.fetchone()["c"] <= 5:
        cur.execute("SELECT student_id, department_id FROM student ORDER BY student_id")
        students = cur.fetchall()
        cur.execute("SELECT session_id, subject_id FROM class_session ORDER BY session_id")
        sessions = cur.fetchall()

        if len(sessions) < 6:
            cur.execute("SELECT subject_id, faculty_id FROM faculty_subject LIMIT 4")
            for idx, fs in enumerate(cur.fetchall()):
                cur.execute("""
                    INSERT INTO class_session (subject_id, faculty_id, session_date, start_time, end_time, room_no, session_type)
                    VALUES (%s, %s, DATE_SUB(CURRENT_DATE, INTERVAL %s DAY), '11:00:00', '12:00:00', 'LH-204', 'LECTURE')
                """, (fs["subject_id"], fs["faculty_id"], idx + 4))
            conn.commit()
            cur.execute("SELECT session_id, subject_id FROM class_session ORDER BY session_id")
            sessions = cur.fetchall()

        for s_idx, stu in enumerate(students):
            for sess_idx, sess in enumerate(sessions):
                if s_idx in (2, 4):
                    att_status = "PRESENT" if sess_idx % 3 == 0 else "ABSENT"
                else:
                    att_status = "ABSENT" if (s_idx == 1 and sess_idx == 0) else "PRESENT"
                cur.execute("""
                    INSERT IGNORE INTO attendance (student_id, session_id, status, remarks)
                    VALUES (%s, %s, %s, 'Recorded in ERP register')
                """, (stu["student_id"], sess["session_id"], att_status))
        conn.commit()

    cur.execute("SELECT COUNT(*) AS c FROM marks")
    if cur.fetchone()["c"] <= 4:
        cur.execute("SELECT student_id, department_id FROM student WHERE student_status = 'ACTIVE'")
        active_students = cur.fetchall()
        for idx, stu in enumerate(active_students):
            cur.execute("SELECT subject_id FROM subject WHERE department_id = %s LIMIT 2", (stu["department_id"],))
            dept_subs = cur.fetchall()
            cur.execute("SELECT faculty_id FROM faculty WHERE department_id = %s LIMIT 1", (stu["department_id"],))
            f_row = cur.fetchone()
            fid = f_row["faculty_id"] if f_row else 1
            for s_i, sub in enumerate(dept_subs):
                cca1, cca2, cca3 = 8 + (idx % 3), 7 + ((idx + s_i) % 4), 8 + (s_i % 3)
                mid, fin = 15 + (idx % 5), 36 + ((idx * 3) % 12)
                tot = cca1 + cca2 + cca3 + mid + fin
                cur.execute("""
                    INSERT IGNORE INTO marks (student_id, subject_id, faculty_id, cca1, cca2, cca3, midterm, final_exam, total_marks, academic_year, semester, is_published)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, '2026-2027', 3, TRUE)
                """, (stu["student_id"], sub["subject_id"], fid, cca1, cca2, cca3, mid, fin, tot))
        conn.commit()

    cur.execute("SELECT COUNT(*) AS c FROM leave_request")
    if cur.fetchone()["c"] == 0:
        cur.execute("SELECT user_id, role FROM users WHERE role IN ('STUDENT', 'FACULTY') ORDER BY user_id LIMIT 6")
        l_users = cur.fetchall()
        cur.execute("SELECT user_id FROM users WHERE role = 'ADMIN' LIMIT 1")
        adm = cur.fetchone()
        adm_uid = adm["user_id"] if adm else 1
        leave_templates = [
            ("MEDICAL", "INITIAL_STAGE", "Seasonal viral fever and rest advised by campus clinic.", None, None),
            ("ACADEMIC", "PROCESSING", "Presenting research paper at IEEE Student Symposium.", adm_uid, "Forwarded for conference schedule verification."),
            ("CASUAL", "APPROVED", "Family wedding ceremony out of station.", adm_uid, "Approved; make-up classes arranged."),
            ("ACADEMIC", "INITIAL_STAGE", "Attending AICTE Faculty Development Workshop at IIT Delhi.", None, None),
            ("CASUAL", "REJECTED", "Personal travel during mid-term assessment week.", adm_uid, "Cannot approve during examination week."),
        ]
        for idx, u in enumerate(l_users[:len(leave_templates)]):
            ltype, lstat, reason, rev_by, rev_comm = leave_templates[idx]
            cur.execute("""
                INSERT INTO leave_request (user_id, from_date, to_date, reason, leave_type, curr_status, reviewed_by, reviewer_comment)
                VALUES (%s, DATE_ADD(CURRENT_DATE, INTERVAL %s DAY), DATE_ADD(CURRENT_DATE, INTERVAL %s DAY), %s, %s, %s, %s, %s)
            """, (u["user_id"], idx + 2, idx + 4, reason, ltype, lstat, rev_by, rev_comm))
        conn.commit()

    cur.execute("SELECT COUNT(*) AS c FROM student_support_ticket")
    if cur.fetchone()["c"] <= 1:
        cur.execute("SELECT user_id FROM users WHERE role = 'STUDENT' ORDER BY user_id LIMIT 3")
        s_uids = [r["user_id"] for r in cur.fetchall()]
        cur.execute("SELECT user_id FROM users WHERE role = 'FACULTY' ORDER BY user_id LIMIT 2")
        f_uids = [r["user_id"] for r in cur.fetchall()]
        grievances = [
            (s_uids[0] if s_uids else 1, "INFRASTRUCTURE", "Projector calibration issue in Lecture Hall LH-302", "HDMI input flickers during morning lectures.", "HIGH", "OPEN", cse_id, "CSE Lab Maintenance", None),
            (s_uids[1] if len(s_uids) > 1 else (s_uids[0] if s_uids else 1), "EXAMINATION", "Discrepancy in Mid-Term Internal Assessment total", "LCA-2 marks not reflected in provisional tally.", "URGENT", "IN_PROGRESS", cse_id, "Dr. Priya Nair (HOD CSE)", "Reviewing faculty grading register."),
            (f_uids[0] if f_uids else 1, "IT_SERVICES", "Wi-Fi dead zone in Faculty Wing B-Block", "Frequent drops during live online class broadcasts.", "MEDIUM", "OPEN", it_id, "Campus Network Operations", None),
            (s_uids[-1] if s_uids else 1, "HOSTEL_TRANSPORT", "Shuttle timing alignment with evening lab batch", "Evening 5:30 PM lab students miss the 5:15 PM shuttle.", "LOW", "RESOLVED", ece_id, "Transport Cell", "Additional 5:45 PM shuttle added on weekdays."),
        ]
        for uid, cat, subj, desc, prio, stat, adid, ato, resp in grievances:
            cur.execute("""
                INSERT INTO student_support_ticket (user_id, category, subject, description, priority, status, assigned_department_id, assigned_to, admin_response)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (uid, cat, subj, desc, prio, stat, adid, ato, resp))
        conn.commit()

    cur.execute("SELECT COUNT(*) AS c FROM audit_log")
    if cur.fetchone()["c"] < 3:
        cur.execute("SELECT user_id, role FROM users ORDER BY user_id LIMIT 4")
        u_rows = cur.fetchall()
        sample_logs = [
            ("LOGIN", "users", "Authenticated into CampusHub ERP portal"),
            ("INSERT", "department", "Initialized academic department & HOD structure"),
            ("UPDATE", "system_setting", "Verified 2026-2027 academic year configuration"),
            ("APPROVE", "leave_request", "Reviewed institutional leave workflow"),
        ]
        for idx, (act, tbl, desc) in enumerate(sample_logs):
            u = u_rows[idx % len(u_rows)]
            cur.execute("""
                INSERT INTO audit_log (user_id, action, table_name, record_id, description, ip_address)
                VALUES (%s, %s, %s, %s, %s, '127.0.0.1')
            """, (u["user_id"], act, tbl, idx + 1, desc))
        conn.commit()

    cur.close()
    conn.close()


if __name__ == '__main__':
    init_database()
