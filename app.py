
from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash, jsonify
)
import subprocess
import threading
import sqlite3
import os
import json
import urllib.parse
import urllib.request
import urllib.error
from datetime import date, timedelta
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "sattva_project_secret_key"

@app.after_request
def set_video_referrer_policy(response):
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


# ==================================================
# DATABASE LOCATION
# ==================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "sattva.db")


# ==================================================
# DATABASE CONNECTION
# ==================================================

def get_db_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


# ==================================================
# HELPER FUNCTIONS
# ==================================================

def logged_in():
    return "user_id" in session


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

    progress_percent = (
        min(int((total_minutes / target_minutes) * 100), 100)
        if target_minutes > 0 else 0
    )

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


# ==================================================
# CREATE DATABASE TABLES
# ==================================================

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

    conn.execute("""
        CREATE TABLE IF NOT EXISTS learning_resources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT,
            video_url TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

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


# ==================================================
# HOME, REGISTRATION AND LOGIN
# ==================================================

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/create-account")
def create_account():
    return render_template("create_account.html")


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


# ==================================================
# DASHBOARD
# ==================================================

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
        user_id, category, activity_name,
        activity_date, duration, notes
    ))

    conn.commit()
    conn.close()

    flash("Daily activity added successfully!")
    return redirect(url_for("daily_routine"))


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
        SELECT id FROM daily_goals WHERE user_id = ?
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
    """, (user_id, "Physical Wellness")).fetchall()

    learning_resources = conn.execute("""
        SELECT *
        FROM learning_resources
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user_id,)).fetchall()

    conn.close()

    today = date.today().isoformat()

    today_activities = [
        activity for activity in activities
        if activity["activity_date"] == today
    ]

    yoga_minutes = sum(
        a["duration"] for a in today_activities
        if a["activity_name"] == "Yoga"
    )

    dance_minutes = sum(
        a["duration"] for a in today_activities
        if a["activity_name"] == "Dance"
    )

    exercise_minutes = sum(
        a["duration"] for a in today_activities
        if a["activity_name"] not in ["Yoga", "Dance"]
    )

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
        learning_resources=learning_resources,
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


@app.route("/add-physical-activity", methods=["POST"])
def add_physical_activity():

    if not logged_in():
        return redirect(url_for("home"))

    activity_name = request.form.get("activity_name", "").strip()
    activity_date = request.form.get("activity_date", "").strip()
    duration = request.form.get("duration", "").strip()
    notes = request.form.get("notes", "").strip()

    allowed_activities = [
        "Yoga", "Exercise", "Dance", "Running", "Walking",
        "Gym Workout", "Strength Training", "Cycling",
        "Stretching", "Other Physical Activity"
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
        session["user_id"], "Physical Wellness",
        activity_name, activity_date, duration, notes
    ))

    conn.commit()
    conn.close()

    flash("Physical activity added successfully!")
    return redirect(url_for("physical_wellness"))


# ==================================================
# LEARNING RESOURCES
# ==================================================

@app.route("/add-learning-resource", methods=["POST"])
def add_learning_resource():

    if not logged_in():
        return redirect(url_for("home"))

    title = request.form.get("title", "").strip()
    category = request.form.get("category", "").strip()
    description = request.form.get("description", "").strip()
    video_url = request.form.get("video_url", "").strip()

    allowed_categories = [
        "Yoga", "Sports & Fitness", "Bharatanatyam",
        "Exercise", "Dance", "Fitness", "Other"
    ]

    if not title or not video_url or category not in allowed_categories:
        flash("Please enter valid learning resource details.")
        return redirect(url_for("physical_wellness"))

    from urllib.parse import urlparse

    parsed_url = urlparse(video_url)
    host = parsed_url.netloc.lower().removeprefix("www.")

    allowed_hosts = [
        "youtube.com", "m.youtube.com",
        "youtu.be", "instagram.com"
    ]

    valid_host = any(
        host == domain or host.endswith("." + domain)
        for domain in allowed_hosts
    )

    if parsed_url.scheme not in ["http", "https"] or not valid_host:
        flash("Please enter a valid YouTube or Instagram URL.")
        return redirect(url_for("physical_wellness"))

    conn = get_db_connection()

    conn.execute("""
        INSERT INTO learning_resources
        (user_id, category, title, description, video_url)
        VALUES (?, ?, ?, ?, ?)
    """, (
        session["user_id"], category,
        title, description, video_url
    ))

    conn.commit()
    conn.close()

    flash("Learning resource added successfully!")
    return redirect(url_for("physical_wellness"))


@app.route("/delete-learning-resource/<int:resource_id>", methods=["POST"])
def delete_learning_resource(resource_id):

    if not logged_in():
        return redirect(url_for("home"))

    conn = get_db_connection()

    conn.execute("""
        DELETE FROM learning_resources
        WHERE id = ? AND user_id = ?
    """, (resource_id, session["user_id"]))

    conn.commit()
    conn.close()

    flash("Learning resource deleted successfully!")
    return redirect(url_for("physical_wellness"))


# ==================================================
# YOUTUBE LEARNING VIDEO SEARCH
# ==================================================

@app.route("/api/learning-videos", methods=["GET"])
def search_learning_videos():

    if not logged_in():
        return jsonify({
            "success": False,
            "error": "Please log in first."
        }), 401

    query = request.args.get("q", "").strip()

    if not query:
        return jsonify({
            "success": False,
            "error": "Please enter an activity or topic."
        }), 400

    if len(query) > 150:
        return jsonify({
            "success": False,
            "error": "Search topic is too long."
        }), 400

    api_key = os.environ.get("YOUTUBE_API_KEY", "").strip()

    if not api_key:
        return jsonify({
            "success": False,
            "error": "YouTube API key is not configured."
        }), 500

    search_params = {
        "part": "snippet",
        "type": "video",
        "maxResults": 12,
        "q": query + " tutorial",
        "safeSearch": "moderate",
        "order": "relevance",
        "key": api_key
    }

    search_url = (
        "https://www.googleapis.com/youtube/v3/search?"
        + urllib.parse.urlencode(search_params)
    )

    try:
        req = urllib.request.Request(
            search_url,
            headers={"Accept": "application/json"}
        )

        with urllib.request.urlopen(req, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))

        videos = []

        for item in data.get("items", []):

            video_id = item.get("id", {}).get("videoId")

            if not video_id:
                continue

            snippet = item.get("snippet", {})
            thumbnails = snippet.get("thumbnails", {})

            thumbnail = (
                thumbnails.get("high", {}).get("url")
                or thumbnails.get("medium", {}).get("url")
                or thumbnails.get("default", {}).get("url")
                or ""
            )

            videos.append({
                "video_id": video_id,
                "title": snippet.get("title", "Learning Video"),
                "description": snippet.get("description", ""),
                "thumbnail": thumbnail,
                "channel": snippet.get("channelTitle", ""),
                "url": "https://www.youtube.com/watch?v=" + video_id
            })

        return jsonify({
            "success": True,
            "videos": videos
        })

    except urllib.error.HTTPError as error:

        try:
            error_data = json.loads(error.read().decode("utf-8"))
            message = error_data.get("error", {}).get(
                "message", "YouTube API request failed."
            )
        except Exception:
            message = "YouTube API request failed."

        print("YOUTUBE API ERROR:", message)

        return jsonify({
            "success": False,
            "error": message
        }), 502

    except urllib.error.URLError as error:

        print("YOUTUBE CONNECTION ERROR:", error)

        return jsonify({
            "success": False,
            "error": "Unable to connect to YouTube."
        }), 502

    except Exception as error:

        print("VIDEO SEARCH ERROR:", error)

        return jsonify({
            "success": False,
            "error": "Unable to fetch videos. Please try again."
        }), 500


# ==================================================
# MODULE 3: MENTAL WELLNESS
# ==================================================

@app.route("/mental-wellness")
def mental_wellness():

    if not logged_in():
        return redirect(url_for("home"))

    conn = get_db_connection()

    activities = conn.execute("""
        SELECT *
        FROM activities
        WHERE user_id = ?
        AND category = ?
        ORDER BY activity_date DESC, id DESC
    """, (
        session["user_id"], "Mental Wellness"
    )).fetchall()

    conn.close()

    return render_template("mental.html", activities=activities)


@app.route("/save-mental-activity", methods=["POST"])
def save_mental_activity():

    if not logged_in():
        return redirect(url_for("home"))

    activity = request.form.get("activity", "").strip()
    duration = request.form.get("duration", "0").strip()
    notes = request.form.get("notes", "").strip()

    allowed_activities = [
        "Mindfulness Meditation",
        "Gratitude Journal",
        "Gratitude List",
        "Self-Reflection"
    ]

    if activity not in allowed_activities:
        flash("Invalid activity.")
        return redirect(url_for("mental_wellness"))

    try:
        duration = int(duration)

        if duration < 0 or duration > 1440:
            raise ValueError

    except ValueError:
        flash("Please enter a valid duration.")
        return redirect(url_for("mental_wellness"))

    if activity == "Mindfulness Meditation" and duration < 1:
        flash("Please enter meditation duration.")
        return redirect(url_for("mental_wellness"))

    if activity != "Mindfulness Meditation" and not notes:
        flash("Please enter your activity details.")
        return redirect(url_for("mental_wellness"))

    conn = get_db_connection()

    conn.execute("""
        INSERT INTO activities
        (user_id, category, activity_name, activity_date, duration, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        session["user_id"], "Mental Wellness",
        activity, date.today().isoformat(), duration, notes
    ))

    conn.commit()
    conn.close()

    flash("Your Mental Wellness activity has been saved successfully!")
    return redirect(url_for("mental_wellness"))


