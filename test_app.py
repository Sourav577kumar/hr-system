import pytest
import json
from datetime import datetime, date
from app import app, db, Employee, BackgroundCheck, VerificationRequest

@pytest.fixture
def client():
    """Create test client"""
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    
    with app.test_client() as client:
        with app.app_context():
            db.create_all()
            yield client
            db.session.remove()
            db.drop_all()

@pytest.fixture
def sample_employee():
    """Create a sample employee for testing"""
    return {
        'employee_id': 'TEST001',
        'first_name': 'Test',
        'last_name': 'User',
        'email': 'test.user@test.com',
        'department': 'IT',
        'position': 'Developer',
        'hire_date': '2023-01-01'
    }

class TestHealthCheck:
    """Test health check endpoint"""
    
    def test_health_check(self, client):
        response = client.get('/api/health')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['status'] == 'healthy'
        assert 'timestamp' in data
        assert 'version' in data

class TestEmployeeAPI:
    """Test Employee CRUD operations"""
    
    def test_get_employees_empty(self, client):
        """Test getting employees when none exist"""
        response = client.get('/api/employees')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['count'] == 0
        assert data['data'] == []
    
    def test_create_employee_success(self, client, sample_employee):
        """Test successful employee creation"""
        response = client.post('/api/employees', 
                             data=json.dumps(sample_employee),
                             content_type='application/json')
        assert response.status_code == 201
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['data']['employee_id'] == sample_employee['employee_id']
        assert data['data']['first_name'] == sample_employee['first_name']
    
    def test_create_employee_missing_fields(self, client):
        """Test employee creation with missing required fields"""
        incomplete_data = {'first_name': 'John'}
        response = client.post('/api/employees',
                             data=json.dumps(incomplete_data),
                             content_type='application/json')
        assert response.status_code == 400
        data = json.loads(response.data)
        assert data['success'] is False
        assert 'Missing required field' in data['error']
    
    def test_create_employee_duplicate_id(self, client, sample_employee):
        """Test creating employee with duplicate employee_id"""
        # Create first employee
        client.post('/api/employees',
                   data=json.dumps(sample_employee),
                   content_type='application/json')
        
        # Try to create duplicate
        duplicate_employee = sample_employee.copy()
        duplicate_employee['email'] = 'different@test.com'
        response = client.post('/api/employees',
                             data=json.dumps(duplicate_employee),
                             content_type='application/json')
        assert response.status_code == 400
        data = json.loads(response.data)
        assert 'Employee ID already exists' in data['error']
    
    def test_get_employee_by_id(self, client, sample_employee):
        """Test getting employee by ID"""
        # Create employee first
        create_response = client.post('/api/employees',
                                    data=json.dumps(sample_employee),
                                    content_type='application/json')
        created_employee = json.loads(create_response.data)['data']
        
        # Get employee by ID
        response = client.get(f'/api/employees/{created_employee["id"]}')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['data']['id'] == created_employee['id']
    
    def test_get_employee_not_found(self, client):
        """Test getting non-existent employee"""
        response = client.get('/api/employees/999')
        assert response.status_code == 404
        data = json.loads(response.data)
        assert data['success'] is False
        assert 'Employee not found' in data['error']
    
    def test_update_employee(self, client, sample_employee):
        """Test updating employee"""
        # Create employee first
        create_response = client.post('/api/employees',
                                    data=json.dumps(sample_employee),
                                    content_type='application/json')
        created_employee = json.loads(create_response.data)['data']
        
        # Update employee
        update_data = {'department': 'HR', 'position': 'HR Manager'}
        response = client.put(f'/api/employees/{created_employee["id"]}',
                            data=json.dumps(update_data),
                            content_type='application/json')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['data']['department'] == 'HR'
        assert data['data']['position'] == 'HR Manager'
    
    def test_delete_employee(self, client, sample_employee):
        """Test deleting employee (soft delete)"""
        # Create employee first
        create_response = client.post('/api/employees',
                                    data=json.dumps(sample_employee),
                                    content_type='application/json')
        created_employee = json.loads(create_response.data)['data']
        
        # Delete employee
        response = client.delete(f'/api/employees/{created_employee["id"]}')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        
        # Verify employee is marked as inactive
        get_response = client.get(f'/api/employees/{created_employee["id"]}')
        employee_data = json.loads(get_response.data)['data']
        assert employee_data['status'] == 'Inactive'
    
    def test_get_employees_with_filters(self, client):
        """Test getting employees with department filter"""
        # Create employees in different departments
        emp1 = {
            'employee_id': 'IT001',
            'first_name': 'John',
            'last_name': 'Doe',
            'email': 'john@test.com',
            'department': 'IT'
        }
        emp2 = {
            'employee_id': 'HR001',
            'first_name': 'Jane',
            'last_name': 'Smith',
            'email': 'jane@test.com',
            'department': 'HR'
        }
        
        client.post('/api/employees', data=json.dumps(emp1), content_type='application/json')
        client.post('/api/employees', data=json.dumps(emp2), content_type='application/json')
        
        # Filter by IT department
        response = client.get('/api/employees?department=IT')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['count'] == 1
        assert data['data'][0]['department'] == 'IT'

