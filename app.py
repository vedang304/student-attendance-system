from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from db import get_connection
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = "attendease_secret_key_123"


# Login page

@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]

        con = get_connection()
        cursor = con.cursor()
        cursor.execute(
            "SELECT * FROM admin WHERE username = %s",
            (username,)
        )
        admin = cursor.fetchone()
        cursor.close()
        con.close()

        if admin and check_password_hash(admin[2], password):
            session["admin"] = username
            return redirect(url_for("dashboard"))

        flash("Invalid username or password!")

    return render_template("login.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    con = get_connection()
    cursor = con.cursor()

    cursor.execute("SELECT COUNT(*) FROM admin")
    admin_count = cursor.fetchone()[0]

    if admin_count > 0:
        cursor.close()
        con.close()
        flash("Admin account already exists. Please login.")
        return redirect(url_for("login"))

    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if not username or not password:
            flash("All fields are required!")

        elif len(password) < 8:
            flash("Password must be at least 8 characters!")

        elif password != confirm_password:
            flash("Passwords do not match!")

        else:
            hashed_password = generate_password_hash(password)

            cursor.execute(
                "INSERT INTO admin (username, password) VALUES (%s, %s)",
                (username, hashed_password)
            )
            con.commit()

            cursor.close()
            con.close()

            flash("Account created successfully! Please login.")
            return redirect(url_for("login"))

    cursor.close()
    con.close()
    return render_template("signup.html")



# Admin Dashboard

@app.route("/dashboard")
def dashboard():
    if "admin" not in session:
        return redirect(url_for("login"))

    con = get_connection()
    cursor = con.cursor()

    # Total students
    cursor.execute("SELECT COUNT(*) FROM students")
    total_students = cursor.fetchone()[0]

    # Present students today
    cursor.execute("""
        SELECT COUNT(*) FROM attendance
        WHERE date = CURDATE() AND status = 'Present'
    """)
    present_today = cursor.fetchone()[0]

    # Absent students today
    cursor.execute("""
        SELECT COUNT(*) FROM attendance
        WHERE date = CURDATE() AND status = 'Absent'
    """)
    absent_today = cursor.fetchone()[0]

    cursor.close()
    con.close()

    return render_template(
        "dashboard.html",
        total_students=total_students,
        present_today=present_today,
        absent_today=absent_today
    )



# Logout
@app.route("/logout")
def logout():
    session.pop("admin", None)
    return redirect(url_for("login"))


# Student Management
@app.route("/students", methods=["GET", "POST"])
def students():

    if "admin" not in session:
        return redirect(url_for("login"))

    con = get_connection()
    cursor = con.cursor()

    if request.method == "POST":

        name = request.form["name"]
        roll_no = request.form["roll_no"]
        student_class = request.form["class"]

        try:
            cursor.execute(
                "INSERT INTO students (name, roll_no, class) VALUES (%s, %s, %s)",
                (name, roll_no, student_class)
            )

            con.commit()
            flash("Student Added Successfully!")

        except Exception:
            con.rollback()
            flash("Roll Number already exists or invalid data!")

    cursor.execute("SELECT * FROM students")
    student_list = cursor.fetchall()

    cursor.close()
    con.close()

    return render_template(
        "students.html",
        students=student_list
    )


# Mark Attendance
@app.route("/attendance", methods=["GET", "POST"])
def attendance():

    if "admin" not in session:
        return redirect(url_for("login"))

    con = get_connection()
    cursor = con.cursor()

    if request.method == "POST":

        student_id = request.form["student_id"]
        date = request.form["date"]
        status = request.form["status"]

        try:
            cursor.execute(
                """INSERT INTO attendance
                (student_id, date, status)
                VALUES (%s, %s, %s)""",
                (student_id, date, status)
            )

            con.commit()
            flash("Attendance Saved Successfully!")

        except Exception:
            con.rollback()
            flash("Attendance already marked for this date!")

    cursor.execute("SELECT id, name, roll_no FROM students")
    student_list = cursor.fetchall()

    cursor.execute("""
        SELECT students.name, students.roll_no,
        attendance.date, attendance.status
        FROM attendance
        JOIN students
        ON attendance.student_id = students.id
        ORDER BY attendance.date DESC
    """)

    records = cursor.fetchall()

    cursor.close()
    con.close()

    return render_template(
        "attendance.html",
        students=student_list,
        records=records
    )


@app.route("/reports")
def reports():
    if "admin" not in session:
        return redirect(url_for("login"))

    selected_date = request.args.get("date", "")

    con = get_connection()
    cursor = con.cursor()

    # Overall attendance statistics
    cursor.execute("SELECT COUNT(*) FROM attendance")
    total_records = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM attendance
        WHERE status = 'Present'
    """)
    total_present = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM attendance
        WHERE status = 'Absent'
    """)
    total_absent = cursor.fetchone()[0]

    # Date-wise attendance history
    if selected_date:
        cursor.execute("""
            SELECT students.name, students.roll_no,
                   attendance.date, attendance.status
            FROM attendance
            JOIN students
            ON attendance.student_id = students.id
            WHERE attendance.date = %s
            ORDER BY students.name
        """, (selected_date,))
    else:
        cursor.execute("""
            SELECT students.name, students.roll_no,
                   attendance.date, attendance.status
            FROM attendance
            JOIN students
            ON attendance.student_id = students.id
            ORDER BY attendance.date DESC
        """)

    records = cursor.fetchall()

    # Student-wise attendance percentage
    cursor.execute("""
        SELECT students.name,
               students.roll_no,
               COUNT(attendance.id) AS total_classes,
               SUM(CASE WHEN attendance.status = 'Present'
                   THEN 1 ELSE 0 END) AS present_classes,
               SUM(CASE WHEN attendance.status = 'Absent'
                   THEN 1 ELSE 0 END) AS absent_classes,
               ROUND(
                   SUM(CASE WHEN attendance.status = 'Present'
                       THEN 1 ELSE 0 END) * 100.0 /
                   NULLIF(COUNT(attendance.id), 0), 2
               ) AS percentage
        FROM students
        LEFT JOIN attendance
        ON students.id = attendance.student_id
        GROUP BY students.id, students.name, students.roll_no
        ORDER BY students.name
    """)

    student_reports = cursor.fetchall()

    cursor.close()
    con.close()

    return render_template(
        "reports.html",
        total_records=total_records,
        total_present=total_present,
        total_absent=total_absent,
        records=records,
        selected_date=selected_date,
        student_reports=student_reports
    )



if __name__ == "__main__":
    app.run(debug=True)