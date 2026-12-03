# Harbour LMS

Logistics Management System for warehouse dock appointments and daily queue operations.

## What It Does

Harbour LMS manages dock bookings and vehicle queues at warehouse loading bays. The system replaces phone-based scheduling with a centralized web application that tracks appointments from creation through completion.

**Core features**:
- Appointment management with unique reference numbers
- Gate check-in with daily queue tickets  
- Real-time queue board (Waiting / Called / In Service)
- Dock assignment and operation tracking
- Automated notifications for key events
- Dashboard metrics and operational reports
- Complete audit trail for all state changes
- Role-based access (Operator / Supervisor / Admin)

## Requirements

- Python 3.10 or higher
- Modern web browser (Chrome, Firefox, Safari, Edge)
- SQLite for development, PostgreSQL for production

## Quick Start

### Installation
Clone the repository:
```bash
git clone https://github.com/your-org/COMP3500SEF-G20.git
cd COMP3500SEF-G20
```
Create and activate virtual environment:
```bash
python -m venv venv
venv\Scripts\activate
source venv/bin/activate
```
Install dependencies:
```bash
pip install -r requirements.txt
```
Initialize database with sample data:
```bash
python db.py
```
Run the application:
```bash
python app.py
```
Open `http://localhost:5000` in your browser.

## Project Structure

    COMP3500SEF-G20/
    ├── app.py                  Main application entry
    ├── db.py                   Database schema and sample data
    ├── requirements.txt        Python dependencies
    ├── lms.db                  SQLite database (auto-generated)
    ├── views/
    │   ├── common.py          Shared utilities
    │   ├── dashboard.py       Dashboard metrics
    │   ├── appointments.py    Booking management
    │   ├── reports.py         Analytics
    │   └── queue.py           Queue operations (pending)
    ├── templates/
    │   ├── base.html          Base layout
    │   ├── dashboard.html     Dashboard page
    │   ├── appointments.html  Appointment list
    │   ├── appointment.html   Appointment detail
    │   └── reports.html       Reports page
    ├── static/
    │   └── app.css            Styles
    ├── tests/
    │   └── test_app.py        Acceptance tests (T-01 to T-09)
    └── docs/
        ├── requirements.md    Requirements specification
        ├── design.md          Technical design
        └── diagrams/          PlantUML diagrams

## Running Tests

Run all acceptance tests:
```bash
python -m unittest tests.test_app
```
Run specific test:
```bash
python -m unittest tests.test_app.T04_ConfirmAppointmentTest
```
Verbose output:
```bash
python -m unittest tests.test_app -v
```
Some tests require the complete Flask application and will skip gracefully if `app.py` is not yet available.

## Sample Data

The initial database includes:
- 1 warehouse: HK-KC (Kowloon Central)
- 2 docks: D1-1 (DRY), D1-2 (COLD)  
- 2 services: Standard Unloading (45min), Cold Chain (60min)
- 1 client: Pearl River Electronics
- 2 users: Test Operator, Test Admin
- 3 appointments in various states
- 1 queue ticket in WAITING status

## Usage

### Operator Workflow
**Confirm an appointment**:
1. Navigate to Appointments (`/appointments`)
2. Open appointment detail
3. Click "Confirm" button
4. System sends BOOKING_CONFIRMED notification
**Check in vehicle at gate**:
1. Open appointment detail
2. Click "Check in" button  
3. System generates queue ticket (e.g., Q1129-03)
**Call next vehicle**:
1. Navigate to Queue Board (`/queue`)
2. Click "Call Next" button
3. System calls earliest waiting vehicle
**Start work**:
1. Click "Start work" from queue board or appointment detail
2. System marks dock as BUSY
**Complete work**:
1. Click "Complete work" button
2. System records completion time and releases dock

### Administrator Workflow
**View system metrics**:
- Open Dashboard (`/`) for today's stats
**Manage users**:
- Navigate to Admin (`/admin`)
- Suspend or reactivate accounts
**Generate reports**:
- Navigate to Reports (`/reports`)
- View status distribution, completion rates, wait times

## Configuration

