import sys
import re  # Added for grade validation
try:
    from flask import Flask, render_template, request, redirect, url_for, flash
    from flask_login import LoginManager, login_user, login_required, logout_user, current_user
    from werkzeug.security import check_password_hash, generate_password_hash
    from models import db, User, Department, Course, CoursePrerequisite, Semester, AcademicRule, SemesterCourse, GradeScale, GradeScaleEntry, StudentCourseAttempt
    import os
except ModuleNotFoundError as e:
    print(f"Missing Python package: {e.name}\nInstall dependencies with: pip install -r requirements.txt")
    sys.exit(1)

def create_app(db_path=None):
    app = Flask(__name__, template_folder='templates', static_folder='static')
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret')
    if not db_path:
        db_path = 'sqlite:///data.db'
    app.config['SQLALCHEMY_DATABASE_URI'] = db_path
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    db.init_app(app)

    # Ensure DB tables exist and perform simple migrations for SQLite
    from sqlalchemy import text
    with app.app_context():
        try:
            db.create_all()
        except Exception:
            pass

        # add missing users.department_id column if needed
        try:
            res = db.session.execute(text("PRAGMA table_info(users)"))
            cols = [r[1] for r in res.fetchall()]
            if 'department_id' not in cols:
                try:
                    db.session.execute(text('ALTER TABLE users ADD COLUMN department_id INTEGER'))
                    db.session.commit()
                except Exception:
                    db.session.rollback()
        except Exception:
            # pragma may fail if DB not sqlite or table doesn't exist; ignore
            pass
        # Ensure there is a global grade scale with entries
        try:
            from models import GradeScale, GradeScaleEntry
            global_scale = GradeScale.query.filter_by(department_id=None).first()
            if not global_scale:
                global_scale = GradeScale(department_id=None, name='Default 4.0')
                db.session.add(global_scale)
                db.session.commit()
            # if scale has no entries, populate defaults
            if not global_scale.entries:
                defaults = [('A', 4.0), ('A-', 3.75), ('B+', 3.25), ('B', 3.0), ('C', 2.0), ('F', 0.0)]
                for letter, gpa in defaults:
                    # some DBs may have min_percentage NON NULL; use 0.0 as safe default
                    e = GradeScaleEntry(scale_id=global_scale.id, letter=letter, min_percentage=0.0, gpa_value=gpa)
                    db.session.add(e)
                db.session.commit()
        except Exception:
            # ignore if models not available yet
            pass

    login_manager = LoginManager()
    login_manager.login_view = 'admin_login'
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    @app.route('/')
    def index():
        if current_user.is_authenticated:
            if current_user.is_admin:
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('student_dashboard'))
        departments = Department.query.order_by(Department.name).all()
        return render_template('index.html', departments=departments)

    @app.route('/signup', methods=['POST'])
    def signup():
        university_id = request.form.get('university_id')
        password = request.form.get('password')
        department_id = request.form.get('department_id')
        if not university_id or not password or not department_id:
            flash('University ID, password and department are required', 'danger')
            return redirect(url_for('index'))
        if User.query.filter_by(university_id=university_id).first():
            flash('User already exists', 'danger')
            return redirect(url_for('index'))
        user = User(university_id=university_id, password_hash=generate_password_hash(password), is_admin=False, department_id=int(department_id))
        db.session.add(user)
        db.session.commit()
        login_user(user)
        return redirect(url_for('student_dashboard'))

    @app.route('/login', methods=['POST'])
    def login():
        university_id = request.form.get('university_id')
        password = request.form.get('password')
        user = User.query.filter_by(university_id=university_id).first()
        if not user or not check_password_hash(user.password_hash, password) or user.is_admin:
            flash('Invalid credentials or admin login (use admin link)', 'danger')
            return redirect(url_for('index'))
        login_user(user)
        return redirect(url_for('student_dashboard'))

    @app.route('/logout')
    @login_required
    def logout():
        logout_user()
        return redirect(url_for('index'))

    @app.route('/admin/login', methods=['GET', 'POST'])
    def admin_login():
        if request.method == 'POST':
            university_id = request.form.get('university_id')
            password = request.form.get('password')
            user = User.query.filter_by(university_id=university_id).first()
            if not user or not check_password_hash(user.password_hash, password) or not user.is_admin:
                flash('Invalid credentials or not an admin', 'danger')
                return redirect(url_for('admin_login'))
            login_user(user)
            return redirect(url_for('admin_dashboard'))
        return render_template('admin_login.html')

    @app.route('/admin/logout')
    @login_required
    def admin_logout():
        logout_user()
        return redirect(url_for('admin_login'))

    def admin_only(view):
        from functools import wraps
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_admin:
                return ("Forbidden", 403)
            return view(*args, **kwargs)
        return wrapped

    @app.route('/admin/dashboard')
    @login_required
    @admin_only
    def admin_dashboard():
        departments = Department.query.order_by(Department.name).all()
        courses = Course.query.order_by(Course.unique_id).all()
        rules = AcademicRule.query.all()
        semesters = Semester.query.order_by(Semester.department_id, Semester.index).all()
        gradescales = GradeScale.query.order_by(GradeScale.department_id).all()
        student_count = User.query.filter_by(is_admin=False).count()
        
        return render_template('admin_dashboard.html', 
                             departments=departments, 
                             courses=courses, 
                             rules=rules, 
                             semesters=semesters, 
                             gradescales=gradescales,
                             student_count=student_count)

    def _get_gpa_for_letter(letter, department_id=None):
        if not letter:
            return None
        key = letter.strip().upper()
        # try dept-specific scale first
        if department_id:
            scale = GradeScale.query.filter_by(department_id=department_id).first()
            if scale:
                for e in scale.entries:
                    if e.letter and e.letter.strip().upper() == key:
                        return e.gpa_value
        # fallback global
        scale = GradeScale.query.filter_by(department_id=None).first()
        if scale:
            for e in scale.entries:
                if e.letter and e.letter.strip().upper() == key:
                    return e.gpa_value
        return None

    @app.route('/student/dashboard')
    @login_required
    def student_dashboard():
        if current_user.is_admin:
            return redirect(url_for('admin_dashboard'))
        dept_id = current_user.department_id
        semesters = Semester.query.filter_by(department_id=dept_id).order_by(Semester.index).all()
        
        # build view data
        view_semesters = []
        for sem in semesters:
            courses_in_sem = []
            for sc in sem.semester_courses:
                course = sc.course
                # find attempt in this semester
                attempt = StudentCourseAttempt.query.filter_by(student_id=current_user.id, course_id=course.id, semester_id=sem.id).order_by(StudentCourseAttempt.created_at.desc()).first()
                attempts_all = StudentCourseAttempt.query.filter_by(student_id=current_user.id, course_id=course.id).order_by(StudentCourseAttempt.created_at).all()
                status = 'Pending'
                if attempt and attempt.grade_letter:
                    gpa = _get_gpa_for_letter(attempt.grade_letter, dept_id)
                    if gpa is None:
                        status = f'Graded ({attempt.grade_letter})'
                    elif gpa == 0:
                        status = 'Failed'
                    else:
                        status = 'Passed'
                if len(attempts_all) > 1:
                    status = 'Retaken' if status != 'Pending' else 'Retaken (no grade yet)'
                courses_in_sem.append({
                    'course': course, 
                    'status': status, 
                    'attempt': attempt,
                    'attempts': attempts_all  # Added for attempt tracking
                })
            view_semesters.append({'semester': sem, 'courses': courses_in_sem})

        # compute semester and cumulative GPA
        semester_gpas = {}
        total_points = 0.0
        total_credits = 0
        for sem in semesters:
            sem_points = 0.0
            sem_credits = 0
            attempts = StudentCourseAttempt.query.filter_by(student_id=current_user.id, semester_id=sem.id).all()
            for a in attempts:
                gpa = _get_gpa_for_letter(a.grade_letter, dept_id)
                if gpa is None:
                    continue
                credits = a.course.credit_hours
                sem_points += credits * gpa
                sem_credits += credits
            semester_gpas[sem.id] = (round(sem_points / sem_credits, 2) if sem_credits else None)
            total_points += sem_points
            total_credits += sem_credits
        cumulative_gpa = (round(total_points / total_credits, 2) if total_credits else None)

        # Calculate total credits completed (only passed courses)
        completed_credits = 0
        all_attempts = StudentCourseAttempt.query.filter_by(student_id=current_user.id).all()
        for attempt in all_attempts:
            gpa = _get_gpa_for_letter(attempt.grade_letter, dept_id)
            if gpa and gpa > 0:  # Only count passed courses
                completed_credits += attempt.course.credit_hours
        
        # Calculate GPA progress for visual indicator
        max_possible_gpa = 4.0
        gpa_progress = 0
        if cumulative_gpa is not None:
            gpa_progress = min((cumulative_gpa / max_possible_gpa) * 100, 100)

        # determine academic standing using AcademicRule (department-specific then global)
        rule = None
        if dept_id:
            rule = AcademicRule.query.filter_by(department_id=dept_id).first()
        if not rule:
            rule = AcademicRule.query.filter_by(department_id=None).first()

        academic_status = 'N/A'
        if cumulative_gpa is None:
            academic_status = 'N/A'
        else:
            # check dismissal, probation, warning thresholds (lower GPA worse)
            if rule and rule.gpa_threshold_dismissal is not None and cumulative_gpa < rule.gpa_threshold_dismissal:
                academic_status = 'Dismissed'
            elif rule and rule.gpa_threshold_probation is not None and cumulative_gpa < rule.gpa_threshold_probation:
                academic_status = 'Probation'
            elif rule and rule.gpa_threshold_warning is not None and cumulative_gpa < rule.gpa_threshold_warning:
                academic_status = 'Warning'
            else:
                academic_status = 'Good Standing'

        # Recommendation engine: trigger only if student has any failed attempts (gpa == 0)
        failed_attempts = StudentCourseAttempt.query.filter_by(student_id=current_user.id).all()
        failed_course_ids = set()
        for a in failed_attempts:
            gpa = _get_gpa_for_letter(a.grade_letter, dept_id)
            if gpa == 0:
                failed_course_ids.add(a.course_id)

        recommendations = {'add': [], 'drop': []}
        if failed_course_ids:
            # build map of course prerequisites and reverse dependency map
            prereqs = {}
            revdeps = {}
            for cp in CoursePrerequisite.query.all():
                prereqs.setdefault(cp.course_id, []).append(cp.prerequisite_course_id)
                revdeps.setdefault(cp.prerequisite_course_id, []).append(cp.course_id)

            # find blocked courses (depend on any failed course)
            blocked_courses = set()
            for fc in failed_course_ids:
                for dep in revdeps.get(fc, []):
                    blocked_courses.add(dep)

            # determine current semester index (use max index where student has attempts, else first)
            sem_indices = [s['semester'].index for s in view_semesters]
            current_index = None
            if sem_indices:
                # max index among semesters with any attempt by this student
                attended = StudentCourseAttempt.query.filter_by(student_id=current_user.id).all()
                attended_sem_ids = set(a.semester_id for a in attended)
                attended_indices = [s['semester'].index for s in view_semesters if s['semester'].id in attended_sem_ids]
                current_index = max(attended_indices) if attended_indices else view_semesters[0]['semester'].index
            else:
                current_index = 1

            # get academic rule max credits
            rule = AcademicRule.query.filter_by(department_id=dept_id).first() or AcademicRule.query.filter_by(department_id=None).first()
            max_credits = rule.max_credits_per_semester if rule and rule.max_credits_per_semester else 18

            # compute planned credits in current semester (sum of courses in that semester where student has attempt or pending)
            current_sem = Semester.query.filter_by(department_id=dept_id, index=current_index).first()
            planned_credits = 0
            current_sem_courses = []
            if current_sem:
                for sc in current_sem.semester_courses:
                    course = sc.course
                    current_sem_courses.append(course)
                    # if student has any attempt in this semester for the course, count it as planned
                    attempt = StudentCourseAttempt.query.filter_by(student_id=current_user.id, course_id=course.id, semester_id=current_sem.id).first()
                    if attempt:
                        planned_credits += course.credit_hours

            unused_credits = max_credits - planned_credits

            # Recommend to Add: find courses offered in current semester that student qualifies for (prereqs satisfied)
            if current_sem:
                for sc in current_sem.semester_courses:
                    course = sc.course
                    # skip if already passed
                    passed = False
                    for a in StudentCourseAttempt.query.filter_by(student_id=current_user.id, course_id=course.id).all():
                        if _get_gpa_for_letter(a.grade_letter, dept_id) and _get_gpa_for_letter(a.grade_letter, dept_id) > 0:
                            passed = True
                            break
                    if passed:
                        continue
                    # check prerequisites
                    needed = prereqs.get(course.id, [])
                    ok = True
                    for p in needed:
                        # student must have passed prerequisite
                        p_passed = False
                        for a in StudentCourseAttempt.query.filter_by(student_id=current_user.id, course_id=p).all():
                            if _get_gpa_for_letter(a.grade_letter, dept_id) and _get_gpa_for_letter(a.grade_letter, dept_id) > 0:
                                p_passed = True
                                break
                        if not p_passed:
                            ok = False
                            break
                    if ok:
                        reason = 'Fills unused credits' if unused_credits > 0 else 'Helpful elective'
                        impact = f'Fills {min(unused_credits, course.credit_hours)} credits' if unused_credits > 0 else 'Minor'
                        recommendations['add'].append({'course': course, 'reason': reason, 'impact': impact})
                        unused_credits = max(0, unused_credits - course.credit_hours)

            # Recommend to Drop: courses in current semester that have no post-dependencies and are offered later
            if current_sem:
                for sc in current_sem.semester_courses:
                    course = sc.course
                    # check if student has attempt (i.e., course occupying credits)
                    attempt = StudentCourseAttempt.query.filter_by(student_id=current_user.id, course_id=course.id, semester_id=current_sem.id).first()
                    if not attempt:
                        continue
                    # has post-deps?
                    post = revdeps.get(course.id, [])
                    if post:
                        continue
                    # is course offered in a later semester?
                    offered_later = SemesterCourse.query.join(Semester).filter(Semester.department_id==dept_id, Semester.index>current_index, SemesterCourse.course_id==course.id).first()
                    if offered_later:
                        reason = 'No post-dependencies and offered later'
                        impact = f'Frees {course.credit_hours} credits now'
                        recommendations['drop'].append({'course': course, 'reason': reason, 'impact': impact})

        return render_template('student_dashboard.html', 
                             semesters=view_semesters, 
                             semester_gpas=semester_gpas, 
                             cumulative_gpa=cumulative_gpa, 
                             student=current_user, 
                             recommendations=recommendations, 
                             academic_status=academic_status,
                             total_credits=completed_credits,
                             gpa_progress=gpa_progress)

    @app.route('/student/semester/grades', methods=['POST'])
    @login_required
    def submit_semester_grades():
        if current_user.is_admin:
            return ("Forbidden", 403)
        
        semester_id = request.form.get('semester_id')
        if not semester_id:
            flash('Semester ID is required', 'danger')
            return redirect(url_for('student_dashboard'))
        
        dept_id = current_user.department_id
        semester = Semester.query.get(int(semester_id))
        
        if not semester or semester.department_id != dept_id:
            flash('Invalid semester', 'danger')
            return redirect(url_for('student_dashboard'))
        
        # Get all courses in this semester
        semester_courses = SemesterCourse.query.filter_by(semester_id=semester.id).all()
        
        success_count = 0
        error_messages = []
        
        for sc in semester_courses:
            course_id = sc.course_id
            course = sc.course
            
            # Check if course already passed (don't allow regrading passed courses)
            passed_attempts = StudentCourseAttempt.query.filter_by(
                student_id=current_user.id,
                course_id=course_id
            ).filter(StudentCourseAttempt.grade_letter.isnot(None)).all()
            
            passed = False
            for attempt in passed_attempts:
                gpa = _get_gpa_for_letter(attempt.grade_letter, dept_id)
                if gpa and gpa > 0:
                    passed = True
                    break
            
            if passed:
                continue  # Skip already passed courses
            
            # Check attempt limit (max 2 attempts)
            attempt_count = StudentCourseAttempt.query.filter_by(
                student_id=current_user.id,
                course_id=course_id
            ).count()
            
            if attempt_count >= 2:
                error_messages.append(f"{course.unique_id}: Maximum 2 attempts reached")
                continue
            
            # Get grade from form
            grade_letter = request.form.get(f'grade_letter_{course_id}', '').strip().upper()
            grade_percent = request.form.get(f'grade_percent_{course_id}')
            
            if not grade_letter:
                continue  # Skip if no grade entered
            
            # Validate grade format
            valid_grades = ['A', 'A-', 'A+', 'B', 'B-', 'B+', 'C', 'C-', 'C+', 'D', 'D-', 'D+', 'F']
            if grade_letter not in valid_grades and not re.match(r'^[A-F][+-]?$', grade_letter):
                error_messages.append(f"{course.unique_id}: Invalid grade format")
                continue
            
            try:
                percent_val = float(grade_percent) if grade_percent else None
            except ValueError:
                percent_val = None
            
            # Check if this exact grade already exists
            existing_grade = StudentCourseAttempt.query.filter_by(
                student_id=current_user.id,
                course_id=course_id,
                semester_id=semester.id,
                grade_letter=grade_letter,
                grade_percent=percent_val
            ).first()
            
            if existing_grade:
                continue  # Skip if identical grade already exists
            
            # Create new attempt
            attempt = StudentCourseAttempt(
                student_id=current_user.id,
                course_id=course_id,
                semester_id=semester.id,
                grade_letter=grade_letter,
                grade_percent=percent_val
            )
            db.session.add(attempt)
            success_count += 1
        
        try:
            db.session.commit()
            if success_count > 0:
                flash(f'Successfully recorded grades for {success_count} course(s)', 'success')
            if error_messages:
                for msg in error_messages[:3]:  # Show first 3 errors
                    flash(msg, 'warning')
                if len(error_messages) > 3:
                    flash(f'... and {len(error_messages) - 3} more errors', 'warning')
        except Exception as e:
            db.session.rollback()
            flash('Error saving grades. Please try again.', 'danger')
        
        return redirect(url_for('student_dashboard'))

    @app.route('/student/grade', methods=['POST'])
    @login_required
    def student_grade():
        """Legacy route for individual grade submission (kept for compatibility)"""
        if current_user.is_admin:
            return ("Forbidden", 403)
        
        course_id = request.form.get('course_id')
        semester_id = request.form.get('semester_id')
        grade_letter = request.form.get('grade_letter')
        grade_percent = request.form.get('grade_percent')
        
        if not course_id or not semester_id or not grade_letter:
            flash('Course, semester and grade letter required', 'danger')
            return redirect(url_for('student_dashboard'))
        
        dept_id = current_user.department_id
        
        # Check attempt limit (max 2 attempts)
        attempt_count = StudentCourseAttempt.query.filter_by(
            student_id=current_user.id,
            course_id=int(course_id)
        ).count()
        
        if attempt_count >= 2:
            flash('Maximum 2 attempts reached for this course', 'danger')
            return redirect(url_for('student_dashboard'))
        
        # Check if course already passed
        passed_attempts = StudentCourseAttempt.query.filter_by(
            student_id=current_user.id,
            course_id=int(course_id)
        ).filter(StudentCourseAttempt.grade_letter.isnot(None)).all()
        
        passed = False
        for attempt in passed_attempts:
            gpa = _get_gpa_for_letter(attempt.grade_letter, dept_id)
            if gpa and gpa > 0:
                passed = True
                break
        
        if passed:
            flash('Cannot regrade a passed course', 'warning')
            return redirect(url_for('student_dashboard'))
        
        # Validate grade format
        valid_grades = ['A', 'A-', 'A+', 'B', 'B-', 'B+', 'C', 'C-', 'C+', 'D', 'D-', 'D+', 'F']
        normalized_letter = grade_letter.strip().upper()
        
        if normalized_letter not in valid_grades and not re.match(r'^[A-F][+-]?$', normalized_letter):
            flash('Invalid grade format. Use A, B+, C-, etc.', 'danger')
            return redirect(url_for('student_dashboard'))
        
        try:
            percent_val = float(grade_percent) if grade_percent else None
        except Exception:
            percent_val = None
        
        # Create new attempt
        a = StudentCourseAttempt(
            student_id=current_user.id, 
            course_id=int(course_id), 
            semester_id=int(semester_id), 
            grade_letter=normalized_letter, 
            grade_percent=percent_val
        )
        db.session.add(a)
        db.session.commit()
        flash('Grade recorded', 'success')
        return redirect(url_for('student_dashboard'))

    @app.route('/admin/department/add', methods=['POST'])
    @login_required
    @admin_only
    def add_department():
        name = request.form.get('name')
        code = request.form.get('code')
        if not name or not code:
            flash('Name and code required', 'danger')
            return redirect(url_for('admin_dashboard'))
        dept = Department(name=name, code=code)
        db.session.add(dept)
        db.session.commit()
        flash('Department added', 'success')
        return redirect(url_for('admin_dashboard'))

    @app.route('/admin/course/add', methods=['POST'])
    @login_required
    @admin_only
    def add_course():
        course_id = request.form.get('course_id')
        name = request.form.get('name')
        credit_hours = request.form.get('credit_hours')
        department_id = request.form.get('department_id')
        prereq_ids = request.form.get('prereq_ids')  # comma separated course unique ids
        if not course_id or not name or not credit_hours:
            flash('Course ID, name, and credit hours required', 'danger')
            return redirect(url_for('admin_dashboard'))
        course = Course(unique_id=course_id, name=name, credit_hours=int(credit_hours))
        if department_id:
            course.department_id = int(department_id)
        db.session.add(course)
        db.session.commit()
        if prereq_ids:
            for pid in [p.strip() for p in prereq_ids.split(',') if p.strip()]:
                prereq = Course.query.filter_by(unique_id=pid).first()
                if prereq:
                    cp = CoursePrerequisite(course_id=course.id, prerequisite_course_id=prereq.id)
                    db.session.add(cp)
            db.session.commit()
        flash('Course added', 'success')
        return redirect(url_for('admin_dashboard'))

    @app.route('/admin/semester/add', methods=['POST'])
    @login_required
    @admin_only
    def add_semester():
        department_id = request.form.get('department_id')
        name = request.form.get('name')
        index = request.form.get('index')
        course_ids = request.form.getlist('course_ids')
        if not department_id or not name or not index:
            flash('Department, name and index required', 'danger')
            return redirect(url_for('admin_dashboard'))
        sem = Semester(department_id=int(department_id), name=name, index=int(index))
        db.session.add(sem)
        db.session.commit()

        # link selected courses to the semester
        for cid in course_ids:
            try:
                c_id = int(cid)
            except Exception:
                continue
            course = Course.query.get(c_id)
            if course:
                sc = SemesterCourse(semester_id=sem.id, course_id=course.id)
                db.session.add(sc)
        db.session.commit()
        flash('Semester added and courses linked', 'success')
        return redirect(url_for('admin_dashboard'))

    @app.route('/admin/rule/add', methods=['POST'])
    @login_required
    @admin_only
    def add_rule():
        department_id = request.form.get('department_id')
        max_credits = request.form.get('max_credits')
        warning = request.form.get('warning_gpa')
        probation = request.form.get('probation_gpa')
        dismissal = request.form.get('dismissal_gpa')
        rule = AcademicRule(department_id=int(department_id) if department_id else None,
                            max_credits_per_semester=int(max_credits) if max_credits else None,
                            gpa_threshold_warning=float(warning) if warning else None,
                            gpa_threshold_probation=float(probation) if probation else None,
                            gpa_threshold_dismissal=float(dismissal) if dismissal else None)
        db.session.add(rule)
        db.session.commit()
        flash('Academic rule added', 'success')
        return redirect(url_for('admin_dashboard'))

    @app.route('/admin/gradescale/add', methods=['POST'])
    @login_required
    @admin_only
    def add_gradescale():
        department_id = request.form.get('department_id')
        name = request.form.get('name')
        entries_text = request.form.get('entries')
        if not entries_text:
            flash('Grade scale entries required', 'danger')
            return redirect(url_for('admin_dashboard'))

        gs = GradeScale(department_id=int(department_id) if department_id else None, name=name)
        db.session.add(gs)
        db.session.commit()

        # Accept flexible formats per line: LETTER=GPA  OR LETTER,GPA  OR LETTER,MIN_PCT,GPA
        for line in entries_text.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            # split by '=' first, then by ','
            if '=' in line:
                parts = [p.strip() for p in line.split('=') if p.strip()]
            else:
                parts = [p.strip() for p in line.split(',') if p.strip()]

            if len(parts) == 2:
                letter = parts[0]
                try:
                    gpa_val = float(parts[1])
                except ValueError:
                    continue
                entry = GradeScaleEntry(scale_id=gs.id, letter=letter, min_percentage=None, gpa_value=gpa_val)
                db.session.add(entry)
            elif len(parts) >= 3:
                letter = parts[0]
                try:
                    min_pct = float(parts[1])
                    gpa_val = float(parts[2])
                except ValueError:
                    continue
                entry = GradeScaleEntry(scale_id=gs.id, letter=letter, min_percentage=min_pct, gpa_value=gpa_val)
                db.session.add(entry)
        db.session.commit()
        flash('Grade scale saved', 'success')
        return redirect(url_for('admin_dashboard'))

    return app

if __name__ == '__main__':
    app = create_app()
    with app.app_context():
        db.create_all()
    app.run(debug=True, port=5000)