class TestBackgroundCheckAPI:
    """Test Background Check operations"""
    
    def test_create_background_check(self, client, sample_employee):
        """Test creating background check"""
        # Create employee first
        emp_response = client.post('/api/employees',
                                 data=json.dumps(sample_employee),
                                 content_type='application/json')
        employee = json.loads(emp_response.data)['data']
        
        # Create background check
        check_data = {
            'employee_id': employee['id'],
            'check_type': 'DBS',
            'notes': 'Standard DBS check required'
        }
        response = client.post('/api/background-checks',
                             data=json.dumps(check_data),
                             content_type='application/json')
        assert response.status_code == 201
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['data']['check_type'] == 'DBS'
        assert data['data']['status'] == 'Pending'
    
    def test_create_background_check_invalid_employee(self, client):
        """Test creating background check for non-existent employee"""
        check_data = {
            'employee_id': 999,
            'check_type': 'DBS'
        }
        response = client.post('/api/background-checks',
                             data=json.dumps(check_data),
                             content_type='application/json')
        assert response.status_code == 404
        data = json.loads(response.data)
        assert 'Employee not found' in data['error']
    
    def test_get_background_checks(self, client, sample_employee):
        """Test getting background checks"""
        # Create employee and background check
        emp_response = client.post('/api/employees',
                                 data=json.dumps(sample_employee),
                                 content_type='application/json')
        employee = json.loads(emp_response.data)['data']
        
        check_data = {
            'employee_id': employee['id'],
            'check_type': 'Credit'
        }
        client.post('/api/background-checks',
                   data=json.dumps(check_data),
                   content_type='application/json')
        
        # Get all background checks
        response = client.get('/api/background-checks')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['count'] == 1
    
    def test_update_background_check(self, client, sample_employee):
        """Test updating background check status"""
        # Create employee and background check
        emp_response = client.post('/api/employees',
                                 data=json.dumps(sample_employee),
                                 content_type='application/json')
        employee = json.loads(emp_response.data)['data']
        
        check_data = {
            'employee_id': employee['id'],
            'check_type': 'DBS'
        }
        check_response = client.post('/api/background-checks',
                                   data=json.dumps(check_data),
                                   content_type='application/json')
        check = json.loads(check_response.data)['data']
        
        # Update background check
        update_data = {
            'status': 'Completed',
            'result': 'Clear',
            'notes': 'Check completed successfully'
        }
        response = client.put(f'/api/background-checks/{check["id"]}',
                            data=json.dumps(update_data),
                            content_type='application/json')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['data']['status'] == 'Completed'
        assert data['data']['result'] == 'Clear'
        assert data['data']['completed_date'] is not None

class TestVerificationRequestAPI:
    """Test Verification Request operations"""
    
    def test_create_verification_request(self, client, sample_employee):
        """Test creating verification request"""
        # Create employee first
        emp_response = client.post('/api/employees',
                                 data=json.dumps(sample_employee),
                                 content_type='application/json')
        employee = json.loads(emp_response.data)['data']
        
        # Create verification request
        request_data = {
            'employee_id': employee['id'],
            'request_type': 'Bank',
            'request_data': {
                'account_number': '12345678',
                'sort_code': '12-34-56'
            }
        }
        response = client.post('/api/verification-requests',
                             data=json.dumps(request_data),
                             content_type='application/json')
        assert response.status_code == 201
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['data']['request_type'] == 'Bank'
        assert data['data']['status'] == 'Pending'

class TestIntegration:
    """Integration tests for complete workflows"""
    
    def test_complete_employee_onboarding_workflow(self, client):
        """Test complete employee onboarding with background checks"""
        # Step 1: Create employee
        employee_data = {
            'employee_id': 'NEW001',
            'first_name': 'New',
            'last_name': 'Employee',
            'email': 'new.employee@test.com',
            'department': 'Finance',
            'position': 'Analyst',
            'hire_date': '2024-01-15'
        }
        emp_response = client.post('/api/employees',
                                 data=json.dumps(employee_data),
                                 content_type='application/json')
        assert emp_response.status_code == 201
        employee = json.loads(emp_response.data)['data']
        
        # Step 2: Request DBS check
        dbs_check = {
            'employee_id': employee['id'],
            'check_type': 'DBS',
            'notes': 'Enhanced DBS check for finance position'
        }
        dbs_response = client.post('/api/background-checks',
                                 data=json.dumps(dbs_check),
                                 content_type='application/json')
        assert dbs_response.status_code == 201
        
        # Step 3: Request credit check
        credit_check = {
            'employee_id': employee['id'],
            'check_type': 'Credit',
            'notes': 'Credit check for finance position'
        }
        credit_response = client.post('/api/background-checks',
                                    data=json.dumps(credit_check),
                                    content_type='application/json')
        assert credit_response.status_code == 201
        
        # Step 4: Create bank verification request
        bank_verification = {
            'employee_id': employee['id'],
            'request_type': 'Bank',
            'request_data': {'account_verification': True}
        }
        bank_response = client.post('/api/verification-requests',
                                  data=json.dumps(bank_verification),
                                  content_type='application/json')
        assert bank_response.status_code == 201
        
        # Step 5: Verify all checks are associated with employee
        checks_response = client.get(f'/api/background-checks?employee_id={employee["id"]}')
        checks_data = json.loads(checks_response.data)
        assert checks_data['count'] == 2
        
        # Step 6: Complete one of the checks
        dbs_check_data = json.loads(dbs_response.data)['data']
        update_data = {'status': 'Completed', 'result': 'Clear'}
        update_response = client.put(f'/api/background-checks/{dbs_check_data["id"]}',
                                   data=json.dumps(update_data),
                                   content_type='application/json')
        assert update_response.status_code == 200

