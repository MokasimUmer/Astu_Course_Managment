from app import create_app
from models import db, User, StudentCourseAttempt, GradeScale, Course, GradeScaleEntry

def run():
    app = create_app()
    with app.app_context():
        uid = 'ugr123'
        user = User.query.filter_by(university_id=uid).first()
        if not user:
            print('USER_NOT_FOUND')
            return
        print('USER', user.id, user.university_id, 'dept', user.department_id)
        attempts = StudentCourseAttempt.query.filter_by(student_id=user.id).all()
        if not attempts:
            print('NO_ATTEMPTS')
        for a in attempts:
            course = Course.query.get(a.course_id)
            print('ATTEMPT id=', a.id, 'course=', (course.unique_id if course else a.course_id),
                  'sem=', a.semester_id, 'letter=', repr(a.grade_letter), 'percent=', a.grade_percent)

        print('\nGRADE SCALES:')
        for g in GradeScale.query.all():
            print('SCALE', g.id, 'dept', g.department_id, 'name', g.name)
            for e in g.entries:
                print('  ENTRY', repr(e.letter), 'min_pct=', e.min_percentage, 'gpa=', e.gpa_value)

            print('\nALL GRADE SCALE ENTRIES (table):')
            for e in GradeScaleEntry.query.order_by(GradeScaleEntry.id).all():
                print('ENTRY id=', e.id, 'scale_id=', e.scale_id, 'letter=', repr(e.letter), 'gpa=', e.gpa_value)

            # if no entries exist, create default global scale entries now
            if GradeScaleEntry.query.count() == 0:
                print('\nNo grade scale entries found — creating default global scale entries...')
                gs = GradeScale.query.filter_by(department_id=None).first()
                if not gs:
                    gs = GradeScale(department_id=None, name='Default 4.0')
                    db.session.add(gs)
                    db.session.commit()
                defaults = [('A', 4.0), ('A-', 3.75), ('B+', 3.25), ('B', 3.0), ('C', 2.0), ('F', 0.0)]
                for letter, gpa in defaults:
                    e = GradeScaleEntry(scale_id=gs.id, letter=letter, min_percentage=0.0, gpa_value=gpa)
                    db.session.add(e)
                db.session.commit()
                print('Default scale entries created.')
                for e in GradeScaleEntry.query.order_by(GradeScaleEntry.id).all():
                    print('ENTRY id=', e.id, 'scale_id=', e.scale_id, 'letter=', repr(e.letter), 'gpa=', e.gpa_value)

if __name__ == '__main__':
    run()
