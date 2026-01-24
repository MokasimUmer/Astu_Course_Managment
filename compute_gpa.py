from app import create_app
from models import db, User, StudentCourseAttempt, GradeScale, GradeScaleEntry

def get_gpa_for_letter(letter, department_id=None):
    if not letter:
        return None
    key = letter.strip().upper()
    if department_id:
        scale = GradeScale.query.filter_by(department_id=department_id).first()
        if scale:
            for e in scale.entries:
                if e.letter and e.letter.strip().upper() == key:
                    return e.gpa_value
    scale = GradeScale.query.filter_by(department_id=None).first()
    if scale:
        for e in scale.entries:
            if e.letter and e.letter.strip().upper() == key:
                return e.gpa_value
    return None

def run():
    app = create_app()
    with app.app_context():
        user = User.query.filter_by(university_id='ugr123').first()
        if not user:
            print('USER_NOT_FOUND')
            return
        attempts = StudentCourseAttempt.query.filter_by(student_id=user.id).all()
        total_points = 0.0
        total_credits = 0
        for a in attempts:
            gpa = get_gpa_for_letter(a.grade_letter, user.department_id)
            if gpa is None:
                continue
            credits = a.course.credit_hours
            total_points += credits * gpa
            total_credits += credits
        cgpa = (round(total_points/total_credits,2) if total_credits else None)
        print('Computed CGPA for', user.university_id, '=>', cgpa)

if __name__ == '__main__':
    run()