### Database
**Development**: Uses `lms.db` in project root (auto-created by `db.py`).
**Production**: Set environment variable for PostgreSQL:
```bash
export DATABASE_URL="postgresql://user:password@localhost:5432/harbour_lms"
python db.py  # Create schema
python app.py
```

### Timezone
Application uses Asia/Hong_Kong (UTC+8). To change, edit `HKT` constant:
```python
HKT = timezone(timedelta(hours=8))
```

### Grace Period
On-time completion grace period is 15 minutes. To adjust, edit `GRACE_MINUTES` in `views/dashboard.py`.

## Troubleshooting

### Database already exists
Delete and recreate:
```bash
rm lms.db
python db.py
```

### Module import error
Ensure virtual environment is activated:
```bash
source venv/bin/activate
venv\Scripts\activate
pip install -r requirements.txt
```

### Port already in use
Change port in `app.py`:
```python
app.run(debug=True, port=5001)
```
Or kill the process:
```bash
netstat -ano | findstr :5000
taskkill /PID <process_id> /F

lsof -ti:5000 | xargs kill -9
```

### Test failures
Ensure `app.py` exists and exports Flask app:
```python
app = Flask(__name__)
# route definitions...

if __name__ == '__main__':
    app.run(debug=True)
```

### Database lock error (SQLite)
SQLite serializes writes. For production, use PostgreSQL. For development, ensure only one process accesses the database.

## Deployment

### Production checklist
- Set `DATABASE_URL` to PostgreSQL connection string
- Run `db.py` on production database
- Set `FLASK_ENV=production`
- Configure Gunicorn with 4 workers
- Set up Nginx reverse proxy with SSL
- Configure firewall (ports 80, 443)
- Set up automated backups

### Gunicorn configuration
Create `gunicorn_config.py`:
```python
bind = "127.0.0.1:8000"
workers = 4
worker_class = "sync"
timeout = 120
accesslog = "/var/log/harbour-lms/access.log"
errorlog = "/var/log/harbour-lms/error.log"
loglevel = "info"
```

Start:
```bash
gunicorn -c gunicorn_config.py app:app
```

### Nginx configuration
```nginx
server {
    listen 80;
    server_name harbour-lms.example.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    location /static {
        alias /path/to/COMP3500SEF-G20/static;
        expires 30d;
    }
}
```

## Development

### Code style
- Follow PEP 8
- Use 4 spaces for indentation
- Maximum line length: 100 characters
- Descriptive names, minimal comments

### Adding routes
1. Create handler in appropriate view module
2. Register blueprint in `app.py` if new
3. Create template in `templates/`
4. Add navigation link in `base.html`
5. Write acceptance test

### Schema changes
1. Modify CREATE TABLE in `db.py`
2. Delete `lms.db`
3. Run `python db.py`
4. Update affected queries
5. Update tests

## Git Workflow

```bash
git checkout -b feature/appointment-operations
git add views/appointments.py tests/test_app.py
git commit -m "Implement appointment confirmation"
git push -u origin feature/appointment-operations
```

One branch per module; merge to `main` only after the acceptance tests pass.

## Pre-Submission Checklist

```bash
python -m unittest tests.test_app          # all 9 acceptance tests must pass
rm lms.db && python db.py                  # rebuild the demo database from scratch
python app.py                              # smoke-test the running app
cd docs/diagrams && plantuml -tpng *.puml  # regenerate diagrams if sources changed
git add . && git commit -m "Final verification" && git push
```

## Team

This project is coursework for COMP 3500 Software Engineering Fundamentals, Group 20.

**Members**:
- Member A: Data layer, ER diagram
- Member B: Appointment queries, list page
- Member C: Appointment operations, detail page
- Member D: Queue, admin, notifications
- Member E: Dashboard, reports
- Member F: Layout, styling
- Member G: Testing, documentation

## License

Academic project. All rights reserved.

## Documentation

- `README.md` - This file
- `docs/requirements.md` - Functional requirements (FR-01 to FR-07)
- `docs/design.md` - Technical architecture
- `docs/diagrams/` - PlantUML diagrams (state machines, ER, use cases, workflows)
- `docs/testing_guide.md` - Testing methodology

For questions, check the documentation or visit the GitHub repository issues page.