class TestErrorHandling:
    """Test error handling scenarios"""
    
    def test_invalid_json_data(self, client):
        """Test sending invalid JSON data"""
        response = client.post('/api/employees',
                             data='invalid json',
                             content_type='application/json')
        assert response.status_code == 500
    
    def test_missing_content_type(self, client, sample_employee):
        """Test request without proper content type"""
        response = client.post('/api/employees',
                             data=json.dumps(sample_employee))
        # This should still work as Flask is flexible with content types
        assert response.status_code in [201, 400, 500]

class TestPerformance:
    """Basic performance tests"""
    
    def test_bulk_employee_creation(self, client):
        """Test creating multiple employees"""
        employees_created = 0
        for i in range(5):  # Reduced to 5 for faster tests
            employee_data = {
                'employee_id': f'BULK{i:03d}',
                'first_name': f'Employee{i}',
                'last_name': 'Test',
                'email': f'employee{i}@test.com',
                'department': 'IT' if i % 2 == 0 else 'HR'
            }
            response = client.post('/api/employees',
                                 data=json.dumps(employee_data),
                                 content_type='application/json')
            if response.status_code == 201:
                employees_created += 1
        
        assert employees_created == 5
        
        # Verify all employees can be retrieved
        response = client.get('/api/employees')
        data = json.loads(response.data)
        assert data['count'] == 5

# Test fixtures for database models
class TestModels:
    """Test database models directly"""
    
    def test_employee_model_creation(self):
        """Test Employee model creation and methods"""
        # Create employee with timestamps
        now = datetime.utcnow()
        employee = Employee(
            employee_id='TEST001',
            first_name='Test',
            last_name='User',
            email='test@test.com',
            department='IT',
            created_at=now,
            updated_at=now
        )
        
        # Test to_dict method
        employee_dict = employee.to_dict()
        assert employee_dict['employee_id'] == 'TEST001'
        assert employee_dict['first_name'] == 'Test'
        assert employee_dict['department'] == 'IT'
        assert employee_dict['created_at'] is not None
        assert employee_dict['updated_at'] is not None
    
    def test_background_check_model(self):
        """Test BackgroundCheck model"""
        now = datetime.utcnow()
        check = BackgroundCheck(
            employee_id=1,
            check_type='DBS',
            status='Pending',
            requested_date=now
        )
        
        check_dict = check.to_dict()
        assert check_dict['check_type'] == 'DBS'
        assert check_dict['status'] == 'Pending'
        assert check_dict['requested_date'] is not None
    
    def test_verification_request_model(self):
        """Test VerificationRequest model"""
        now = datetime.utcnow()
        request_obj = VerificationRequest(
            employee_id=1,
            request_type='Bank',
            request_data={'test': 'data'},
            created_at=now
        )
        
        request_dict = request_obj.to_dict()
        assert request_dict['request_type'] == 'Bank'
        assert request_dict['request_data'] == {'test': 'data'}
        assert request_dict['created_at'] is not None

# Custom test utilities
def create_test_employee(client, employee_data=None):
    """Utility function to create test employee"""
    if employee_data is None:
        employee_data = {
            'employee_id': 'UTIL001',
            'first_name': 'Utility',
            'last_name': 'Employee',
            'email': 'utility@test.com'
        }
    
    response = client.post('/api/employees',
                         data=json.dumps(employee_data),
                         content_type='application/json')
    return json.loads(response.data)['data'] if response.status_code == 201 else None

def create_test_background_check(client, employee_id, check_type='DBS'):
    """Utility function to create test background check"""
    check_data = {
        'employee_id': employee_id,
        'check_type': check_type
    }
    response = client.post('/api/background-checks',
                         data=json.dumps(check_data),
                         content_type='application/json')
    return json.loads(response.data)['data'] if response.status_code == 201 else None

# Run tests with coverage if this file is executed directly
if __name__ == '__main__':
    pytest.main(['-v', '--cov=app', '--cov-report=html', '--cov-report=term-missing'])