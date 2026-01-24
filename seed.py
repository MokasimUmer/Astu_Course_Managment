from app import create_app
from models import (
    db, User, Department, Course, CoursePrerequisite,
    Semester, SemesterCourse, AcademicRule,
    GradeScale, GradeScaleEntry, StudentCourseAttempt
)
from werkzeug.security import generate_password_hash


def seed(db_uri='sqlite:///data.db'):
    app = create_app(db_uri)

    with app.app_context():
        db.create_all()

        # ---------- Admin user ----------
        if not User.query.filter_by(university_id='admin').first():
            admin = User(
                university_id='admin',
                password_hash=generate_password_hash('adminpass'),
                is_admin=True
            )
            db.session.add(admin)

        # ---------- Department ----------
        cs = Department.query.filter_by(code='CS').first()
        if not cs:
            cs = Department(code='CS', name='Computer Science')
            db.session.add(cs)
            db.session.commit()

        # ---------- Courses ----------
        # helper to upsert courses
        def get_or_create_course(unique_id, name, credits):
            c = Course.query.filter_by(unique_id=unique_id).first()
            if not c:
                c = Course(
                    unique_id=unique_id,
                    name=name,
                    credit_hours=credits,
                    department_id=cs.id
                )
                db.session.add(c)
                db.session.commit()
            return c

        cs101 = get_or_create_course('CS101', 'Intro to Programming', 3)
        math101 = get_or_create_course('MATH101', 'Calculus I', 3)
        eng101 = get_or_create_course('ENG101', 'Academic Writing', 2)

        cs102 = get_or_create_course('CS102', 'Data Structures', 3)
        math102 = get_or_create_course('MATH102', 'Calculus II', 3)

        cs201 = get_or_create_course('CS201', 'Algorithms', 3)
        stat201 = get_or_create_course('STAT201', 'Probability & Statistics', 3)
        cs202 = get_or_create_course('CS202', 'Object-Oriented Design', 3)

        cs301 = get_or_create_course('CS301', 'Databases', 3)
        cs302 = get_or_create_course('CS302', 'Operating Systems', 3)

        cs303 = get_or_create_course('CS303', 'Computer Networks', 3)
        cs401 = get_or_create_course('CS401', 'Machine Learning Intro', 3)

        # ---------- Prerequisites ----------
        def add_prereq(course, prereq):
            exists = CoursePrerequisite.query.filter_by(
                course_id=course.id,
                prerequisite_course_id=prereq.id
            ).first()
            if not exists:
                cp = CoursePrerequisite(
                    course_id=course.id,
                    prerequisite_course_id=prereq.id
                )
                db.session.add(cp)

        add_prereq(cs102, cs101)
        add_prereq(math102, math101)
        add_prereq(cs201, cs102)
        add_prereq(stat201, math102)
        add_prereq(cs202, cs102)
        add_prereq(cs301, cs102)
        add_prereq(cs302, cs201)
        add_prereq(cs302, cs202)
        add_prereq(cs303, cs201)
        add_prereq(cs401, cs201)
        add_prereq(cs401, stat201)
        db.session.commit()

        # ---------- Semesters ----------
        def get_or_create_sem(index, name):
            s = Semester.query.filter_by(
                department_id=cs.id,
                index=index
            ).first()
            if not s:
                s = Semester(
                    department_id=cs.id,
                    index=index,
                    name=name
                )
                db.session.add(s)
                db.session.commit()
            return s

        sem1 = get_or_create_sem(1, 'Semester 1')
        sem2 = get_or_create_sem(2, 'Semester 2')
        sem3 = get_or_create_sem(3, 'Semester 3')
        sem4 = get_or_create_sem(4, 'Semester 4')
        sem5 = get_or_create_sem(5, 'Semester 5')
        sem6 = get_or_create_sem(6, 'Semester 6')

        def link_course(sem, course):
            sc = SemesterCourse.query.filter_by(
                semester_id=sem.id,
                course_id=course.id
            ).first()
            if not sc:
                sc = SemesterCourse(
                    semester_id=sem.id,
                    course_id=course.id
                )
                db.session.add(sc)

        # assign courses to semesters
        for c in [cs101, math101, eng101]:
            link_course(sem1, c)
        for c in [cs102, math102]:
            link_course(sem2, c)
        for c in [cs201, stat201, cs202]:
            link_course(sem3, c)
        for c in [cs301, cs302]:
            link_course(sem4, c)
        link_course(sem5, cs303)
        link_course(sem6, cs401)
        db.session.commit()

        # ---------- Academic rule for CS ----------
        cs_rule = AcademicRule.query.filter_by(department_id=cs.id).first()
        if not cs_rule:
            cs_rule = AcademicRule(
                department_id=cs.id,
                max_credits_per_semester=18,
                gpa_threshold_warning=2.25,
                gpa_threshold_probation=2.0,
                gpa_threshold_dismissal=1.75,
            )
            db.session.add(cs_rule)
            db.session.commit()

        # ---------- Global grade scale ----------
        global_scale = GradeScale.query.filter_by(department_id=None).first()
        if not global_scale:
            global_scale = GradeScale(
                department_id=None,
                name='Default 4.0'
            )
            db.session.add(global_scale)
            db.session.commit()

        if not global_scale.entries:
            entries = [
                ('A',   4.0),
                ('A-',  3.75),
                ('B+',  3.25),
                ('B',   3.0),
                ('C',   2.0),
                ('D',   1.0),
                ('F',   0.0),
            ]
            for letter, gpa in entries:
                e = GradeScaleEntry(
                    scale_id=global_scale.id,
                    letter=letter,
                    min_percentage=None,
                    gpa_value=gpa
                )
                db.session.add(e)
            db.session.commit()

        # ---------- Students ----------
        def get_or_create_student(university_id, password, dept):
            u = User.query.filter_by(university_id=university_id).first()
            if not u:
                u = User(
                    university_id=university_id,
                    password_hash=generate_password_hash(password),
                    is_admin=False,
                    department_id=dept.id
                )
                db.session.add(u)
                db.session.commit()
            return u

        s1 = get_or_create_student('s1', 'pass123', cs)
        s2 = get_or_create_student('s2', 'pass123', cs)

        # helper to add attempt if not exists
        def add_attempt(student, course, semester, letter, percent=None):
            existing = StudentCourseAttempt.query.filter_by(
                student_id=student.id,
                course_id=course.id,
                semester_id=semester.id,
                grade_letter=letter
            ).first()
            if not existing:
                a = StudentCourseAttempt(
                    student_id=student.id,
                    course_id=course.id,
                    semester_id=semester.id,
                    grade_letter=letter,
                    grade_percent=percent,
                )
                db.session.add(a)

        # Student 1: some passes + failed CS102
        add_attempt(s1, cs101, sem1, 'C')
        add_attempt(s1, math101, sem1, 'B')
        add_attempt(s1, eng101, sem1, 'B+')

        add_attempt(s1, cs102, sem2, 'F')
        add_attempt(s1, math102, sem2, 'C')

        # Student 2: stronger record
        add_attempt(s2, cs101, sem1, 'A')
        add_attempt(s2, math101, sem1, 'B+')
        add_attempt(s2, eng101, sem1, 'B')

        add_attempt(s2, cs102, sem2, 'B')
        add_attempt(s2, math102, sem2, 'B')

        add_attempt(s2, cs201, sem3, 'B+')
        add_attempt(s2, stat201, sem3, 'C')
        add_attempt(s2, cs202, sem3, 'B')

        db.session.commit()

        print('Seed complete.')
        print('Admin: university_id=admin password=adminpass')
        print('Student 1: university_id=s1 password=pass123')
        print('Student 2: university_id=s2 password=pass123')


if __name__ == '__main__':
    seed()
