from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)
import sqlite3
import os
from datetime import date, timedelta
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "sattva_project_secret_key"

# DATABASE LOCATION
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "sattva.db")


# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------

def get_db_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


# --------------------------------------------------
# CREATE DATABASE TABLES
# --------------------------------------------------

def create_tables():
    conn = get_db_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fullname TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS activities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            activity_name TEXT NOT NULL,
            activity_date TEXT NOT NULL,
            duration INTEGER NOT NULL,
            notes TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS daily_goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            target_minutes INTEGER NOT NULL DEFAULT 60,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()


# --------------------------------------------------
# HELPER: USER LOGIN CHECK
# --------------------------------------------------

def logged_in():
    return "user_id" in session


# --------------------------------------------------
# HELPER: GET DAILY GOAL
# --------------------------------------------------

def get_daily_goal(user_id):
    conn = get_db_connection()

    goal = conn.execute("""
        SELECT target_minutes
        FROM daily_goals
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    conn.close()

    if goal:
        return goal["target_minutes"]

    return 60


# --------------------------------------------------
# HELPER: CALCULATE ACTIVITY STATISTICS
# --------------------------------------------------

def calculate_statistics(activities, target_minutes):

    today = date.today().isoformat()

    today_activities = [
        activity for activity in activities
        if activity["activity_date"] == today
    ]

    total_minutes = sum(
        activity["duration"] for activity in today_activities
    )

    activity_count = len(today_activities)

    if target_minutes > 0:
        progress_percent = min(
            int((total_minutes / target_minutes) * 100), 100
        )
    else:
        progress_percent = 0

    # Calculate consecutive activity streak
    activity_dates = {
        activity["activity_date"] for activity in activities
    }

    streak = 0
    check_date = date.today()

    while check_date.isoformat() in activity_dates:
        streak += 1
        check_date -= timedelta(days=1)

    return (
        today,
        total_minutes,
        activity_count,
        progress_percent,
        streak
    )


# --------------------------------------------------
# HOME PAGE
# --------------------------------------------------

@app.route("/")
def home():
    return render_template("index.html")


# --------------------------------------------------
# CREATE ACCOUNT PAGE
# --------------------------------------------------

@app.route("/create-account")
def create_account():
    return render_template("create_account.html")


# --------------------------------------------------
# REGISTER USER
# --------------------------------------------------

@app.route("/register", methods=["POST"])
def register():

    fullname = (
        request.form.get("fullname")
        or request.form.get("full_name")
        or request.form.get("name")
        or ""
    ).strip()

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = (
        request.form.get("confirm_password")
        or request.form.get("confirm-password")
        or ""
    )

    if not fullname or not email or not password:
        flash("Please fill in all required fields.")
        return redirect(url_for("create_account"))

    if password != confirm_password:
        flash("Passwords do not match.")
        return redirect(url_for("create_account"))

    hashed_password = generate_password_hash(password)

    conn = get_db_connection()

    try:
        conn.execute("""
            INSERT INTO users (fullname, email, password)
            VALUES (?, ?, ?)
        """, (fullname, email, hashed_password))

        conn.commit()

        flash("Account created successfully. Please log in.")
        return redirect(url_for("home"))

    except sqlite3.IntegrityError:
        flash("This email is already registered.")
        return redirect(url_for("create_account"))

    finally:
        conn.close()


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

@app.route("/login", methods=["POST"])
def login():

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    conn = get_db_connection()

    user = conn.execute("""
        SELECT * FROM users
        WHERE email = ?
    """, (email,)).fetchone()

    conn.close()

    if user and check_password_hash(user["password"], password):

        session.clear()
        session["user_id"] = user["id"]
        session["fullname"] = user["fullname"]
        session["user_name"] = user["fullname"]

        return redirect(url_for("dashboard"))

    flash("Invalid email or password.")
    return redirect(url_for("home"))


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@app.route("/dashboard")
def dashboard():

    if not logged_in():
        return redirect(url_for("home"))

    return render_template(
        "dashboard.html",
        fullname=session.get("fullname"),
        user_name=session.get("fullname")
    )


# ==================================================
# MODULE 1: DAILY ROUTINE
# ==================================================

# --------------------------------------------------
# DAILY ROUTINE PAGE
# --------------------------------------------------

@app.route("/daily-routine")
def daily_routine():

    if not logged_in():
        return redirect(url_for("home"))

    user_id = session["user_id"]

    conn = get_db_connection()

    activities = conn.execute("""
        SELECT *
        FROM activities
        WHERE user_id = ?
        ORDER BY activity_date DESC, id DESC
    """, (user_id,)).fetchall()

    conn.close()

    target_minutes = get_daily_goal(user_id)

    (
        today,
        total_minutes,
        activity_count,
        progress_percent,
        streak
    ) = calculate_statistics(activities, target_minutes)

    return render_template(
        "daily_routine.html",
        activities=activities,
        today=today,
        target_minutes=target_minutes,
        total_minutes=total_minutes,
        activity_count=activity_count,
        progress_percent=progress_percent,
        streak=streak
    )


# --------------------------------------------------
# ADD DAILY ROUTINE ACTIVITY
# --------------------------------------------------

@app.route("/add-activity", methods=["POST"])
def add_activity():

    if not logged_in():
        return redirect(url_for("home"))

    user_id = session["user_id"]

    category = request.form.get("category", "").strip()
    activity_name = request.form.get("activity_name", "").strip()
    activity_date = request.form.get("activity_date", "").strip()
    duration = request.form.get("duration", "").strip()
    notes = request.form.get("notes", "").strip()

    allowed_categories = [
        "Physical Wellness",
        "Mental Wellness",
        "Spiritual Wellness",
        "Personal Growth",
        "Other"
    ]

    if category not in allowed_categories:
        flash("Please select a valid activity category.")
        return redirect(url_for("daily_routine"))

    if not activity_name or not activity_date or not duration:
        flash("Please fill in the required activity details.")
        return redirect(url_for("daily_routine"))

    try:
        duration = int(duration)

        if duration <= 0:
            raise ValueError

        date.fromisoformat(activity_date)

    except ValueError:
        flash("Please enter a valid date and duration.")
        return redirect(url_for("daily_routine"))

    conn = get_db_connection()

    conn.execute("""
        INSERT INTO activities
        (user_id, category, activity_name, activity_date, duration, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        category,
        activity_name,
        activity_date,
        duration,
        notes
    ))

    conn.commit()
    conn.close()

    flash("Daily activity added successfully!")

    return redirect(url_for("daily_routine"))


