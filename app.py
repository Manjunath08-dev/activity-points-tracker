import os
import uuid
from flask import Flask, render_template, redirect, url_for, request, flash, session, send_from_directory
from models import db, User, Application, Notification, Attendance, Event

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-for-activity-tracker')

basedir = os.path.dirname(os.path.abspath(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'activity_tracker.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# File upload config
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5MB max
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'webp'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

db.init_app(app)

with app.app_context():
    db.create_all()
    # Seed initial admin and faculty users if they don't exist
    if not User.query.filter_by(username='admin').first():
        admin = User(username='admin', role='admin')
        admin.set_password('admin123')
        db.session.add(admin)
    if not User.query.filter_by(username='faculty').first():
        faculty = User(username='faculty', role='faculty')
        faculty.set_password('faculty123')
        db.session.add(faculty)
    if not User.query.filter_by(username='student').first():
        student = User(username='student', role='student')
        student.set_password('student123')
        db.session.add(student)
    db.session.commit()
    
    # Seed sample events
    if Event.query.count() == 0:
        events = [
            Event(name='Tech Workshop 2026', description='Learn the latest web development technologies including React, Next.js, and Tailwind CSS.', date='2026-04-15', participation_pts=10, volunteer_pts=25),
            Event(name='Community Clean-up Drive', description='Join us for a campus-wide clean-up initiative to make our environment better.', date='2026-04-20', participation_pts=5, volunteer_pts=15),
            Event(name='Annual Sports Meet', description='Participate in various sports activities and competitions.', date='2026-05-01', participation_pts=15, volunteer_pts=20),
            Event(name='Coding Hackathon 2026', description='48-hour coding challenge to build innovative solutions for real-world problems.', date='2026-05-10', participation_pts=20, volunteer_pts=30),
            Event(name='Blood Donation Camp', description='Contribute to a noble cause by donating blood and helping save lives.', date='2026-04-25', participation_pts=10, volunteer_pts=25),
        ]
        db.session.add_all(events)
        db.session.commit()
        
        # Welcome notification for the seeded student
        s = User.query.filter_by(username='student').first()
        if s:
            db.session.add(Notification(user_id=s.id, message="Welcome to the Digital Activity Point Tracker!", type='info'))
            db.session.commit()

# ─── Auth Routes ───────────────────────────────────────────

@app.route('/')
def index():
    if 'user_id' in session:
        user = User.query.get(session['user_id'])
        if user.role == 'admin':
            return redirect(url_for('admin_dashboard'))
        elif user.role == 'faculty':
            return redirect(url_for('faculty_dashboard'))
        return redirect(url_for('student_dashboard'))
    return render_template('landing.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            session['user_id'] = user.id
            flash('Logged in successfully.', 'success')
            return redirect(url_for('index'))
        flash('Invalid username or password.', 'error')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        
        if not username or not password:
            flash('Username and password are required.', 'error')
            return render_template('register.html')
        
        if len(username) < 3:
            flash('Username must be at least 3 characters.', 'error')
            return render_template('register.html')
            
        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'error')
            return render_template('register.html')
        
        if User.query.filter_by(username=username).first():
            flash('Username already taken. Please choose another.', 'error')
            return render_template('register.html')
        
        new_user = User(username=username, role='student')
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        
        flash('Account created! Please log in.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    return redirect(url_for('login'))

# ─── Student Routes ────────────────────────────────────────

@app.route('/student_dashboard')
def student_dashboard():
    if 'user_id' not in session: 
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    if user.role != 'student': 
        return redirect(url_for('index'))
        
    applications = Application.query.filter_by(student_id=user.id).order_by(Application.created_at.desc()).all()
    notifications = Notification.query.filter_by(user_id=user.id).order_by(Notification.created_at.desc()).limit(10).all()
    events = Event.query.filter_by(is_active=True).order_by(Event.date.asc()).all()
    
    # Stats
    approved_count = Application.query.filter_by(student_id=user.id, status='approved').count()
    unread_count = Notification.query.filter_by(user_id=user.id, is_read=False).count()
    
    # Mark notifications as read
    for n in notifications:
        if not n.is_read:
            n.is_read = True
    db.session.commit()
    
    return render_template('student_dashboard.html', user=user, applications=applications, 
                           notifications=notifications, events=events,
                           approved_count=approved_count, unread_count=unread_count)

@app.route('/apply', methods=['GET', 'POST'])
def apply():
    if 'user_id' not in session: return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    if user.role != 'student': return redirect(url_for('index'))

    if request.method == 'POST':
        data = request.form
        app_type = data.get('application_type', 'activity')
        
        # AI Error Detection & Formatting Check
        from ai_engine import validate_application_data
        ai_check = validate_application_data(data, app_type)
        
        if not ai_check['is_valid']:
            for error in ai_check['errors']:
                flash(error, 'error')
            return render_template('application_form.html', data=data)
            
        # Handle file upload
        attachment_filename = None
        file = request.files.get('attachment')
        if file and file.filename and allowed_file(file.filename):
            ext = file.filename.rsplit('.', 1)[1].lower()
            safe_name = f"{uuid.uuid4().hex}.{ext}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], safe_name))
            attachment_filename = safe_name
        
        # Create application — all go to faculty_pending first
        points = int(data.get('points_requested') or 0) if app_type == 'activity' else 0
        point_cat = data.get('point_category', 'participation')
        
        new_app = Application(
            student_id=user.id,
            application_type=app_type,
            point_category=point_cat,
            activity_name=data.get('activity_name'),
            date=data.get('date'),
            description=data.get('description'),
            points_requested=points,
            attachment_filename=attachment_filename,
            status='faculty_pending',
            feedback_notes='Awaiting faculty review.'
        )
        
        db.session.add(new_app)
        
        # Notify student
        type_label = 'activity points' if app_type == 'activity' else 'attendance'
        notif_msg = f"Your {type_label} application for '{new_app.activity_name}' has been submitted and sent to faculty for review."
        db.session.add(Notification(user_id=user.id, message=notif_msg, type='info'))
        db.session.commit()
        
        flash('Application submitted successfully. It will be reviewed by faculty.', 'success')
        return redirect(url_for('student_dashboard'))
        
    return render_template('application_form.html')

# ─── Faculty Routes ────────────────────────────────────────

@app.route('/faculty_dashboard')
def faculty_dashboard():
    if 'user_id' not in session: return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    if user.role != 'faculty': return redirect(url_for('index'))
    
    # Fetch applications pending faculty review
    pending_apps = Application.query.filter_by(status='faculty_pending').order_by(Application.created_at.desc()).all()
    
    return render_template('faculty_dashboard.html', user=user, applications=pending_apps)

@app.route('/faculty/verify/<int:app_id>', methods=['POST'])
def faculty_verify(app_id):
    if 'user_id' not in session: return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    if user.role != 'faculty': return redirect(url_for('index'))
    
    application = Application.query.get_or_404(app_id)
    action = request.form.get('action')  # 'pass_to_admin' or 'reject'
    student = User.query.get(application.student_id)
    
    if action == 'pass_to_admin':
        application.status = 'admin_pending'
        reason = request.form.get('reason', '')
        application.feedback_notes = f"Faculty Verified: {reason}" if reason else "Faculty Verified."
        notif_msg = f"Faculty verified your application '{application.activity_name}' and passed it to Admin for final approval."
        notif_type = 'info'
    else:
        reason = request.form.get('reason', 'Faculty Rejected')
        application.status = 'rejected'
        application.feedback_notes = f"Faculty Rejected: {reason}"
        notif_msg = f"Faculty rejected your application '{application.activity_name}'. Reason: {reason}"
        notif_type = 'error'
        
    db.session.add(Notification(user_id=student.id, message=notif_msg, type=notif_type))
    db.session.commit()
    
    flash(f'Application #{application.id} updated.', 'success')
    return redirect(url_for('faculty_dashboard'))

# ─── Admin Routes ──────────────────────────────────────────

@app.route('/admin_dashboard')
def admin_dashboard():
    if 'user_id' not in session: 
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    if user.role != 'admin': 
        return redirect(url_for('index'))
        
    # Show faculty-verified applications waiting for admin approval
    pending_apps = Application.query.filter_by(status='admin_pending').order_by(Application.created_at.desc()).all()
    all_users = User.query.all()
    return render_template('admin_dashboard.html', user=user, applications=pending_apps, all_users=all_users)

@app.route('/admin/review/<int:app_id>', methods=['POST'])
def admin_review(app_id):
    if 'user_id' not in session: return redirect(url_for('login'))
    admin = User.query.get(session['user_id'])
    if admin.role != 'admin': return redirect(url_for('index'))
    
    application = Application.query.get_or_404(app_id)
    action = request.form.get('action')  # 'approve' or 'reject'
    reason = request.form.get('reason', '')
    
    student = User.query.get(application.student_id)
    
    if action == 'approve':
        application.status = 'approved'
        application.feedback_notes = f"Admin Approved: {reason}" if reason else "Admin Approved."
        
        if application.application_type == 'activity':
            # Award activity points by category
            student.points += application.points_requested
            if application.point_category == 'volunteer':
                student.volunteer_points += application.points_requested
            else:
                student.participation_points += application.points_requested
            notif_msg = f"Admin approved your activity '{application.activity_name}'. {application.points_requested} points added!"
        else:
            # Record attendance
            att = Attendance(student_id=student.id, date=application.date, status='present')
            db.session.add(att)
            notif_msg = f"Admin approved your attendance for '{application.activity_name}' on {application.date}."
        
        notif_type = 'success'
    else:
        application.status = 'rejected'
        application.feedback_notes = f"Admin Rejected: {reason}" if reason else "Admin Rejected."
        notif_msg = f"Admin rejected your application '{application.activity_name}'. Reason: {reason}"
        notif_type = 'error'
        
    db.session.add(Notification(user_id=student.id, message=notif_msg, type=notif_type))
    db.session.commit()
    
    flash(f'Application #{application.id} {action}d.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/notify', methods=['POST'])
def admin_notify():
    if 'user_id' not in session: return redirect(url_for('login'))
    admin = User.query.get(session['user_id'])
    if admin.role != 'admin': return redirect(url_for('index'))
    
    target_user_id = request.form.get('target_user_id')
    message = request.form.get('message')
    notif_type = request.form.get('type', 'info')
    
    if target_user_id == 'all':
        users = User.query.all()
        for u in users:
            db.session.add(Notification(user_id=u.id, message=message, type=notif_type))
        flash('Broadcast sent to all users.', 'success')
    else:
        db.session.add(Notification(user_id=target_user_id, message=message, type=notif_type))
        flash('Notification sent to user.', 'success')
        
    db.session.commit()
    return redirect(url_for('admin_dashboard'))

@app.route('/apply_event/<int:event_id>', methods=['POST'])
def apply_event(event_id):
    if 'user_id' not in session: return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    if user.role != 'student': return redirect(url_for('index'))
    
    event = Event.query.get_or_404(event_id)
    category = request.form.get('category', 'participation')
    points = event.participation_pts if category == 'participation' else event.volunteer_pts
    
    new_app = Application(
        student_id=user.id,
        event_id=event.id,
        application_type='activity',
        point_category=category,
        activity_name=event.name,
        date=event.date,
        description=f"Auto-generated application for {event.name}",
        points_requested=points,
        status='faculty_pending',
        feedback_notes='Awaiting faculty verification of attendance/participation.'
    )
    db.session.add(new_app)
    db.session.add(Notification(user_id=user.id, message=f"Applied for {event.name} ({category}). Waiting for faculty review.", type='info'))
    db.session.commit()
    
    flash(f'Successfully applied for {event.name}!', 'success')
    return redirect(url_for('student_dashboard'))

@app.route('/create_event', methods=['GET', 'POST'])
def create_event():
    if 'user_id' not in session: return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    if user.role not in ['admin', 'faculty']: return redirect(url_for('index'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        date = request.form.get('date')
        participation_pts = int(request.form.get('participation_pts', 0))
        volunteer_pts = int(request.form.get('volunteer_pts', 0))
        
        new_event = Event(
            name=name,
            description=description,
            date=date,
            participation_pts=participation_pts,
            volunteer_pts=volunteer_pts
        )
        db.session.add(new_event)
        
        # Notify all students about the new event
        students = User.query.filter_by(role='student').all()
        for s in students:
            db.session.add(Notification(user_id=s.id, message=f"New event added: {name}! Click to view details.", type='info'))
        
        db.session.commit()
        flash(f'Event "{name}" created successfully!', 'success')
        return redirect(url_for('index'))
        
    return render_template('add_event.html')

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0')
