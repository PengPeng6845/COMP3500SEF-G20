# Testing Guide

## Overview

This document describes the testing strategy, test structure, and execution procedures for Harbour LMS.

## Testing Strategy

We use a simplified test pyramid focused on integration tests with database operations. Unit tests for domain logic are future work.

Integration Tests (T-01 to T-11)
Route handlers with test database

**Unit Tests**: Domain layer business rules (future work)  
**Integration Tests**: Route handlers with test database (current implementation)  
**E2E Tests**: Manual browser testing (pre-deployment)

## Test Framework

Framework: Python `unittest` (standard library)  
Database: In-memory SQLite created per test class  
HTTP Client: Flask test client (when app.py available)

## Test Structure

### TestBase Class
Base class providing temporary SQLite database per test class, schema creation matching production, sample data seeding for consistent fixtures, and automatic cleanup after tests.
Key methods:
- `setUp()` - Create database, schema, sample data
- `tearDown()` - Close connections, delete temp files
- `_create_schema()` - Execute CREATE TABLE statements
- `_seed_test_data()` - Insert test fixtures

### Test Fixture
Each test inherits these fixtures from TestBase:
**Warehouse**: `self.wh_id` (HK-KC)  
**Docks**: `self.dock1_id` (D1-1 DRY), `self.dock2_id` (D1-2 COLD)  
**Services**: `self.service1_id` (Standard), `self.service2_id` (Cold Chain)  
**Client**: `self.client_id` (Pearl River Electronics)  
**Users**: `self.op_id` (Test Operator), `self.supervisor_id` (Test Supervisor); test accounts `operator`, `supervisor`, `admin`, `suspended`, all password `testpass123`  
**Appointments**: `self.appt1_id` (REQUESTED), `self.appt2_id` (CONFIRMED), `self.appt3_id` (CHECKED_IN)

## Acceptance Tests

### T-01: Dashboard Displays Metrics
Operator opens dashboard page. Expected: HTTP 200, page contains "Appointments today", "Completed today", "Vehicles in queue", "Dock utilization". Verification by string presence in response body.

### T-02: Filter Appointments by Status
Operator filters appointment list to show only CONFIRMED status. Expected: HTTP 200, page contains APT-2026-0002 (CONFIRMED), does not contain APT-2026-0001 (REQUESTED). Verification by string presence/absence.

### T-03: Appointment Detail Shows Audit Trail
Operator opens appointment detail page. Expected: HTTP 200, page contains appointment reference number and "Booking created" event. Verification that event log displayed.

### T-04: Confirm REQUESTED Appointment
Operator confirms appointment in REQUESTED status. Expected: Appointment status changes to CONFIRMED, BOOKING_CONFIRMED notification created, event log entry added. Verification by database query.

### T-05: Check-in Generates Queue Ticket
Operator checks in CONFIRMED appointment at gate. Expected: Appointment status changes to CHECKED_IN, queue ticket created with WAITING status, queue number format QMMDD-NN, event log entry added. Verification by database queries.

### T-06: Call Next Changes Earliest Waiting Ticket
Operator clicks "Call Next" button on queue board. Expected: Earliest WAITING ticket (by issued_at) changes to CALLED, QUEUE_CALLED notification created, event log entry added. Verification by database query.

### T-07: Queue Board Shows Three Columns
Operator opens queue board page. Expected: HTTP 200, page contains "Waiting", "Called", "In Service" sections. Verification by string presence.

### T-08: Suspend Active User
Administrator suspends active operator account. Expected: User status changes from ACTIVE to SUSPENDED, event log entry with SUSPENDED action. Verification by database query.

### T-09: Reports Display Statistics
Supervisor opens reports page. Expected: HTTP 200, page contains "Status distribution", "Completion rate", "Average wait". Verification by string presence.

### T-10: Start Rejected Until Ticket Is Called
Operator opens a CHECKED_IN appointment whose queue ticket is still WAITING and tries to start work. Expected: POST returns 302, the detail page no longer offers "Start work", the appointment stays CHECKED_IN and the ticket stays WAITING. Verification by page content and database queries.

### T-11: Account Login Controls Admin and Reports
The login page is public; anonymous pages redirect to `/login?next=...`. An OPERATOR can use the dashboard, appointments and queue board, but `/reports` and `/admin` return 403. An ADMIN can open `/admin`. A bad password and a suspended account both return 401. Logout clears the session.

## Running Tests

### All tests
```bash
python -m unittest tests.test_app
```

or

```bash
python run_tests.py
```

Output:
```
test_dashboard_displays_metrics ... ok
test_filter_by_status ... ok
...
Ran 16 tests in 13.4s
OK
```