# --------------------------------------------------
# SET DAILY GOAL
# --------------------------------------------------

@app.route("/set-daily-goal", methods=["POST"])
def set_daily_goal():

    if not logged_in():
        return redirect(url_for("home"))

    user_id = session["user_id"]

    target_minutes = (
        request.form.get("target_minutes")
        or request.form.get("daily_goal")
        or ""
    ).strip()

    try:
        target_minutes = int(target_minutes)

        if target_minutes <= 0:
            raise ValueError

    except ValueError:
        flash("Please enter a valid daily goal.")
        return redirect(url_for("daily_routine"))

    conn = get_db_connection()

    existing_goal = conn.execute("""
        SELECT id
        FROM daily_goals
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    if existing_goal:
        conn.execute("""
            UPDATE daily_goals
            SET target_minutes = ?
            WHERE user_id = ?
        """, (target_minutes, user_id))

    else:
        conn.execute("""
            INSERT INTO daily_goals (user_id, target_minutes)
            VALUES (?, ?)
        """, (target_minutes, user_id))

    conn.commit()
    conn.close()

    flash("Daily goal updated successfully!")

    return redirect(url_for("daily_routine"))


# ==================================================
# MODULE 2: PHYSICAL WELLNESS
# ==================================================

# --------------------------------------------------
# PHYSICAL WELLNESS PAGE
# --------------------------------------------------

@app.route("/physical-wellness")
def physical_wellness():

    if not logged_in():
        return redirect(url_for("home"))

    user_id = session["user_id"]

    conn = get_db_connection()

    activities = conn.execute("""
        SELECT *
        FROM activities
        WHERE user_id = ?
        AND category = ?
        ORDER BY activity_date DESC, id DESC
    """, (
        user_id,
        "Physical Wellness"
    )).fetchall()

    conn.close()

    # Get today's physical activities
    today = date.today().isoformat()

    today_activities = [
        activity for activity in activities
        if activity["activity_date"] == today
    ]

    # Calculate Yoga time
    yoga_minutes = sum(
        activity["duration"]
        for activity in today_activities
        if activity["activity_name"] == "Yoga"
    )

    # Calculate Dance time
    dance_minutes = sum(
        activity["duration"]
        for activity in today_activities
        if activity["activity_name"] == "Dance"
    )

    # All remaining physical activities count as Exercise
    exercise_minutes = sum(
        activity["duration"]
        for activity in today_activities
        if activity["activity_name"] not in ["Yoga", "Dance"]
    )

    # Calculate overall statistics
    target_minutes = get_daily_goal(user_id)

    (
        today,
        total_minutes,
        activity_count,
        progress_percent,
        streak
    ) = calculate_statistics(activities, target_minutes)

    return render_template(
        "physical_wellness.html",
        activities=activities,
        today=today,
        target_minutes=target_minutes,
        total_minutes=total_minutes,
        activity_count=activity_count,
        progress_percent=progress_percent,
        streak=streak,
        yoga_minutes=yoga_minutes,
        exercise_minutes=exercise_minutes,
        dance_minutes=dance_minutes
    )


# --------------------------------------------------
# ADD PHYSICAL WELLNESS ACTIVITY
# --------------------------------------------------

@app.route("/add-physical-activity", methods=["POST"])
def add_physical_activity():

    if not logged_in():
        return redirect(url_for("home"))

    user_id = session["user_id"]

    activity_name = request.form.get("activity_name", "").strip()
    activity_date = request.form.get("activity_date", "").strip()
    duration = request.form.get("duration", "").strip()
    notes = request.form.get("notes", "").strip()

    allowed_activities = [
        "Yoga",
        "Exercise",
        "Dance",
        "Running",
        "Walking",
        "Gym Workout",
        "Strength Training",
        "Cycling",
        "Stretching",
        "Other Physical Activity"
    ]

    if activity_name not in allowed_activities:
        flash("Please select a valid physical activity.")
        return redirect(url_for("physical_wellness"))

    if not activity_date or not duration:
        flash("Please enter the activity date and duration.")
        return redirect(url_for("physical_wellness"))

    try:
        duration = int(duration)

        if duration <= 0:
            raise ValueError

        date.fromisoformat(activity_date)

    except ValueError:
        flash("Please enter a valid date and duration.")
        return redirect(url_for("physical_wellness"))

    conn = get_db_connection()

    conn.execute("""
        INSERT INTO activities
        (user_id, category, activity_name, activity_date, duration, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        "Physical Wellness",
        activity_name,
        activity_date,
        duration,
        notes
    ))

    conn.commit()
    conn.close()

    flash("Physical activity added successfully!")

    return redirect(url_for("physical_wellness"))


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

