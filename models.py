from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import validates

db = SQLAlchemy()
#database tables
class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    university_id = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    department = db.relationship('Department', back_populates='users')
    attempts = db.relationship('StudentCourseAttempt', back_populates='student', cascade='all, delete-orphan')
    
    @property
    def is_authenticated(self):
        return True
    
    @property
    def is_active(self):
        return True
    
    @property
    def is_anonymous(self):
        return False
    
    def get_id(self):
        return str(self.id)

class Department(db.Model):
    __tablename__ = 'departments'
    
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    
    users = db.relationship('User', back_populates='department')
    courses = db.relationship('Course', back_populates='department', cascade='all, delete-orphan')
    semesters = db.relationship('Semester', back_populates='department', cascade='all, delete-orphan')
    rules = db.relationship('AcademicRule', back_populates='department', cascade='all, delete-orphan')
    gradescales = db.relationship('GradeScale', back_populates='department', cascade='all, delete-orphan')

class Course(db.Model):
    __tablename__ = 'courses'
    
    id = db.Column(db.Integer, primary_key=True)
    unique_id = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(200), nullable=False)
    credit_hours = db.Column(db.Integer, nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True)
    
    department = db.relationship('Department', back_populates='courses')
    prerequisites = db.relationship('CoursePrerequisite', foreign_keys='CoursePrerequisite.course_id', 
                                   back_populates='course', cascade='all, delete-orphan')
    semester_courses = db.relationship('SemesterCourse', back_populates='course', cascade='all, delete-orphan')
    attempts = db.relationship('StudentCourseAttempt', back_populates='course', cascade='all, delete-orphan')

class CoursePrerequisite(db.Model):
    __tablename__ = 'course_prerequisites'
    
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('courses.id'), nullable=False)
    prerequisite_course_id = db.Column(db.Integer, db.ForeignKey('courses.id'), nullable=False)
    
    course = db.relationship('Course', foreign_keys=[course_id], back_populates='prerequisites')
    prerequisite = db.relationship('Course', foreign_keys=[prerequisite_course_id])

class Semester(db.Model):
    __tablename__ = 'semesters'
    
    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=False)
    index = db.Column(db.Integer, nullable=False)  # 1, 2, 3...
    name = db.Column(db.String(100), nullable=False)  # e.g., "Fall 2024"
    
    department = db.relationship('Department', back_populates='semesters')
    semester_courses = db.relationship('SemesterCourse', back_populates='semester', cascade='all, delete-orphan')
    attempts = db.relationship('StudentCourseAttempt', back_populates='semester', cascade='all, delete-orphan')
    
    __table_args__ = (db.UniqueConstraint('department_id', 'index', name='unique_department_semester'),)

class SemesterCourse(db.Model):
    __tablename__ = 'semester_courses'
    
    id = db.Column(db.Integer, primary_key=True)
    semester_id = db.Column(db.Integer, db.ForeignKey('semesters.id'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('courses.id'), nullable=False)
    
    semester = db.relationship('Semester', back_populates='semester_courses')
    course = db.relationship('Course', back_populates='semester_courses')
    
    __table_args__ = (db.UniqueConstraint('semester_id', 'course_id', name='unique_semester_course'),)

class AcademicRule(db.Model):
    __tablename__ = 'academic_rules'
    
    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True)  # NULL = global rule
    max_credits_per_semester = db.Column(db.Integer, nullable=True)
    gpa_threshold_warning = db.Column(db.Float, nullable=True)
    gpa_threshold_probation = db.Column(db.Float, nullable=True)
    gpa_threshold_dismissal = db.Column(db.Float, nullable=True)
    
    department = db.relationship('Department', back_populates='rules')

class GradeScale(db.Model):
    __tablename__ = 'grade_scales'
    
    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True)  # NULL = global scale
    name = db.Column(db.String(100), nullable=True)
    
    department = db.relationship('Department', back_populates='gradescales')
    entries = db.relationship('GradeScaleEntry', back_populates='scale', cascade='all, delete-orphan')

class GradeScaleEntry(db.Model):
    __tablename__ = 'grade_scale_entries'
    
    id = db.Column(db.Integer, primary_key=True)
    scale_id = db.Column(db.Integer, db.ForeignKey('grade_scales.id'), nullable=False)
    letter = db.Column(db.String(10), nullable=False)
    min_percentage = db.Column(db.Float, nullable=True)
    gpa_value = db.Column(db.Float, nullable=False)
    
    scale = db.relationship('GradeScale', back_populates='entries')
    
    __table_args__ = (db.UniqueConstraint('scale_id', 'letter', name='unique_scale_letter'),)

class StudentCourseAttempt(db.Model):
    __tablename__ = 'student_course_attempts'
    
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('courses.id'), nullable=False)
    semester_id = db.Column(db.Integer, db.ForeignKey('semesters.id'), nullable=False)
    grade_letter = db.Column(db.String(10), nullable=True)
    grade_percent = db.Column(db.Float, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    student = db.relationship('User', back_populates='attempts')
    course = db.relationship('Course', back_populates='attempts')
    semester = db.relationship('Semester', back_populates='attempts')