# ==================================================
# MODULE 4: SPIRITUAL WELLNESS
# ==================================================

@app.route("/spiritual-wellness")
def spiritual_wellness():

    if not logged_in():
        return redirect(url_for("home"))

    return render_template("spiritual.html")


@app.route("/save-spiritual-activity", methods=["POST"])
def save_spiritual_activity():

    if not logged_in():
        return redirect(url_for("home"))

    activity = request.form.get("activity", "").strip()
    duration = request.form.get("duration", "0").strip()
    notes = request.form.get("notes", "").strip()
    practice_name = request.form.get("practice_name", "").strip()

    allowed = [
        "Prayer Tracker",
        "Chanting Practice",
        "Daily Spiritual Practice",
        "Spiritual Reflection"
    ]

    if activity not in allowed:
        flash("Invalid activity.")
        return redirect(url_for("spiritual_wellness"))

    try:
        duration = int(duration)

        if duration < 0 or duration > 1440:
            raise ValueError

    except ValueError:
        flash("Enter a valid duration.")
        return redirect(url_for("spiritual_wellness"))

    if activity in ["Prayer Tracker", "Chanting Practice"] and duration < 1:
        flash("Enter the activity duration.")
        return redirect(url_for("spiritual_wellness"))

    if activity == "Daily Spiritual Practice":

        if not practice_name:
            flash("Enter your practice name.")
            return redirect(url_for("spiritual_wellness"))

        notes = "Practice: " + practice_name + "\n" + notes

    if activity in ["Daily Spiritual Practice", "Spiritual Reflection"] and not notes:
        flash("Please enter your activity details.")
        return redirect(url_for("spiritual_wellness"))

    conn = get_db_connection()

    conn.execute("""
        INSERT INTO activities
        (user_id, category, activity_name, activity_date, duration, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        session["user_id"], "Spiritual Wellness",
        activity, date.today().isoformat(), duration, notes
    ))

    conn.commit()
    conn.close()

    flash("Your Spiritual Wellness activity has been saved successfully!")
    return redirect(url_for("spiritual_wellness"))


# ==================================================
# MODULE 5: GOAL MANAGEMENT
# ==================================================

@app.route("/goal-management")
def goal_management():

    if not logged_in():
        return redirect(url_for("home"))

    conn = get_db_connection()

    goals = conn.execute("""
        SELECT * FROM goals
        WHERE user_id = ?
        ORDER BY id DESC
    """, (session["user_id"],)).fetchall()

    history = conn.execute("""
        SELECT * FROM goals
        WHERE user_id = ? AND status = 'Completed'
        ORDER BY completed_date DESC
    """, (session["user_id"],)).fetchall()

    total = len(goals)

    completed = sum(
        1 for goal in goals if goal["status"] == "Completed"
    )

    in_progress = sum(
        1 for goal in goals if goal["status"] == "In Progress"
    )

    pending = sum(
        1 for goal in goals if goal["status"] == "Pending"
    )

    overall_progress = round(
        (completed / total) * 100
    ) if total else 0

    conn.close()

    return render_template(
        "goal_management.html",
        goals=goals,
        history=history,
        completed_count=completed,
        in_progress_count=in_progress,
        pending_count=pending,
        overall_progress=overall_progress,
        show_form=False
    )


@app.route("/add-goal", methods=["POST"])
def add_goal():

    if not logged_in():
        return redirect(url_for("home"))

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    category = request.form.get("category", "")
    frequency = request.form.get("frequency", "")
    target_date = request.form.get("target_date", "")

    if not title or not target_date:
        flash("Please enter the goal title and target date.")
        return redirect(url_for("goal_management"))

    if category not in [
        "Physical Wellness", "Mental Wellness",
        "Spiritual Wellness", "Personal Growth"
    ]:
        flash("Invalid goal category.")
        return redirect(url_for("goal_management"))

    if frequency not in ["Daily", "Weekly", "Monthly"]:
        flash("Invalid goal frequency.")
        return redirect(url_for("goal_management"))

    try:
        target = date.fromisoformat(target_date)

        if target < date.today():
            flash("Target date cannot be in the past.")
            return redirect(url_for("goal_management"))

    except ValueError:
        flash("Enter a valid target date.")
        return redirect(url_for("goal_management"))

    conn = get_db_connection()

    conn.execute("""
        INSERT INTO goals
        (user_id, title, description, category,
         frequency, target_date, status, progress)
        VALUES (?, ?, ?, ?, ?, ?, 'Pending', 0)
    """, (
        session["user_id"], title, description,
        category, frequency, target_date
    ))

    conn.commit()
    conn.close()

    flash("Your goal has been added successfully!")
    return redirect(url_for("goal_management"))


@app.route("/update-goal/<int:goal_id>", methods=["POST"])
def update_goal(goal_id):

    if not logged_in():
        return redirect(url_for("home"))

    action = request.form.get("action")

    if action == "complete":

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
            session["user_id"]
        ))

        conn.commit()
        conn.close()

        flash("Goal marked as completed!")

    return redirect(url_for("goal_management"))


@app.route("/delete-goal/<int:goal_id>", methods=["POST"])
def delete_goal(goal_id):

    if not logged_in():
        return redirect(url_for("home"))

    conn = get_db_connection()

    conn.execute("""
        DELETE FROM goals
        WHERE id = ? AND user_id = ?
    """, (goal_id, session["user_id"]))

    conn.commit()
    conn.close()

    flash("Goal deleted successfully!")
    return redirect(url_for("goal_management"))


# ==================================================
# MODULE 6: PROGRESS TRACKING
# ==================================================

@app.route("/progress")
def progress():

    if not logged_in():
        return redirect(url_for("home"))

    user_id = session["user_id"]
    today = date.today()

    conn = get_db_connection()

    activities = conn.execute("""
        SELECT category, activity_name, activity_date, duration
        FROM activities
        WHERE user_id = ?
        ORDER BY activity_date
    """, (user_id,)).fetchall()

    goals = conn.execute("""
        SELECT * FROM goals WHERE user_id = ?
    """, (user_id,)).fetchall()

    conn.close()

    activity_records = []

    for activity in activities:

        try:
            activity_day = date.fromisoformat(
                activity["activity_date"]
            )

            activity_records.append({
                "category": activity["category"],
                "date": activity_day,
                "duration": int(activity["duration"] or 0)
            })

        except (ValueError, TypeError):
            continue

    total_goals = len(goals)

    goals_achieved = sum(
        1 for goal in goals if goal["status"] == "Completed"
    )

    pending_goals = sum(
        1 for goal in goals if goal["status"] != "Completed"
    )

    completion_rate = (
        round((goals_achieved / total_goals) * 100)
        if total_goals > 0 else 0
    )

    week_start = today - timedelta(days=today.weekday())
    previous_week_start = week_start - timedelta(days=7)

    weekly_labels = []
    weekly_values = []

    for day_number in range(7):

        current_day = week_start + timedelta(days=day_number)
        weekly_labels.append(current_day.strftime("%a"))

        minutes = sum(
            record["duration"]
            for record in activity_records
            if record["date"] == current_day
        )

        weekly_values.append(minutes)

    current_week_minutes = sum(weekly_values)

    previous_week_minutes = sum(
        record["duration"]
        for record in activity_records
        if previous_week_start <= record["date"] < week_start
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

    weekly_summary = current_week_minutes

    monthly_labels = ["Week 1", "Week 2", "Week 3", "Week 4"]
    monthly_values = [0, 0, 0, 0]

    for record in activity_records:

        activity_day = record["date"]

        if activity_day.year == today.year and activity_day.month == today.month:

            if activity_day.day <= 7:
                monthly_values[0] += record["duration"]
            elif activity_day.day <= 14:
                monthly_values[1] += record["duration"]
            elif activity_day.day <= 21:
                monthly_values[2] += record["duration"]
            else:
                monthly_values[3] += record["duration"]

    all_labels = [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"
    ]

    all_values = [0] * 12

    for record in activity_records:

        activity_day = record["date"]

        if activity_day.year == today.year:
            all_values[activity_day.month - 1] += record["duration"]

    activity_dates = sorted({
        record["date"] for record in activity_records
    })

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

    thirty_days_ago = today - timedelta(days=29)

    streak_days = len({
        record["date"]
        for record in activity_records
        if thirty_days_ago <= record["date"] <= today
    })

    seven_days_ago = today - timedelta(days=6)

    def get_category_days(category=None):

        return len({
            record["date"]
            for record in activity_records
            if (
                (category is None or record["category"] == category)
                and seven_days_ago <= record["date"] <= today
            )
        })

    def make_progress(name, completed, total=7):

        percentage = (
            round((completed / total) * 100)
            if total > 0 else 0
        )

        return {
            "name": name,
            "completed": completed,
            "total": total,
            "percent": percentage
        }

    category_progress = [
        make_progress("Daily Routine", get_category_days()),
        make_progress("Physical Wellness",
                      get_category_days("Physical Wellness")),
        make_progress("Mental Wellness",
                      get_category_days("Mental Wellness")),
        make_progress("Spiritual Wellness",
                      get_category_days("Spiritual Wellness")),
        make_progress("Goal Management", goals_achieved, total_goals),
        make_progress("Progress Tracking", get_category_days())
    ]

    if current_week_minutes > 0:
        insight_message = (
            f"You have recorded {current_week_minutes} minutes "
            f"of activities this week. Keep maintaining your routine!"
        )
    else:
        insight_message = (
            "Start recording your daily activities "
            "to see your progress here."
        )

    most_active_hour = "Not available yet"

    return render_template(
        "progress.html",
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


# ==================================================
# MODULE 7: AI ACTIVITY RECOGNITION
# ==================================================

@app.route("/ai-activity")
def ai_activity():

    if not logged_in():
        return redirect(url_for("home"))

    return render_template(
        "ai_activity.html",
        fullname=session.get("fullname")
    )


@app.route("/save-ai-activity", methods=["POST"])
def save_ai_activity():

    if not logged_in():
        return redirect(url_for("home"))

    duration_value = (
        request.form.get("duration")
        or request.form.get("saveDuration")
        or request.form.get("session_duration")
        or "0"
    )

    try:
        duration = int(float(duration_value))

        if duration <= 0 or duration > 1440:
            raise ValueError

    except (TypeError, ValueError):
        flash("Invalid session duration. Please record again.")
        return redirect(url_for("ai_activity"))

    activity_name = "Camera-Assisted Physical Session"
    category = "Physical Wellness"

    notes = (
        "Camera-assisted session. MediaPipe detected body landmarks "
        "and movement samples. Exact activity recognition and audio "
        "analysis are not implemented in this stage. Duration is based "
        "on elapsed camera recording time."
    )

    conn = get_db_connection()

    try:
        cursor = conn.execute("""
            INSERT INTO activities
            (user_id, category, activity_name, activity_date, duration, notes)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            session["user_id"],
            category,
            activity_name,
            date.today().isoformat(),
            duration,
            notes
        ))

        conn.commit()

        print("CAMERA ACTIVITY SAVED")
        print("Activity ID:", cursor.lastrowid)

    except sqlite3.Error as error:
        conn.rollback()
        print("AI ACTIVITY SAVE ERROR:", error)
        flash("Unable to save camera session. Check terminal.")
        return redirect(url_for("ai_activity"))

    finally:
        conn.close()

    flash("Camera-assisted session saved successfully!")
    return redirect(url_for("physical_wellness"))


# ==================================================
# LOGOUT
# ==================================================

@app.route("/logout")
def logout():

    session.clear()
    flash("You have been logged out successfully.")

    return redirect(url_for("home"))
    
# ==================================================
# RUN APPLICATION
# ==================================================

def open_chrome():
    chrome_paths = [
        os.path.join(
            os.environ.get("PROGRAMFILES", ""),
            "Google", "Chrome", "Application", "chrome.exe"
        ),
        os.path.join(
            os.environ.get("PROGRAMFILES(X86)", ""),
            "Google", "Chrome", "Application", "chrome.exe"
        ),
        os.path.join(
            os.environ.get("LOCALAPPDATA", ""),
            "Google", "Chrome", "Application", "chrome.exe"
        )
    ]

    for chrome in chrome_paths:
        if os.path.isfile(chrome):
            subprocess.Popen([
                chrome,
                "http://127.0.0.1:5001"
            ])
            return

    print("Google Chrome was not found.")


if __name__ == "__main__":

    create_tables()

    threading.Timer(2, open_chrome).start()

    app.run(
        debug=True,
        port=5001,
        use_reloader=False
    )