@app.route("/logout")
def logout():

    session.clear()
    return redirect(url_for("home"))


# --------------------------------------------------
# CREATE BASE TABLES
# --------------------------------------------------

create_tables()


# --------------------------------------------------
# MENTAL WELLNESS PAGE
# --------------------------------------------------

@app.route('/mental-wellness')
def mental_wellness():

    if not logged_in():
        return redirect(url_for('home'))

    return render_template('mental.html')


# --------------------------------------------------
# SPIRITUAL WELLNESS PAGE
# --------------------------------------------------

@app.route('/spiritual-wellness')
def spiritual_wellness():

    if not logged_in():
        return redirect(url_for('home'))

    return render_template('spiritual.html')


# --------------------------------------------------
# SAVE MENTAL WELLNESS ACTIVITY
# --------------------------------------------------

@app.route('/save-mental-activity', methods=['POST'])
def save_mental_activity():

    if not logged_in():
        return redirect(url_for('home'))

    activity = request.form.get('activity', '').strip()
    duration = request.form.get('duration', '0').strip()
    notes = request.form.get('notes', '').strip()

    allowed_activities = [
        'Mindfulness Meditation',
        'Gratitude Journal',
        'Gratitude List',
        'Self-Reflection'
    ]

    if activity not in allowed_activities:
        flash('Invalid activity.')
        return redirect(url_for('mental_wellness'))

    try:
        duration = int(duration)
        if duration < 0 or duration > 1440:
            raise ValueError
    except ValueError:
        flash('Please enter a valid duration.')
        return redirect(url_for('mental_wellness'))

    if activity == 'Mindfulness Meditation' and duration < 1:
        flash('Please enter meditation duration.')
        return redirect(url_for('mental_wellness'))

    if activity != 'Mindfulness Meditation' and not notes:
        flash('Please enter your activity details.')
        return redirect(url_for('mental_wellness'))

    conn = get_db_connection()

    conn.execute("""
        INSERT INTO activities
        (user_id, category, activity_name, activity_date, duration, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        session['user_id'],
        'Mental Wellness',
        activity,
        date.today().isoformat(),
        duration,
        notes
    ))

    conn.commit()
    conn.close()

    flash('Your Mental Wellness activity has been saved successfully!')

    return redirect(url_for('mental_wellness'))


# --------------------------------------------------
# SAVE SPIRITUAL WELLNESS ACTIVITY
# --------------------------------------------------

@app.route('/save-spiritual-activity', methods=['POST'])
def save_spiritual_activity():

    if not logged_in():
        return redirect(url_for('home'))

    activity = request.form.get('activity', '').strip()
    duration = request.form.get('duration', '0').strip()
    notes = request.form.get('notes', '').strip()
    practice_name = request.form.get('practice_name', '').strip()

    allowed = [
        'Prayer Tracker',
        'Chanting Practice',
        'Daily Spiritual Practice',
        'Spiritual Reflection'
    ]

    if activity not in allowed:
        flash('Invalid activity.')
        return redirect(url_for('spiritual_wellness'))

    try:
        duration = int(duration)
        if duration < 0 or duration > 1440:
            raise ValueError
    except ValueError:
        flash('Enter a valid duration.')
        return redirect(url_for('spiritual_wellness'))

    if activity in ['Prayer Tracker', 'Chanting Practice'] and duration < 1:
        flash('Enter the activity duration.')
        return redirect(url_for('spiritual_wellness'))

    if activity == 'Daily Spiritual Practice':
        if not practice_name:
            flash('Enter your practice name.')
            return redirect(url_for('spiritual_wellness'))

        notes = 'Practice: ' + practice_name + '\n' + notes

    if activity in ['Daily Spiritual Practice', 'Spiritual Reflection'] and not notes:
        flash('Please enter your activity details.')
        return redirect(url_for('spiritual_wellness'))

    conn = get_db_connection()

    conn.execute("""
        INSERT INTO activities
        (user_id, category, activity_name, activity_date, duration, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        session['user_id'],
        'Spiritual Wellness',
        activity,
        date.today().isoformat(),
        duration,
        notes
    ))

    conn.commit()
    conn.close()

    flash('Your Spiritual Wellness activity has been saved successfully!')

    return redirect(url_for('spiritual_wellness'))


