from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from datetime import datetime
import os
from werkzeug.security import generate_password_hash
import logging

# Initialize Flask app
app = Flask(__name__)

# Configuration - Using SQLite (no setup required!)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///hr_system.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'your-secret-key-here'

# Initialize extensions
db = SQLAlchemy(app)
migrate = Migrate(app, db)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Models
class Employee(db.Model):
    __tablename__ = 'employees'
    
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.String(20), unique=True, nullable=False)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    phone = db.Column(db.String(20))
    department = db.Column(db.String(50))
    position = db.Column(db.String(100))
    hire_date = db.Column(db.Date)
    status = db.Column(db.String(20), default='Active')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    background_checks = db.relationship('BackgroundCheck', backref='employee', lazy=True)
    
    def to_dict(self):
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'email': self.email,
            'phone': self.phone,
            'department': self.department,
            'position': self.position,
            'hire_date': self.hire_date.isoformat() if self.hire_date else None,
            'status': self.status,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

class BackgroundCheck(db.Model):
    __tablename__ = 'background_checks'
    
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    check_type = db.Column(db.String(50), nullable=False)
    status = db.Column(db.String(20), default='Pending')
    requested_date = db.Column(db.DateTime, default=datetime.utcnow)
    completed_date = db.Column(db.DateTime)
    result = db.Column(db.String(20))
    notes = db.Column(db.Text)
    external_reference = db.Column(db.String(100))
    
    def to_dict(self):
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'check_type': self.check_type,
            'status': self.status,
            'requested_date': self.requested_date.isoformat() if self.requested_date else None,
            'completed_date': self.completed_date.isoformat() if self.completed_date else None,
            'result': self.result,
            'notes': self.notes,
            'external_reference': self.external_reference
        }

class VerificationRequest(db.Model):
    __tablename__ = 'verification_requests'
    
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    request_type = db.Column(db.String(50), nullable=False)
    request_data = db.Column(db.JSON)
    response_data = db.Column(db.JSON)
    status = db.Column(db.String(20), default='Pending')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    processed_at = db.Column(db.DateTime)
    
    def to_dict(self):
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'request_type': self.request_type,
            'request_data': self.request_data,
            'response_data': self.response_data,
            'status': self.status,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'processed_at': self.processed_at.isoformat() if self.processed_at else None
        }

