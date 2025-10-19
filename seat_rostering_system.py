import streamlit as st
import pandas as pd
import sqlite3
from datetime import datetime, timedelta
import calendar as cal
import hashlib
import os
import re
import shutil

# ============================================================================
# CONFIGURATION
# ============================================================================
SEAT_DB = 'seat_roster.db'
AUTH_DB = 'user_auth.db'
BOOKING_WINDOW_DAYS = 21

TIME_SLOTS = [
    ("08:00", "06:00"), ("09:00", "19:00"), ("12:00", "22:00"),
    ("17:00", "03:00"), ("18:00", "04:00")
]

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================
def get_time_slot_display(start_time, end_time):
    """Format time slot for display"""
    return f"{start_time} - {end_time}"

def hash_password(password):
    """Hash password with salt"""
    salt = os.urandom(32)
    password_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)
    return salt.hex(), password_hash.hex()

def verify_password(stored_salt, stored_password_hash, provided_password):
    """Verify password against stored hash"""
    salt = bytes.fromhex(stored_salt)
    stored_hash = bytes.fromhex(stored_password_hash)
    password_hash = hashlib.pbkdf2_hmac('sha256', provided_password.encode('utf-8'), salt, 100000)
    return password_hash == stored_hash

def validate_password_strength(password):
    """Validate password strength"""
    errors = []
    if len(password) < 8:
        errors.append("Password must be at least 8 characters")
    if not re.search(r"[A-Z]", password):
        errors.append("Must contain uppercase letter")
    if not re.search(r"[a-z]", password):
        errors.append("Must contain lowercase letter")
    if not re.search(r"\d", password):
        errors.append("Must contain number")
    if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", password):
        errors.append("Must contain special character")
    return errors

def validate_email(email):
    """Validate email format"""
    if not email:
        return True
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