# =====================================
# GOAL MANAGEMENT
# =====================================

def create_goals_table():
    conn = get_db_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            description TEXT,
            category TEXT,
            frequency TEXT,
            target_date TEXT,
            status TEXT DEFAULT 'Pending',
            progress INTEGER DEFAULT 0,
            completed_date TEXT
        )
    """)

    conn.commit()
    conn.close()


@app.route('/goal-management')
def goal_management():

    if not logged_in():
        return redirect(url_for('home'))

    create_goals_table()

    conn = get_db_connection()

    goals = conn.execute("""
        SELECT * FROM goals
        WHERE user_id = ?
        ORDER BY id DESC
    """, (session['user_id'],)).fetchall()

    history = conn.execute("""
        SELECT * FROM goals
        WHERE user_id = ? AND status = 'Completed'
        ORDER BY completed_date DESC
    """, (session['user_id'],)).fetchall()

    total = len(goals)
    completed = sum(1 for goal in goals if goal['status'] == 'Completed')
    in_progress = sum(1 for goal in goals if goal['status'] == 'In Progress')
    pending = sum(1 for goal in goals if goal['status'] == 'Pending')

    overall_progress = round((completed / total) * 100) if total else 0

    conn.close()

    return render_template(
        'goal_management.html',
        goals=goals,
        history=history,
        completed_count=completed,
        in_progress_count=in_progress,
        pending_count=pending,
        overall_progress=overall_progress,
        show_form=False
    )


@app.route('/add-goal', methods=['POST'])
def add_goal():

    if not logged_in():
        return redirect(url_for('home'))

    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    category = request.form.get('category', '')
    frequency = request.form.get('frequency', '')
    target_date = request.form.get('target_date', '')

    if not title or not target_date:
        flash('Please enter the goal title and target date.')
        return redirect(url_for('goal_management'))

    if category not in [
        'Physical Wellness',
        'Mental Wellness',
        'Spiritual Wellness',
        'Personal Growth'
    ]:
        flash('Invalid goal category.')
        return redirect(url_for('goal_management'))

    if frequency not in ['Daily', 'Weekly', 'Monthly']:
        flash('Invalid goal frequency.')
        return redirect(url_for('goal_management'))

    try:
        target = date.fromisoformat(target_date)
        if target < date.today():
            flash('Target date cannot be in the past.')
            return redirect(url_for('goal_management'))
    except ValueError:
        flash('Enter a valid target date.')
        return redirect(url_for('goal_management'))

    create_goals_table()

    conn = get_db_connection()

    conn.execute("""
        INSERT INTO goals
        (user_id, title, description, category,
         frequency, target_date, status, progress)
        VALUES (?, ?, ?, ?, ?, ?, 'Pending', 0)
    """, (
        session['user_id'],
        title,
        description,
        category,
        frequency,
        target_date
    ))

    conn.commit()
    conn.close()

    flash('Your goal has been added successfully!')

    return redirect(url_for('goal_management'))


@app.route('/update-goal/<int:goal_id>', methods=['POST'])
def update_goal(goal_id):

    if not logged_in():
        return redirect(url_for('home'))

    action = request.form.get('action')

    if action == 'complete':
        conn = get_db_connection()

        conn.execute("""
            UPDATE goals
            SET status = 'Completed',
                progress = 100,
                completed_date = ?
            WHERE id = ? AND user_id = ?
        """, (
            date.today().isoformat(),
            goal_id,
            session['user_id']
        ))

        conn.commit()
        conn.close()

        flash('Goal marked as completed!')

    return redirect(url_for('goal_management'))


@app.route('/delete-goal/<int:goal_id>', methods=['POST'])
def delete_goal(goal_id):

    if not logged_in():
        return redirect(url_for('home'))

    conn = get_db_connection()

    conn.execute("""
        DELETE FROM goals
        WHERE id = ? AND user_id = ?
    """, (goal_id, session['user_id']))

    conn.commit()
    conn.close()

    flash('Goal deleted successfully!')

    return redirect(url_for('goal_management'))


# ==========================================
# SATTVA - PROGRESS TRACKING
# ==========================================

@app.route('/progress')
def progress():

    if not logged_in():
        return redirect(url_for('home'))

    user_id = session['user_id']
    today = date.today()

    conn = get_db_connection()

    # Ensure the goals table exists
    conn.execute("""
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            description TEXT,
            category TEXT,
            frequency TEXT,
            target_date TEXT,
            status TEXT DEFAULT 'Pending',
            progress INTEGER DEFAULT 0,
            completed_date TEXT
        )
    """)

    # Fetch all activities belonging to this user
    activities = conn.execute("""
        SELECT category, activity_name, activity_date, duration
        FROM activities
        WHERE user_id = ?
        ORDER BY activity_date
    """, (user_id,)).fetchall()

    # Fetch all goals belonging to this user
    goals = conn.execute("""
        SELECT *
        FROM goals
        WHERE user_id = ?
    """, (user_id,)).fetchall()

    conn.commit()
    conn.close()

    # ----------------------------------
    # PREPARE ACTIVITY DATA
    # ----------------------------------

    activity_records = []

    for activity in activities:
        try:
            activity_day = date.fromisoformat(activity['activity_date'])

            activity_records.append({
                'category': activity['category'],
                'date': activity_day,
                'duration': int(activity['duration'] or 0)
            })

        except (ValueError, TypeError):
            continue

    # ----------------------------------
    # GOAL STATISTICS
    # ----------------------------------

    total_goals = len(goals)

    goals_achieved = sum(
        1 for goal in goals
        if goal['status'] == 'Completed'
    )

    pending_goals = sum(
        1 for goal in goals
        if goal['status'] != 'Completed'
    )

    completion_rate = (
        round((goals_achieved / total_goals) * 100)
        if total_goals > 0 else 0
    )

    # ----------------------------------
    # WEEKLY ACTIVITY DATA (MONDAY-SUNDAY)
    # ----------------------------------

    week_start = today - timedelta(days=today.weekday())
    previous_week_start = week_start - timedelta(days=7)

    weekly_labels = []
    weekly_values = []

    for day_number in range(7):
        current_day = week_start + timedelta(days=day_number)
        weekly_labels.append(current_day.strftime('%a'))

        minutes = sum(
            record['duration']
            for record in activity_records
            if record['date'] == current_day
        )

        weekly_values.append(minutes)

    current_week_minutes = sum(weekly_values)

    previous_week_minutes = sum(
        record['duration']
        for record in activity_records
        if previous_week_start <= record['date'] < week_start
    )

    if previous_week_minutes > 0:
        weekly_change = round(
            ((current_week_minutes - previous_week_minutes)
             / previous_week_minutes) * 100
        )
    elif current_week_minutes > 0:
        weekly_change = 100
    else:
        weekly_change = 0

    # Weekly summary is total activity duration in minutes
    weekly_summary = current_week_minutes

    # ----------------------------------
    # MONTHLY ACTIVITY DATA
    # Four ranges in the current month
    # ----------------------------------

    monthly_labels = ['Week 1', 'Week 2', 'Week 3', 'Week 4']
    monthly_values = [0, 0, 0, 0]

    for record in activity_records:
        activity_day = record['date']

        if activity_day.year == today.year and activity_day.month == today.month:
            if activity_day.day <= 7:
                monthly_values[0] += record['duration']
            elif activity_day.day <= 14:
                monthly_values[1] += record['duration']
            elif activity_day.day <= 21:
                monthly_values[2] += record['duration']
            else:
                monthly_values[3] += record['duration']

    # ----------------------------------
    # YEARLY ACTIVITY DATA
    # ----------------------------------

    all_labels = [
        'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
        'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'
    ]
    all_values = [0] * 12

    for record in activity_records:
        activity_day = record['date']

        if activity_day.year == today.year:
            all_values[activity_day.month - 1] += record['duration']

    # ----------------------------------
    # ACTIVITY STREAKS
    # ----------------------------------

    activity_dates = sorted({
        record['date']
        for record in activity_records
    })

    # Current streak: continue from today, or yesterday if no activity today
    active_streak = 0

    if activity_dates:
        date_set = set(activity_dates)
        last_activity_date = activity_dates[-1]

        if last_activity_date == today:
            check_date = today
        elif last_activity_date == today - timedelta(days=1):
            check_date = today - timedelta(days=1)
        else:
            check_date = None

        if check_date is not None:
            while check_date in date_set:
                active_streak += 1
                check_date -= timedelta(days=1)

    # Best streak across all recorded activity dates
    best_streak = 0
    current_count = 0
    previous_date = None

    for activity_day in activity_dates:
        if (
            previous_date is not None
            and activity_day == previous_date + timedelta(days=1)
        ):
            current_count += 1
        else:
            current_count = 1

        best_streak = max(best_streak, current_count)
        previous_date = activity_day

    # Number of active days in the last 30 days for the 30-Day Master badge
    thirty_days_ago = today - timedelta(days=29)

    streak_days = len({
        record['date']
        for record in activity_records
        if thirty_days_ago <= record['date'] <= today
    })

    # ----------------------------------
    # SIX SATTVA MODULES
    # ----------------------------------

    seven_days_ago = today - timedelta(days=6)

    def get_category_days(category=None):
        return len({
            record['date']
            for record in activity_records
            if (
                (category is None or record['category'] == category)
                and seven_days_ago <= record['date'] <= today
            )
        })

    def make_progress(name, completed, total=7):
        percentage = (
            round((completed / total) * 100)
            if total > 0 else 0
        )

        return {
            'name': name,
            'completed': completed,
            'total': total,
            'percent': percentage
        }

    category_progress = [
        make_progress('Daily Routine', get_category_days()),
        make_progress('Physical Wellness', get_category_days('Physical Wellness')),
        make_progress('Mental Wellness', get_category_days('Mental Wellness')),
        make_progress('Spiritual Wellness', get_category_days('Spiritual Wellness')),
        make_progress('Goal Management', goals_achieved, total_goals),
        make_progress('Progress Tracking', get_category_days())
    ]

    # ----------------------------------
    # ACTIVITY INSIGHT
    # ----------------------------------

    if current_week_minutes > 0:
        insight_message = (
            f'You have recorded {current_week_minutes} minutes '
            f'of activities this week. Keep maintaining your routine!'
        )
    else:
        insight_message = (
            'Start recording your daily activities '
            'to see your progress here.'
        )

    # The activities table does not store clock times.
    most_active_hour = 'Not available yet'

    # ----------------------------------
    # DISPLAY PROGRESS PAGE
    # ----------------------------------

    return render_template(
        'progress.html',
        completion_rate=completion_rate,
        active_streak=active_streak,
        best_streak=best_streak,
        goals_achieved=goals_achieved,
        total_goals=total_goals,
        pending_goals=pending_goals,
        streak_days=streak_days,
        weekly_change=weekly_change,
        weekly_summary=weekly_summary,
        category_progress=category_progress,
        weekly_labels=weekly_labels,
        weekly_values=weekly_values,
        monthly_labels=monthly_labels,
        monthly_values=monthly_values,
        all_labels=all_labels,
        all_values=all_values,
        most_active_hour=most_active_hour,
        insight_message=insight_message
    )


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":
    app.run(debug=True)