# API Routes
@app.route('/api/employees', methods=['GET'])
def get_employees():
    """Get all employees with optional filtering"""
    try:
        department = request.args.get('department')
        status = request.args.get('status', 'Active')
        
        query = Employee.query
        if department:
            query = query.filter(Employee.department == department)
        if status:
            query = query.filter(Employee.status == status)
            
        employees = query.all()
        return jsonify({
            'success': True,
            'data': [emp.to_dict() for emp in employees],
            'count': len(employees)
        }), 200
    except Exception as e:
        logger.error(f"Error fetching employees: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/employees', methods=['POST'])
def create_employee():
    """Create a new employee"""
    try:
        data = request.get_json()
        
        # Validation
        required_fields = ['employee_id', 'first_name', 'last_name', 'email']
        for field in required_fields:
            if field not in data:
                return jsonify({'success': False, 'error': f'Missing required field: {field}'}), 400
        
        # Check if employee_id or email already exists
        if Employee.query.filter_by(employee_id=data['employee_id']).first():
            return jsonify({'success': False, 'error': 'Employee ID already exists'}), 400
        if Employee.query.filter_by(email=data['email']).first():
            return jsonify({'success': False, 'error': 'Email already exists'}), 400
        
        employee = Employee(
            employee_id=data['employee_id'],
            first_name=data['first_name'],
            last_name=data['last_name'],
            email=data['email'],
            phone=data.get('phone'),
            department=data.get('department'),
            position=data.get('position'),
            hire_date=datetime.strptime(data['hire_date'], '%Y-%m-%d').date() if data.get('hire_date') else None
        )
        
        db.session.add(employee)
        db.session.commit()
        
        logger.info(f"Created employee: {employee.employee_id}")
        return jsonify({'success': True, 'data': employee.to_dict()}), 201
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error creating employee: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/employees/<int:emp_id>', methods=['GET'])
def get_employee(emp_id):
    """Get a specific employee"""
    try:
        employee = db.session.get(Employee, emp_id)  # Updated to use session.get()
        if not employee:
            return jsonify({'success': False, 'error': 'Employee not found'}), 404
        return jsonify({'success': True, 'data': employee.to_dict()}), 200
    except Exception as e:
        logger.error(f"Error fetching employee {emp_id}: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/employees/<int:emp_id>', methods=['PUT'])
def update_employee(emp_id):
    """Update an employee"""
    try:
        employee = db.session.get(Employee, emp_id)  # Updated to use session.get()
        if not employee:
            return jsonify({'success': False, 'error': 'Employee not found'}), 404
        
        data = request.get_json()
        
        # Update fields
        for field in ['first_name', 'last_name', 'email', 'phone', 'department', 'position', 'status']:
            if field in data:
                setattr(employee, field, data[field])
        
        if 'hire_date' in data and data['hire_date']:
            employee.hire_date = datetime.strptime(data['hire_date'], '%Y-%m-%d').date()
        
        employee.updated_at = datetime.utcnow()
        db.session.commit()
        
        logger.info(f"Updated employee: {employee.employee_id}")
        return jsonify({'success': True, 'data': employee.to_dict()}), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error updating employee {emp_id}: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/employees/<int:emp_id>', methods=['DELETE'])
def delete_employee(emp_id):
    """Delete an employee (soft delete by changing status)"""
    try:
        employee = db.session.get(Employee, emp_id)  # Updated to use session.get()
        if not employee:
            return jsonify({'success': False, 'error': 'Employee not found'}), 404
        
        employee.status = 'Inactive'
        employee.updated_at = datetime.utcnow()
        db.session.commit()
        
        logger.info(f"Deactivated employee: {employee.employee_id}")
        return jsonify({'success': True, 'message': 'Employee deactivated successfully'}), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error deleting employee {emp_id}: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/background-checks', methods=['GET'])
def get_background_checks():
    """Get all background checks"""
    try:
        employee_id = request.args.get('employee_id')
        check_type = request.args.get('check_type')
        status = request.args.get('status')
        
        query = BackgroundCheck.query
        if employee_id:
            query = query.filter(BackgroundCheck.employee_id == employee_id)
        if check_type:
            query = query.filter(BackgroundCheck.check_type == check_type)
        if status:
            query = query.filter(BackgroundCheck.status == status)
            
        checks = query.all()
        return jsonify({
            'success': True,
            'data': [check.to_dict() for check in checks],
            'count': len(checks)
        }), 200
    except Exception as e:
        logger.error(f"Error fetching background checks: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/background-checks', methods=['POST'])
def create_background_check():
    """Create a new background check"""
    try:
        data = request.get_json()
        
        # Validation
        required_fields = ['employee_id', 'check_type']
        for field in required_fields:
            if field not in data:
                return jsonify({'success': False, 'error': f'Missing required field: {field}'}), 400
        
        # Verify employee exists
        employee = db.session.get(Employee, data['employee_id'])  # Updated to use session.get()
        if not employee:
            return jsonify({'success': False, 'error': 'Employee not found'}), 404
        
        check = BackgroundCheck(
            employee_id=data['employee_id'],
            check_type=data['check_type'],
            notes=data.get('notes'),
            external_reference=data.get('external_reference')
        )
        
        db.session.add(check)
        db.session.commit()
        
        logger.info(f"Created background check for employee {data['employee_id']}")
        return jsonify({'success': True, 'data': check.to_dict()}), 201
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error creating background check: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/background-checks/<int:check_id>', methods=['PUT'])
def update_background_check(check_id):
    """Update a background check"""
    try:
        check = db.session.get(BackgroundCheck, check_id)  # Updated to use session.get()
        if not check:
            return jsonify({'success': False, 'error': 'Background check not found'}), 404
        
        data = request.get_json()
        
        # Update fields
        for field in ['status', 'result', 'notes', 'external_reference']:
            if field in data:
                setattr(check, field, data[field])
        
        if data.get('status') == 'Completed' and not check.completed_date:
            check.completed_date = datetime.utcnow()
        
        db.session.commit()
        
        logger.info(f"Updated background check {check_id}")
        return jsonify({'success': True, 'data': check.to_dict()}), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error updating background check {check_id}: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/verification-requests', methods=['POST'])
def create_verification_request():
    """Create a verification request to external systems"""
    try:
        data = request.get_json()
        
        required_fields = ['employee_id', 'request_type']
        for field in required_fields:
            if field not in data:
                return jsonify({'success': False, 'error': f'Missing required field: {field}'}), 400
        
        request_obj = VerificationRequest(
            employee_id=data['employee_id'],
            request_type=data['request_type'],
            request_data=data.get('request_data', {})
        )
        
        db.session.add(request_obj)
        db.session.commit()
        
        logger.info(f"Created verification request for employee {data['employee_id']}")
        return jsonify({'success': True, 'data': request_obj.to_dict()}), 201
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error creating verification request: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

#@app.route('/api/health', methods=['GET'])
#def health_check():
 #   """Health check endpoint"""
  #  return jsonify({
   #     'status': 'healthy',
    #    'timestamp': datetime.utcnow().isoformat(),
     #   'version': '1.0.0'
    #}), 200

# Error handlers
@app.errorhandler(404)
def not_found(error):
    return jsonify({'success': False, 'error': 'Resource not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return jsonify({'success': False, 'error': 'Internal server error'}), 500

# Initialize database when app starts
def init_db():
    """Initialize database tables"""
    try:
        db.create_all()
        
        # Create sample data if no employees exist
        if Employee.query.count() == 0:
            sample_employees = [
                Employee(
                    employee_id='EMP001',
                    first_name='John',
                    last_name='Smith',
                    email='john.smith@regentcollege.ac.uk',
                    department='IT',
                    position='Software Developer',
                    hire_date=datetime(2023, 1, 15).date()
                ),
                Employee(
                    employee_id='EMP002',
                    first_name='Sarah',
                    last_name='Johnson',
                    email='sarah.johnson@regentcollege.ac.uk',
                    department='HR',
                    position='HR Manager',
                    hire_date=datetime(2022, 6, 10).date()
                ),
                Employee(
                    employee_id='EMP008',
                    first_name='Aarav',
                    last_name='Sharma',
                    email='aarav.sharma@regentcollege.ac.uk',
                    department='Engineering',
                    position='Backend Developer',
                    hire_date=datetime(2023, 3, 20).date()
                ),
                Employee(
                    employee_id='EMP009',
                    first_name='Meera',
                    last_name='Kapoor',
                    email='meera.kapoor@regentcollege.ac.uk',
                    department='Design',
                    position='UI/UX Designer',
                    hire_date=datetime(2022, 11, 5).date()
                ),
                Employee(
                    employee_id='EMP010',
                    first_name='Rohan',
                    last_name='Verma',
                    email='rohan.verma@regentcollege.ac.uk',
                    department='Marketing',
                    position='Digital Marketing Specialist',
                    hire_date=datetime(2021, 8, 12).date()
                ),
                Employee(
                    employee_id='EMP011',
                    first_name='Priya',
                    last_name='Mehta',
                    email='priya.mehta@regentcollege.ac.uk',
                    department='Finance',
                    position='Accountant',
                    hire_date=datetime(2020, 2, 17).date()
                ),
                Employee(
                    employee_id='EMP012',
                    first_name='Dev',
                    last_name='Patel',
                    email='dev.patel@regentcollege.ac.uk',
                    department='IT',
                    position='DevOps Engineer',
                    hire_date=datetime(2023, 5, 1).date()
                ),
                Employee(
                    employee_id='EMP013',
                    first_name='Ananya',
                    last_name='Rao',
                    email='ananya.rao@regentcollege.ac.uk',
                    department='HR',
                    position='Recruiter',
                    hire_date=datetime(2022, 9, 30).date()
                ),
                Employee(
                    employee_id='EMP014',
                    first_name='Vikram',
                    last_name='Singh',
                    email='vikram.singh@regentcollege.ac.uk',
                    department='Engineering',
                    position='Frontend Developer',
                    hire_date=datetime(2021, 4, 25).date()
                ),
                Employee(
                    employee_id='EMP015',
                    first_name='Isha',
                    last_name='Malhotra',
                    email='isha.malhotra@regentcollege.ac.uk',
                    department='Admin',
                    position='Office Administrator',
                    hire_date=datetime(2019, 12, 3).date()
                ),
                Employee(
                    employee_id='EMP016',
                    first_name='Nikhil',
                    last_name='Jain',
                    email='nikhil.jain@regentcollege.ac.uk',
                    department='Research',
                    position='Data Analyst',
                    hire_date=datetime(2023, 7, 7).date()
                )
            ]
            
            for emp in sample_employees:
                db.session.add(emp)
            
            db.session.commit()
            logger.info("✅ Sample data created successfully!")
        else:
            logger.info(f"✅ Database already contains {Employee.query.count()} employees")
            
    except Exception as e:
        logger.error(f"❌ Database initialization error: {str(e)}")

if __name__ == '__main__':
    with app.app_context():
        print("🔄 Initializing database...")
        init_db()
    
    # Use Waitress for Windows compatibility
    try:
        from waitress import serve
        print("\n🚀 Starting HR System API with SQLite...")
        print("📊 API available at: http://localhost:5000")
        print("🏥 Health check: http://localhost:5000/api/health")
        print("👥 Employees API: http://localhost:5000/api/employees")
        print("💾 Database file: hr_system.db (created automatically)")
        print("\n🎯 Press Ctrl+C to stop the server")
        print("-" * 50)
        serve(app, host='0.0.0.0', port=5000)
    except ImportError:
        # Fallback to Flask development server
        print("\n🚀 Starting HR System API with Flask dev server...")
        print("📊 API available at: http://localhost:5000")
        app.run(debug=True, host='0.0.0.0', port=5000)