### Single test class
```bash
python -m unittest tests.test_app.T04_ConfirmAppointmentTest
```

### Single test method
```bash
python -m unittest tests.test_app.T04_ConfirmAppointmentTest.test_confirm_requested_appointment
```

### Verbose output
```bash
python -m unittest tests.test_app -v
```

## Test Skipping

Tests that require Flask application check for `app.py` availability:
```python
if self.client is None:
    self.skipTest("Flask app not available")
```
The current suite has Flask installed and reports 0 skipped. The guard remains for environments where `app.py` or Flask is unavailable.

## Coverage Analysis

Install coverage tool:
```bash
pip install coverage
```
Run tests with coverage:
```bash
coverage run -m unittest tests.test_app
coverage report
coverage html
```
Open `htmlcov/index.html` for detailed line-by-line coverage. Target coverage: ≥ 80% for all modules except templates.

## Continuous Integration

GitHub Actions workflow example (`.github/workflows/test.yml`):

```yaml
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v3
    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.10'
    - name: Install dependencies
      run: pip install -r requirements.txt
    - name: Run tests
      run: python -m unittest tests.test_app -v
```

Tests run automatically on every push and pull request.

## Manual Testing Checklist

After automated tests pass, verify these scenarios manually:

### Appointment flow
- Create appointment with all fields
- Confirm appointment from detail page
- Cancel appointment before check-in
- Assign dock with type validation
- Check in appointment at gate
- View queue ticket on board
- Call next vehicle from queue
- Start work at assigned dock
- Complete work and release dock

### Error handling
- Check in already checked-in appointment (should reject)
- Start work without assigned dock (should reject)
- Assign dock with wrong type (should reject)
- Assign dock with time slot conflict (should reject)
- Cancel appointment after check-in (should reject)

### Authentication and roles
- Anonymous `/` redirects to `/login?next=...`
- `operator1` / `gate1234` signs in and sees Dashboard, Appointments and Queue board only
- `supervisor` / `super1234` can open Reports
- `admin` / `admin1234` can open User management
- `old` / `old1234` is suspended and gets 401
- Sign out clears the session and returns to `/login`

### UI responsiveness
- Desktop view (1920×1080)
- Tablet view (768×1024)
- Mobile view (375×667)
- Navigation menu accessible on all sizes
- Tables scroll horizontally on narrow screens

### Performance
- Dashboard loads in < 400ms with 100 appointments
- Appointment search returns results in < 200ms
- Queue board updates without noticeable lag
- Multiple operators can work simultaneously

## Troubleshooting

### Database lock error
Problem: `sqlite3.OperationalError: database is locked`  
Cause: Multiple processes accessing same SQLite file  
Solution: Each test creates isolated database; ensure no external process holds lock

### Import error
Problem: `ModuleNotFoundError: No module named 'app'`  
Cause: Flask app not yet implemented  
Solution: Tests gracefully skip when app unavailable; implement app.py to enable route tests

### Test data inconsistenc
Problem: Tests fail due to unexpected fixture state  
Cause: Shared state between tests  
Solution: Each test class gets fresh database via `setUp()`; never modify TestBase fixtures within tests

### Assertion failure
Problem: `AssertionError: 0 != 1`  
Cause: Database update affected 0 rows (concurrent modification)  
Solution: Check SQL WHERE clause includes status condition; verify fixture data matches test expectations

## Test Maintenance

### Adding new test
1. Create test class inheriting from TestBase
2. Name test method starting with `test_`
3. Use `self.assertEqual()`, `self.assertIn()`, etc.
4. Add docstring describing scenario
5. Update this guide with new test description

### Updating fixtures
When schema changes:
1. Update `_create_schema()` in TestBase
2. Update `_seed_test_data()` to match new constraints
3. Update fixture references in affected tests
4. Run all tests to verify no regressions

### Deprecating test
Do not delete tests. Instead:
1. Add `@unittest.skip("reason")` decorator
2. Document reason in test docstring
3. Create issue to remove or update test

## Best Practices
**Do**:
- Keep tests independent (no shared state)
- Use descriptive test method names
- Assert specific expected values, not just "not empty"
- Test both happy path and error cases
- Clean up resources in `tearDown()`

**Don't**:
- Rely on test execution order
- Use sleep() to wait for conditions
- Test multiple scenarios in single test method
- Modify TestBase fixtures during test
- Skip assertions because "it looks right"

## Resources
- unittest: https://docs.python.org/3/library/unittest.html
- Flask Testing: https://flask.palletsprojects.com/en/3.0.x/testing/
- SQLite Python: https://docs.python.org/3/library/sqlite3.html