# ============================================================================
# CSS STYLING
# ============================================================================
def apply_modern_css():
    """Apply beautiful modern CSS styling"""
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    * { font-family: 'Inter', sans-serif; }
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}

    .modern-seat-available {
        background: linear-gradient(135deg, #84fab0 0%, #8fd3f4 100%);
        color: #1a1a1a;
        border: none;
        padding: 12px;
        margin: 3px;
        text-align: center;
        border-radius: 10px;
        font-weight: 600;
        min-height: 65px;
        font-size: 11px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        transition: all 0.3s ease;
        cursor: pointer;
    }

    .modern-seat-available:hover {
        transform: translateY(-3px);
        box-shadow: 0 6px 12px rgba(0,0,0,0.15);
    }

    .modern-seat-booked {
        background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
        color: white;
        border: none;
        padding: 12px;
        margin: 3px;
        text-align: center;
        border-radius: 10px;
        font-weight: 600;
        min-height: 65px;
        font-size: 10px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    }

    .modern-seat-manager {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        border: none;
        padding: 12px;
        margin: 3px;
        text-align: center;
        border-radius: 10px;
        font-weight: 600;
        min-height: 65px;
        font-size: 11px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        transition: all 0.3s ease;
        cursor: pointer;
    }

    .modern-seat-manager:hover {
        transform: translateY(-3px);
        box-shadow: 0 6px 12px rgba(0,0,0,0.15);
    }

    h1, h2, h3 {
        font-weight: 700 !important;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }

    .stButton>button {
        border-radius: 10px;
        font-weight: 600;
        transition: all 0.3s ease;
        border: none;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }

    .stButton>button:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 8px rgba(0,0,0,0.15);
    }

    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #667eea 0%, #764ba2 100%);
    }

    section[data-testid="stSidebar"] * {
        color: white !important;
    }
    </style>
    """, unsafe_allow_html=True)

# ============================================================================
# DATABASE INITIALIZATION
# ============================================================================
def force_recreate_databases():
    """Force recreate databases with correct schema - runs on first load"""
    needs_recreate = False

    # Check seat_roster.db
    if os.path.exists(SEAT_DB):
        try:
            conn = sqlite3.connect(SEAT_DB)
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(bookings)")
            columns = [col[1] for col in cursor.fetchall()]
            if 'start_time' not in columns or 'created_by' not in columns:
                needs_recreate = True
            conn.close()
        except:
            needs_recreate = True
    else:
        needs_recreate = True

    # Check user_auth.db
    if os.path.exists(AUTH_DB):
        try:
            conn = sqlite3.connect(AUTH_DB)
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(users)")
            columns = [col[1] for col in cursor.fetchall()]
            if 'created_by' not in columns:
                needs_recreate = True
            conn.close()
        except:
            needs_recreate = True
    else:
        needs_recreate = True

    if needs_recreate:
        st.info("🔧 Initializing databases with correct schema...")

        # Backup and delete old databases
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        for db_file in [SEAT_DB, AUTH_DB]:
            if os.path.exists(db_file):
                backup_name = f"{db_file}.backup_{timestamp}"
                try:
                    shutil.copy2(db_file, backup_name)
                except:
                    pass
                os.remove(db_file)

        # Create fresh databases
        create_fresh_databases()
        st.success("✅ Databases initialized successfully!")
        st.rerun()

def create_fresh_databases():
    """Create fresh databases with complete correct schema"""

    # Create seat_roster.db
    conn = sqlite3.connect(SEAT_DB)
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE seats (
        seat_id INTEGER PRIMARY KEY,
        row_num INTEGER NOT NULL,
        col_num INTEGER NOT NULL,
        is_manager_seat BOOLEAN NOT NULL,
        seat_type TEXT NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        seat_id INTEGER NOT NULL,
        employee_name TEXT NOT NULL,
        employee_id TEXT NOT NULL,
        employee_type TEXT NOT NULL,
        booking_date DATE NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        booking_duration_hours INTEGER NOT NULL DEFAULT 1,
        week_start DATE NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        created_by TEXT NOT NULL DEFAULT 'system',
        booking_status TEXT DEFAULT 'active',
        FOREIGN KEY (seat_id) REFERENCES seats (seat_id),
        UNIQUE(seat_id, booking_date, start_time, end_time)
    )
    """)

    cursor.execute("""
    CREATE TABLE time_slots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        slot_name TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        slot_order INTEGER NOT NULL,
        is_active BOOLEAN DEFAULT 1
    )
    """)

    cursor.execute("""
    CREATE TABLE holidays (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        holiday_date DATE NOT NULL UNIQUE,
        description TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Populate time slots
    for i, (start, end) in enumerate(TIME_SLOTS):
        cursor.execute("""
        INSERT INTO time_slots (slot_name, start_time, end_time, slot_order, is_active)
        VALUES (?, ?, ?, ?, 1)
        """, (get_time_slot_display(start, end), start, end, i + 1))

    # Populate 100 seats
    seats_data = []
    for row in range(10):
        for col in range(10):
            seat_id = row * 10 + col + 1
            is_manager_seat = (row == 0 or row == 9 or col == 0 or col == 9)
            seat_type = 'Manager' if is_manager_seat else 'Associate'
            seats_data.append((seat_id, row, col, is_manager_seat, seat_type))

    cursor.executemany("""
    INSERT INTO seats (seat_id, row_num, col_num, is_manager_seat, seat_type)
    VALUES (?, ?, ?, ?, ?)
    """, seats_data)

    conn.commit()
    conn.close()

    # Create user_auth.db
    conn = sqlite3.connect(AUTH_DB)
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        salt TEXT NOT NULL,
        full_name TEXT NOT NULL,
        email TEXT,
        phone TEXT,
        employee_id TEXT UNIQUE,
        department TEXT,
        user_type TEXT NOT NULL CHECK (user_type IN ('employee', 'manager', 'admin')),
        is_active BOOLEAN DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_login TIMESTAMP,
        password_changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        created_by TEXT DEFAULT 'system'
    )
    """)

    # Create default admin
    salt, password_hash = hash_password('admin123')
    cursor.execute("""
    INSERT INTO users (username, password_hash, salt, full_name, email, user_type, employee_id, created_by)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, ('admin', password_hash, salt, 'System Administrator', 'admin@company.com', 'admin', 'ADMIN001', 'system'))

    conn.commit()
    conn.close()

# ============================================================================
# AUTHENTICATION FUNCTIONS
# ============================================================================
def authenticate_user(username, password):
    """Authenticate user credentials"""
    conn = sqlite3.connect(AUTH_DB)
    cursor = conn.cursor()
    cursor.execute("""
    SELECT id, password_hash, salt, full_name, email, user_type, is_active, employee_id, department
    FROM users WHERE username = ?
    """, (username,))
    user_data = cursor.fetchone()
    conn.close()

    if user_data and user_data[6]:
        user_id, stored_hash, salt, full_name, email, user_type, is_active, employee_id, department = user_data
        if verify_password(salt, stored_hash, password):
            conn = sqlite3.connect(AUTH_DB)
            cursor = conn.cursor()
            cursor.execute('UPDATE users SET last_login = ? WHERE id = ?', (datetime.now(), user_id))
            conn.commit()
            conn.close()
            return {
                'user_id': user_id, 'username': username, 'full_name': full_name,
                'email': email, 'user_type': user_type, 'employee_id': employee_id,
                'department': department
            }
    return None

def register_user(username, password, full_name, email, phone, employee_id, department, user_type, created_by_user=None):
    """Register new user"""
    conn = sqlite3.connect(AUTH_DB)
    cursor = conn.cursor()
    try:
        errors = []
        cursor.execute('SELECT COUNT(*) FROM users WHERE username = ?', (username,))
        if cursor.fetchone()[0] > 0:
            errors.append("Username already exists")
        cursor.execute('SELECT COUNT(*) FROM users WHERE employee_id = ?', (employee_id,))
        if cursor.fetchone()[0] > 0:
            errors.append("Employee ID already exists")
        password_errors = validate_password_strength(password)
        errors.extend(password_errors)
        if email and not validate_email(email):
            errors.append("Invalid email format")
        if not all([username, password, full_name, employee_id]):
            errors.append("All required fields must be filled")
        if errors:
            conn.close()
            return False, errors

        salt, password_hash = hash_password(password)
        created_by = created_by_user['username'] if created_by_user else 'self-registration'

        cursor.execute("""
        INSERT INTO users (username, password_hash, salt, full_name, email, phone, 
                          employee_id, department, user_type, is_active, created_by)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
        """, (username, password_hash, salt, full_name, email, phone, employee_id, department, user_type, created_by))

        conn.commit()
        conn.close()
        return True, ["User registered successfully!"]
    except Exception as e:
        conn.close()
        return False, [f"Registration failed: {str(e)}"]

def change_password(user_id, current_password, new_password):
    """Change user password"""
    conn = sqlite3.connect(AUTH_DB)
    cursor = conn.cursor()
    try:
        cursor.execute('SELECT password_hash, salt FROM users WHERE id = ?', (user_id,))
        result = cursor.fetchone()
        if not result:
            conn.close()
            return False, ["User not found"]
        stored_hash, salt = result
        if not verify_password(salt, stored_hash, current_password):
            conn.close()
            return False, ["Current password is incorrect"]
        password_errors = validate_password_strength(new_password)
        if password_errors:
            conn.close()
            return False, password_errors
        new_salt, new_password_hash = hash_password(new_password)
        cursor.execute("""
        UPDATE users SET password_hash = ?, salt = ?, password_changed_at = ? WHERE id = ?
        """, (new_password_hash, new_salt, datetime.now(), user_id))
        conn.commit()
        conn.close()
        return True, ["Password changed successfully!"]
    except Exception as e:
        conn.close()
        return False, [f"Password change failed: {str(e)}"]

# ============================================================================
# DATABASE QUERY FUNCTIONS
# ============================================================================
def execute_seat_query(query, params=None, fetch=False):
    """Execute query on seat database"""
    conn = sqlite3.connect(SEAT_DB)
    cursor = conn.cursor()
    try:
        if params:
            cursor.execute(query, params)
        else:
            cursor.execute(query)
        if fetch:
            result = cursor.fetchall()
            conn.close()
            return result
        else:
            conn.commit()
            conn.close()
            return True
    except Exception as e:
        conn.close()
        st.error(f"Database error: {str(e)}")
        return False

def get_seats_data():
    """Get all seats data"""
    query = "SELECT seat_id, row_num, col_num, is_manager_seat, seat_type FROM seats ORDER BY seat_id"
    result = execute_seat_query(query, fetch=True)
    if result:
        return pd.DataFrame(result, columns=['seat_id', 'row_num', 'col_num', 'is_manager_seat', 'seat_type'])
    return pd.DataFrame()

def get_manager_seats():
    """Get manager seats"""
    query = "SELECT seat_id FROM seats WHERE is_manager_seat = 1 ORDER BY seat_id"
    result = execute_seat_query(query, fetch=True)
    return [row[0] for row in result] if result else []

def get_associate_seats():
    """Get associate seats"""
    query = "SELECT seat_id FROM seats WHERE is_manager_seat = 0 ORDER BY seat_id"
    result = execute_seat_query(query, fetch=True)
    return [row[0] for row in result] if result else []

def check_seat_availability_with_time(seat_id, date, start_time, end_time):
    """Check if seat is available for specific time slot"""
    query = """
    SELECT COUNT(*) FROM bookings 
    WHERE seat_id = ? AND booking_date = ? AND start_time = ? AND end_time = ? AND booking_status = 'active'
    """
    result = execute_seat_query(query, (seat_id, date, start_time, end_time), fetch=True)
    return result[0][0] == 0 if result else True

def get_seat_occupant_with_time(seat_id, date, start_time, end_time):
    """Get seat occupant for specific time slot"""
    query = """
    SELECT employee_name, employee_id, employee_type FROM bookings 
    WHERE seat_id = ? AND booking_date = ? AND start_time = ? AND end_time = ? AND booking_status = 'active'
    """
    result = execute_seat_query(query, (seat_id, date, start_time, end_time), fetch=True)
    if result:
        return {'name': result[0][0], 'id': result[0][1], 'type': result[0][2]}
    return None

def get_bookings_count_for_date(date):
    """Get total bookings for a specific date"""
    query = """
    SELECT COUNT(DISTINCT seat_id) FROM bookings 
    WHERE booking_date = ? AND booking_status = 'active'
    """
    result = execute_seat_query(query, (date,), fetch=True)
    return result[0][0] if result else 0

def make_booking_with_time(user, seat_id, date, time_slots, created_by):
    """Make booking with time slots"""
    conn = sqlite3.connect(SEAT_DB)
    cursor = conn.cursor()
    try:
        duration = len(time_slots)
        for start_time, end_time in time_slots:
            cursor.execute("""
            INSERT INTO bookings (seat_id, employee_name, employee_id, employee_type, 
                                booking_date, start_time, end_time, booking_duration_hours,
                                week_start, created_by, booking_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active')
            """, (seat_id, user['full_name'], user['employee_id'], user['user_type'], 
                  date, start_time, end_time, duration, date, created_by))
        conn.commit()
        conn.close()
        return True, ["Booking successful!"]
    except sqlite3.IntegrityError:
        conn.close()
        return False, ["Seat already booked for selected time slots"]
    except Exception as e:
        conn.close()
        return False, [f"Booking failed: {str(e)}"]

def cancel_booking(booking_id, cancelled_by):
    """Cancel a booking"""
    conn = sqlite3.connect(SEAT_DB)
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
        conn.commit()
        conn.close()
        return True, "Booking cancelled successfully"
    except Exception as e:
        conn.close()
        return False, f"Cancellation failed: {str(e)}"

def get_all_bookings():
    """Get all bookings"""
    query = """
    SELECT id, seat_id, employee_name, employee_id, employee_type, 
           booking_date, start_time, end_time, booking_duration_hours, created_by, created_at
    FROM bookings 
    WHERE booking_status = 'active'
    ORDER BY booking_date DESC, start_time ASC
    """
    result = execute_seat_query(query, fetch=True)
    if result:
        return pd.DataFrame(result, columns=[
            'id', 'seat_id', 'employee_name', 'employee_id', 'employee_type',
            'booking_date', 'start_time', 'end_time', 'duration_hours', 'created_by', 'created_at'
        ])
    return pd.DataFrame()

def get_user_by_employee_id(employee_id):
    """Get user details by employee ID"""
    conn = sqlite3.connect(AUTH_DB)
    cursor = conn.cursor()
    cursor.execute("""
    SELECT id, full_name, user_type, email, department, employee_id
    FROM users WHERE employee_id = ?
    """, (employee_id,))
    result = cursor.fetchone()
    conn.close()
    if result:
        return {
            'user_id': result[0], 'full_name': result[1], 'user_type': result[2],
            'email': result[3], 'department': result[4], 'employee_id': result[5]
        }
    return None

def get_all_users_list():
    """Get all active users"""
    conn = sqlite3.connect(AUTH_DB)
    cursor = conn.cursor()
    cursor.execute("""
    SELECT employee_id, full_name, user_type FROM users 
    WHERE is_active = 1
    ORDER BY full_name
    """)
    result = cursor.fetchall()
    conn.close()
    return result if result else []

# ============================================================================
# UI RENDERING FUNCTIONS
# ============================================================================
def render_seat_layout_for_all_users(selected_date, selected_time_slot, user_type):
    """Render seat layout accessible to ALL users"""
    start_time, end_time = selected_time_slot

    st.markdown(f"### 🗺️ Seat Layout - {selected_date.strftime('%B %d, %Y')} | {get_time_slot_display(start_time, end_time)}")

    seats_data = get_seats_data()
    total_booked = sum(1 for i in range(1, 101) if not check_seat_availability_with_time(i, selected_date, start_time, end_time))
    total_available = 100 - total_booked

    # Statistics
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("🪑 Total Seats", "100")
    with col2:
        st.metric("✅ Available", total_available)
    with col3:
        st.metric("🔴 Booked", total_booked)
    with col4:
        occupancy = (total_booked / 100) * 100
        st.metric("📊 Occupancy", f"{occupancy:.1f}%")

    st.markdown("---")

    # Render 10x10 grid
    for row in range(10):
        cols = st.columns(10)
        for col in range(10):
            seat_id = row * 10 + col + 1
            seat_info = seats_data[seats_data['seat_id'] == seat_id].iloc[0]
            is_available = check_seat_availability_with_time(seat_id, selected_date, start_time, end_time)
            occupant = get_seat_occupant_with_time(seat_id, selected_date, start_time, end_time)

            with cols[col]:
                if not is_available and occupant:
                    seat_html = f"""
                    <div class="modern-seat-booked">
                        <div style="font-size: 13px; font-weight: 700;">{seat_id}</div>
                        <div style="font-size: 9px;">{occupant['name'][:10]}</div>
                        <div style="font-size: 8px;">({occupant['id']})</div>
                    </div>
                    """
                elif seat_info['is_manager_seat']:
                    seat_html = f"""
                    <div class="modern-seat-manager">
                        <div style="font-size: 13px; font-weight: 700;">{seat_id}</div>
                        <div style="font-size: 9px;">Manager</div>
                        <div style="font-size: 8px;">Available</div>
                    </div>
                    """
                else:
                    seat_html = f"""
                    <div class="modern-seat-available">
                        <div style="font-size: 13px; font-weight: 700;">{seat_id}</div>
                        <div style="font-size: 9px;">Associate</div>
                        <div style="font-size: 8px;">Available</div>
                    </div>
                    """
                st.markdown(seat_html, unsafe_allow_html=True)

    # Legend
    st.markdown("---")
    st.markdown("### 📋 Legend")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("🟢 **Green** - Available Associate Seat")
    with col2:
        st.markdown("🔵 **Purple** - Available Manager Seat")
    with col3:
        st.markdown("🔴 **Pink/Red** - Booked Seat")

def render_calendar_view(year, month, selected_date=None):
    """Render interactive calendar"""
    today = datetime.now().date()
    max_date = today + timedelta(days=BOOKING_WINDOW_DAYS)

    cal_obj = cal.Calendar()
    month_days = cal_obj.monthdayscalendar(year, month)

    month_name = cal.month_name[month]
    st.markdown(f"### 📅 {month_name} {year}")

    weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    cols = st.columns(7)
    for i, day in enumerate(weekdays):
        cols[i].markdown(f"**{day}**")

    selected_day = None
    for week in month_days:
        cols = st.columns(7)
        for i, day in enumerate(week):
            if day == 0:
                cols[i].write("")
            else:
                date_obj = datetime(year, month, day).date()
                booking_count = get_bookings_count_for_date(date_obj)

                if date_obj < today:
                    cols[i].markdown(f'<div style="color: #999; text-align: center; padding: 10px;">{day}</div>', unsafe_allow_html=True)
                elif date_obj == today:
                    if cols[i].button(f"🌟 {day}", key=f"cal_{year}_{month}_{day}", use_container_width=True, type="primary"):
                        selected_day = date_obj
                elif date_obj <= max_date:
                    label = f"{day}"
                    if booking_count > 0:
                        label += f" ({booking_count})"
                    if cols[i].button(label, key=f"cal_{year}_{month}_{day}", use_container_width=True):
                        selected_day = date_obj
                else:
                    cols[i].markdown(f'<div style="color: #ccc; text-align: center; padding: 10px;">{day}</div>', unsafe_allow_html=True)

    st.markdown("---")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("🌟 **Today**")
    with col2:
        st.markdown("🟢 **Bookable**")
    with col3:
        st.markdown("⚪ **Past/Unavailable**")

    return selected_day

# ============================================================================
# PAGE FUNCTIONS
# ============================================================================
def login_page():
    """Login page"""
    st.set_page_config(page_title=" SeatOps", page_icon="🪑", layout="centered")
    apply_modern_css()

    st.markdown("<h1 style='text-align: center;'>🪑 SeatOps</h1>", unsafe_allow_html=True)
    st.markdown("<p style='text-align: center; color: #666;'><i> Operational excellence through seating</i></p>", unsafe_allow_html=True)

    tab1, tab2, tab3 = st.tabs(["🔑 Login", "📝 Register", "🔒 Change Password"])

    with tab1:
        st.markdown("### Sign In")
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            login_button = st.form_submit_button("🚀 Login", use_container_width=True)

            if login_button:
                if username and password:
                    user = authenticate_user(username, password)
                    if user:
                        st.session_state.logged_in = True
                        st.session_state.user = user
                        st.success(f"✅ Welcome, {user['full_name']}!")
                        st.balloons()
                        st.rerun()
                    else:
                        st.error("❌ Invalid credentials")
                else:
                    st.error("⚠️ Fill all fields")

        st.info("**Default Admin:** admin / admin123")

    with tab2:
        st.markdown("### Create Account")
        with st.form("register_form"):
            col1, col2 = st.columns(2)
            with col1:
                reg_username = st.text_input("Username*")
                reg_password = st.text_input("Password*", type="password")
                reg_confirm_password = st.text_input("Confirm Password*", type="password")
                reg_full_name = st.text_input("Full Name*")
            with col2:
                reg_employee_id = st.text_input("Employee ID*")
                reg_email = st.text_input("Email")
                reg_phone = st.text_input("Phone")
                reg_department = st.text_input("Department")

            reg_user_type = st.selectbox("User Type*", ["employee", "manager"])
            st.caption("Password: 8+ chars, uppercase, lowercase, number, special char")
            register_button = st.form_submit_button("✨ Create Account", use_container_width=True)

            if register_button:
                if not all([reg_username, reg_password, reg_full_name, reg_employee_id]):
                    st.error("⚠️ Fill required fields")
                elif reg_password != reg_confirm_password:
                    st.error("❌ Passwords don't match")
                else:
                    success, messages = register_user(
                        reg_username, reg_password, reg_full_name, reg_email, 
                        reg_phone, reg_employee_id, reg_department, reg_user_type
                    )
                    if success:
                        st.success("✅ Account created!")
                        st.balloons()
                    else:
                        for msg in messages:
                            st.error("❌ " + msg)

    with tab3:
        st.markdown("### Change Password")
        with st.form("change_password_form"):
            chg_username = st.text_input("Username")
            chg_current_password = st.text_input("Current Password", type="password")
            chg_new_password = st.text_input("New Password", type="password")
            chg_confirm_new_password = st.text_input("Confirm New Password", type="password")
            change_button = st.form_submit_button("🔐 Update", use_container_width=True)

            if change_button:
                if not all([chg_username, chg_current_password, chg_new_password, chg_confirm_new_password]):
                    st.error("⚠️ Fill all fields")
                elif chg_new_password != chg_confirm_new_password:
                    st.error("❌ Passwords don't match")
                else:
                    user = authenticate_user(chg_username, chg_current_password)
                    if user:
                        success, messages = change_password(user['user_id'], chg_current_password, chg_new_password)
                        if success:
                            st.success("✅ Password updated!")
                        else:
                            for msg in messages:
                                st.error("❌ " + msg)
                    else:
                        st.error("❌ Invalid credentials")

def seat_layout_page():
    """Seat layout page - accessible to ALL users"""
    st.markdown("## 🗺️ Live Seat Layout Monitor")

    user = st.session_state.user
    user_type = user['user_type']

    # Show badge based on user type
    if user_type == 'admin':
        st.info("👑 **Admin View**")
    elif user_type == 'manager':
        st.info("👔 **Manager View**")
    else:
        st.info("🧑‍💼 **Employee View**")

    col1, col2 = st.columns(2)

    with col1:
        view_date = st.date_input("📅 Select Date", value=datetime.now().date())

    with col2:
        time_slot_options = [get_time_slot_display(start, end) for start, end in TIME_SLOTS]
        selected_time_display = st.selectbox("🕒 Select Time Slot", time_slot_options)
        selected_time_slot = None
        for i, display in enumerate(time_slot_options):
            if display == selected_time_display:
                selected_time_slot = TIME_SLOTS[i]
                break

    if selected_time_slot:
        render_seat_layout_for_all_users(view_date, selected_time_slot, user_type)

def booking_interface():
    """Booking interface"""
    st.markdown("## 📅 Book a Seat")

    user = st.session_state.user
    is_admin = user['user_type'] == 'admin'

    if is_admin:
        st.success("👑 **Admin Mode** - Book any seat for any user")
        users_list = get_all_users_list()
        user_options = {f"{u[1]} ({u[0]})": u[0] for u in users_list}
        selected_user_display = st.selectbox("Book for:", ["Self"] + list(user_options.keys()))

        if selected_user_display == "Self":
            booking_user = user
        else:
            booking_user = get_user_by_employee_id(user_options[selected_user_display])
    else:
        booking_user = user
        today = datetime.now().date()
        max_date = today + timedelta(days=BOOKING_WINDOW_DAYS)
        st.info(f"📆 Booking Window: {today.strftime('%b %d')} to {max_date.strftime('%b %d, %Y')}")

    # Seat selection
    col1, col2 = st.columns([1, 2])
    with col1:
        if is_admin:
            all_seats = list(range(1, 101))
            seat_id = st.selectbox("Select Seat", all_seats)
        else:
            if booking_user['user_type'] == 'manager':
                available_seats = get_manager_seats()
                st.info(f"Manager seats: {len(available_seats)}")
            else:
                available_seats = get_associate_seats()
                st.info(f"Associate seats: {len(available_seats)}")
            seat_id = st.selectbox("Select Seat", available_seats)

    with col2:
        seats_data = get_seats_data()
        seat_info = seats_data[seats_data['seat_id'] == seat_id].iloc[0]
        st.write(f"**Seat #{seat_id}** - {seat_info['seat_type']}")

    st.markdown("---")
    st.markdown("### 📅 Select Date")

    if is_admin:
        booking_date = st.date_input("Admin: Any Date", value=datetime.now().date())
    else:
        today = datetime.now()
        col1, col2, col3 = st.columns([1, 2, 1])
        with col1:
            if st.button("◀ Previous"):
                if 'calendar_month' not in st.session_state:
                    st.session_state.calendar_month = today.month - 1
                    st.session_state.calendar_year = today.year
                else:
                    st.session_state.calendar_month -= 1
                if st.session_state.calendar_month < 1:
                    st.session_state.calendar_month = 12
                    st.session_state.calendar_year -= 1
        with col3:
            if st.button("Next ▶"):
                if 'calendar_month' not in st.session_state:
                    st.session_state.calendar_month = today.month + 1
                    st.session_state.calendar_year = today.year
                else:
                    st.session_state.calendar_month += 1
                if st.session_state.calendar_month > 12:
                    st.session_state.calendar_month = 1
                    st.session_state.calendar_year += 1

        if 'calendar_month' not in st.session_state:
            st.session_state.calendar_month = today.month
            st.session_state.calendar_year = today.year
        if 'selected_booking_date' not in st.session_state:
            st.session_state.selected_booking_date = today.date()

        selected_day = render_calendar_view(
            st.session_state.calendar_year, 
            st.session_state.calendar_month,
            st.session_state.selected_booking_date
        )

        if selected_day:
            st.session_state.selected_booking_date = selected_day
        booking_date = st.session_state.selected_booking_date
        st.success(f"📅 Selected: {booking_date.strftime('%A, %B %d, %Y')}")

    st.markdown("---")
    st.markdown("### 🕒 Select Time Slots")

    time_slot_options = [get_time_slot_display(start, end) for start, end in TIME_SLOTS]
    selected_time_displays = st.multiselect("Choose time slots", time_slot_options)

    selected_time_slots = []
    for display in selected_time_displays:
        for i, slot_display in enumerate(time_slot_options):
            if display == slot_display:
                selected_time_slots.append(TIME_SLOTS[i])
                break

    if selected_time_slots:
        st.write("**Availability:**")
        for start_time, end_time in selected_time_slots:
            is_available = check_seat_availability_with_time(seat_id, booking_date, start_time, end_time)
            if is_available:
                st.success(f"✅ {get_time_slot_display(start_time, end_time)}")
            else:
                st.error(f"❌ {get_time_slot_display(start_time, end_time)} - Already booked")

    if selected_time_slots:
        st.markdown("---")
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Seat", f"#{seat_id}")
        with col2:
            st.metric("Date", booking_date.strftime('%b %d'))
        with col3:
            st.metric("Duration", f"{len(selected_time_slots)}h")

    if st.button("🎯 Confirm Booking", type="primary", use_container_width=True):
        if not selected_time_slots:
            st.error("⚠️ Select time slots")
        else:
            all_available = all(
                check_seat_availability_with_time(seat_id, booking_date, s, e)
                for s, e in selected_time_slots
            )

            if all_available:
                success, messages = make_booking_with_time(
                    booking_user, seat_id, booking_date, selected_time_slots, user['username']
                )
                if success:
                    st.success(f"✅ Booked Seat {seat_id}!")
                    st.balloons()
                    st.rerun()
                else:
                    for msg in messages:
                        st.error("❌ " + msg)
            else:
                st.error("❌ Some slots already booked")

def booking_management():
    """Admin booking management"""
    if st.session_state.user['user_type'] != 'admin':
        st.error("❌ Admin access required")
        return

    st.markdown("## 📋 Booking Management")

    tab1, tab2 = st.tabs(["📊 All Bookings", "❌ Cancel Bookings"])

    with tab1:
        bookings_df = get_all_bookings()
        if not bookings_df.empty:
            display_df = bookings_df.copy()
            display_df['Time'] = display_df['start_time'] + ' - ' + display_df['end_time']
            display_df = display_df[['id', 'booking_date', 'Time', 'seat_id', 
                                    'employee_name', 'employee_id', 'created_by']]
            st.dataframe(display_df, use_container_width=True)
            csv = bookings_df.to_csv(index=False)
            st.download_button("📥 Download CSV", data=csv, 
                             file_name=f"bookings_{datetime.now().strftime('%Y%m%d')}.csv")
        else:
            st.info("No bookings found")

    with tab2:
        bookings_df = get_all_bookings()
        if not bookings_df.empty:
            col1, col2 = st.columns(2)
            with col1:
                filter_date = st.date_input("Filter by Date", value=None)
            with col2:
                filter_seat = st.number_input("Filter by Seat", 0, 100, 0)

            filtered_df = bookings_df.copy()
            if filter_date:
                filtered_df['booking_date'] = pd.to_datetime(filtered_df['booking_date']).dt.date
                filtered_df = filtered_df[filtered_df['booking_date'] == filter_date]
            if filter_seat > 0:
                filtered_df = filtered_df[filtered_df['seat_id'] == filter_seat]

            if not filtered_df.empty:
                for idx, row in filtered_df.iterrows():
                    col1, col2 = st.columns([4, 1])
                    with col1:
                        st.write(f"**ID {row['id']}:** Seat {row['seat_id']} | {row['employee_name']} | {row['booking_date']}")
                    with col2:
                        if st.button("❌", key=f"cancel_{row['id']}"):
                            success, msg = cancel_booking(row['id'], st.session_state.user['username'])
                            if success:
                                st.success("✅ Cancelled")
                                st.rerun()
        else:
            st.info("No bookings")

def user_management():
    """Admin user management"""
    if st.session_state.user['user_type'] != 'admin':
        st.error("❌ Admin access required")
        return

    st.markdown("## 👥 User Management")

    tab1, tab2 = st.tabs(["📋 All Users", "➕ Add User"])

    with tab1:
        conn = sqlite3.connect(AUTH_DB)
        cursor = conn.cursor()
        cursor.execute("SELECT username, full_name, email, employee_id, user_type FROM users")
        users = cursor.fetchall()
        conn.close()
        if users:
            df = pd.DataFrame(users, columns=['Username', 'Name', 'Email', 'Emp ID', 'Type'])
            st.dataframe(df, use_container_width=True)

    with tab2:
        with st.form("add_user"):
            col1, col2 = st.columns(2)
            with col1:
                u = st.text_input("Username*")
                p = st.text_input("Password*", type="password")
                n = st.text_input("Full Name*")
                e = st.text_input("Employee ID*")
            with col2:
                em = st.text_input("Email")
                ph = st.text_input("Phone")
                d = st.text_input("Department")
                t = st.selectbox("Type*", ["employee", "manager", "admin"])

            if st.form_submit_button("➕ Add"):
                if all([u, p, n, e]):
                    success, msgs = register_user(u, p, n, em, ph, e, d, t, st.session_state.user)
                    if success:
                        st.success("✅ User added!")
                        st.rerun()
                    else:
                        for m in msgs:
                            st.error("❌ " + m)

def profile_page():
    """Profile management"""
    st.markdown("## 👤 My Profile")
    user = st.session_state.user
    col1, col2 = st.columns(2)
    with col1:
        st.info(f"**Name:** {user['full_name']}\n**ID:** {user['employee_id']}\n**Type:** {user['user_type'].title()}")
    with col2:
        st.info(f"**Email:** {user['email'] or 'N/A'}\n**Dept:** {user['department'] or 'N/A'}")

def initialize_session_state():
    """Initialize session state"""
    if 'logged_in' not in st.session_state:
        st.session_state.logged_in = False
    if 'user' not in st.session_state:
        st.session_state.user = None
    if 'db_checked' not in st.session_state:
        force_recreate_databases()
        st.session_state.db_checked = True

def main_app():
    """Main application"""
    st.set_page_config(
        page_title=f"SeatOps - {st.session_state.user['user_type'].title()}", 
        page_icon="🪑", 
        layout="wide"
    )
    apply_modern_css()

    col1, col2 = st.columns([3, 1])
    with col1:
        st.markdown("<h1>🪑 SeatOps </h1>", unsafe_allow_html=True)
        badge = "👑 ADMIN" if st.session_state.user['user_type'] == 'admin' else "👤 " + st.session_state.user['user_type'].title()
        st.markdown(f"<p style='color: #666;'>{badge} | {st.session_state.user['full_name']}</p>", unsafe_allow_html=True)
    with col2:
        if st.button("🚪 Logout", use_container_width=True):
            st.session_state.logged_in = False
            st.session_state.user = None
            st.rerun()

    st.markdown("---")

    st.sidebar.title("🧭 Navigation")

    # Navigation pages - ALL users get Seat Layout access
    pages = ["📅 Book a Seat", "🗺️ Seat Layout", "👤 My Profile"]

    if st.session_state.user['user_type'] == 'admin':
        pages.extend(["📋 Booking Management", "👥 User Management"])

    page = st.sidebar.selectbox("Choose a page", pages)

    st.sidebar.markdown("---")
    st.sidebar.write("**⚙️ System Status**")

   

    if st.session_state.user['user_type'] == 'admin':
        st.sidebar.warning("🔐 Admin Access")

    st.sidebar.markdown("---")
    st.sidebar.write("**📊 User Info**")
    st.sidebar.write(f"**{st.session_state.user['full_name']}**")
    st.sidebar.write(f"ID: {st.session_state.user['employee_id']}")
    st.sidebar.write(f"Type: {st.session_state.user['user_type'].title()}")

    # Route to pages
    if page == "📅 Book a Seat":
        booking_interface()
    elif page == "🗺️ Seat Layout":
        seat_layout_page()
    elif page == "👤 My Profile":
        profile_page()
    elif page == "📋 Booking Management":
        booking_management()
    elif page == "👥 User Management":
        user_management()

# ============================================================================
# MAIN ENTRY POINT
# ============================================================================
def main():
    """Main entry point"""
    initialize_session_state()

    if not st.session_state.logged_in:
        login_page()
    else:
        main_app()

if __name__ == "__main__":
    main()
