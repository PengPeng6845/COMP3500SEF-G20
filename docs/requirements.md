# Requirements Specification

## System Purpose

Harbour LMS manages dock appointments and daily queue operations for warehouse loading bays. It replaces phone-based booking and manual queue management with a centralized web application that tracks every appointment from creation to completion.

## Target Users

**Logistics Client / Driver**: Creates appointments, checks in at gate, monitors queue position
**Warehouse Operator**: Confirms bookings, performs gate check-in, assigns docks, calls vehicles, manages dock operations
**System Administrator**: Manages user accounts, views system-wide reports, configures warehouse settings

## Functional Requirements

### FR-01: Appointment Management
Operators can filter appointment list by status (REQUESTED, CONFIRMED, CHECKED_IN, IN_SERVICE, COMPLETED, CANCELLED, NO_SHOW) and search by reference number, company name, or plate number.

Appointment detail page displays vehicle plate, service type, time slot, assigned dock, client information, and complete audit trail of all state changes.

Operators can confirm REQUESTED appointments (status becomes CONFIRMED, generates BOOKING_CONFIRMED notification) and cancel REQUESTED or CONFIRMED appointments (appointments already checked in cannot be cancelled).

Operators can assign or reassign docks to appointments in REQUESTED, CONFIRMED, or CHECKED_IN status. System validates that dock type matches service type and no overlapping time slots exist on the same dock.

### FR-02: Gate Check-in
Operators check in vehicles by entering appointment reference or plate number. Only appointments in REQUESTED or CONFIRMED status can be checked in; other statuses are rejected with reason displayed.

Successful check-in changes appointment status to CHECKED_IN, records check-in timestamp, and atomically generates queue ticket with status WAITING and unique daily number format QMMDD-NN.

Queue numbers reset daily and increment sequentially within each day.

### FR-03: Queue Board
Queue board displays three columns: Waiting, Called, and In Service. Each queue ticket shows appointment reference, company name, plate number, service type, and assigned dock.

"Call Next" button selects earliest checked-in vehicle with WAITING status and changes to CALLED, generating QUEUE_CALLED notification.

Operators can manually call specific tickets from waiting queue or skip called/waiting tickets (status changes to SKIPPED, generates NO_SHOW_WARNING notification).

Queue board shows current dock status (FREE or BUSY) for all docks and displays count of completed appointments for current day.

### FR-04: Dock Operations
Starting work requires assigned dock (operation fails if dock not assigned). Start work changes appointment to IN_SERVICE, queue ticket to IN_SERVICE, and dock to BUSY in single transaction.

Completing work changes appointment to COMPLETED, queue ticket to DONE, and dock to FREE. Appointment completion timestamp recorded in completed_at field.

Same dock cannot have two concurrent operations (second start attempt fails). Dock list displays code, warehouse, type, and current status.

### FR-05: Notifications
System generates BOOKING_CONFIRMED notification when appointment transitions from REQUESTED to CONFIRMED.

System generates QUEUE_CALLED notification when queue ticket transitions to CALLED.

System generates NO_SHOW_WARNING notification when appointment marked NO_SHOW or queue ticket skipped.

Notification records include timestamp and delivery channel (v1: in_app only). Appointment detail page displays all notifications in reverse chronological order. Notification records are read-only.

### FR-06: Reports & Analytics
Dashboard displays five key metrics: appointments today, completed today, vehicles in queue, dock utilization percentage, on-time completion percentage.

Dock utilization calculated as (busy docks / total docks) × 100. On-time completion defined as completed_at ≤ slot_end + 15 minutes grace period.

Dashboard shows 7-day appointment volume chart with today highlighted and recent 8 events across all entities.

Reports page shows appointment count by status across all warehouses and calculates average queue wait time (checked_in_at to started_at). All metrics computed from database queries.

### FR-07: User & Role Management－
Administrator can view list of all users with role and status, suspend ACTIVE users (status changes to SUSPENDED), and reactivate SUSPENDED users (status changes to ACTIVE).

User status changes recorded in event log with actor and timestamp. Three roles supported: OPERATOR (appointments and queue), SUPERVISOR (reports), ADMIN (user management).

## Non-Functional Requirements

### Performance－
Page load time 95th percentile < 400ms for list and detail pages. Support 50 concurrent operators without degradation. Notification record created within 10 seconds of call action. Keyword search returns results within 200ms.

### Data Integrity－
Multi-table operations execute within single transaction (check-in, start work, complete work). State transitions use conditional updates `WHERE id = ? AND status = ?` to prevent concurrent modification.

Event log is append-only (no updates or deletes). Queue number generation is atomic within transaction to prevent duplicates.

### Security (v1 Scope)
All user input validated server-side before processing. Plate numbers normalized to uppercase with spaces and hyphens removed before storage.

Status values validated against enumeration before database write. Cross-entity references validated (assigned dock belongs to appointment's warehouse).

Error pages do not expose stack traces or database connection details.

### Availability
System available 08:00–20:00 HKT with 99.5% uptime during operating hours. Downtime outside operating hours allowed for maintenance.

### Auditability
100% of appointment status changes recorded in event log. Event records include entity type, entity ID, action, actor, timestamp, and optional note.

Appointment detail page displays complete audit trail from creation to current state. Event records immutable after creation.

### Maintainability
Domain logic (slot conflicts, queue sequencing, state transitions) independent of Flask framework. Domain functions testable without database or HTTP layer.

All database queries use parameterized statements. Template names match route names for easy navigation.

## Data Format Specifications

### Identifiers
**Appointment Reference**: `APT-YYYY-NNNN` (e.g., `APT-2026-0247`)  
**Queue Number**: `QMMDD-NN` (e.g., `Q1129-03`)  
**Dock Code**: `D<warehouse>-<number>` (e.g., `D1-2`)  
**Warehouse Code**: `AA-BB` uppercase (e.g., `HK-KC`)

### Field Constraints
**plate**: 4–8 characters, uppercase A–Z and 0–9, no spaces or hyphens  
**company**: 1–80 characters, unicode letters, digits, `& . , ( ) - '`  
**contact**: 1–40 characters, unicode letters, spaces, `. - '`  
**phone**: 8–20 characters, digits, spaces, `+ - ( )` (optional)  
**origin, destination**: 1–60 characters, unicode letters, digits, spaces, `- . ,`  
**weight_kg**: 0.1–30000, max 1 decimal, no negatives  
**slot_start, slot_end**: `YYYY-MM-DD HH:MM`, 24-hour, timezone Asia/Hong_Kong  
**duration_min**: 5–480 minutes  
**note**: 0–200 characters (optional)

### Enumerations
**appointments.status**: REQUESTED, CONFIRMED, CHECKED_IN, IN_SERVICE, COMPLETED, CANCELLED, NO_SHOW
**queue_tickets.status**: WAITING, CALLED, IN_SERVICE, DONE, SKIPPED
**docks.status**: FREE, BUSY
**docks.dock_type, services.dock_type**: DRY, COLD, BULK
**users.role**: OPERATOR, SUPERVISOR, ADMIN
**users.status**: ACTIVE, SUSPENDED
**notifications.kind**: BOOKING_CONFIRMED, REMINDER, QUEUE_CALLED, NO_SHOW_WARNING, RESCHEDULED
**notifications.channel**: email, sms, in_app

## UI Pages

**Dashboard** `/` - All roles  
**Appointments List** `/appointments` - OPERATOR, SUPERVISOR, ADMIN  
**Appointment Detail** `/appointments/<id>` - OPERATOR, SUPERVISOR, ADMIN  
**Appointment Action** `/appointments/<id>/<action>` - OPERATOR, ADMIN  
**Queue Board** `/queue` - OPERATOR, SUPERVISOR, ADMIN  
**Queue Action** `/queue/<id>/<action>` - OPERATOR, ADMIN  
**User Management** `/admin` - ADMIN only  
**Reports** `/reports` - SUPERVISOR, ADMIN

## Acceptance Test Scenarios

**T-01**: Open dashboard - Display 5 metrics, 7-day chart, today's schedule, recent events
**T-02**: Filter appointments by status - List shows only appointments matching selected status
**T-03**: Open appointment detail - Show client info, dock assignment, audit trail, notification history
**T-04**: Confirm REQUESTED appointment - Status changes to CONFIRMED, BOOKING_CONFIRMED notification created
**T-05**: Check in CONFIRMED appointment - Status changes to CHECKED_IN, queue ticket created with WAITING status and unique number
**T-06**: Click "Call Next" - Earliest WAITING ticket changes to CALLED, QUEUE_CALLED notification created
**T-07**: Open queue board - Display three columns (Waiting/Called/In Service), dock status, today's completion count
**T-08**: Suspend ACTIVE user - Status changes to SUSPENDED, event record created with actor and timestamp
**T-09**: Open reports page - Display status distribution, completion rate by warehouse, average wait time

## Known Limitations (v1)

**Account sign-in**: Username/password sign-in with server-side session and hashed passwords (Flask-Login/CSRF hardening is future work)
**Single warehouse only**: Schema supports multiple, logic assumes one (v1.1)
**Queue wait estimate based on position**: Not per-dock history (v1.1)
**SQLite for development**: Sequential writes suitable for 50 users (use PostgreSQL for production)
**Notifications written but not delivered**: In-app display only (v1.1 adds SMS/email)
**No automatic reminder for upcoming slots**: Operator calls client (v1.1 adds scheduled job)
**No ANPR gate integration**: Manual plate entry (v1.2)

## Out of Scope

The following are explicitly excluded from v1 deliverables:
Billing and invoicing (separate finance system), route optimization (research topic), license plate recognition hardware (requires physical integration), native mobile applications (responsive web suffices), multi-site scheduling across warehouses, real-time WebSocket updates (page refresh acceptable), cargo manifest validation, driver credential verification.

## Deliverables

### Source Code
GitHub repository (public or instructor-accessible), complete Flask application with all pages functional, SQLite database auto-created by `db.py` on first run, README with installation and execution instructions, automated tests for all nine acceptance scenarios.

### Documentation
Project report (PDF, ≤ 1000 words): purpose, process, requirements, design, implementation, verification, management, conclusion. GitHub link in first line. Submission via OLE by Group Leader, deadline: 2026-12-08.

### Demonstration Materials
Sample data included in `db.py` for immediate demo, screenshots of all pages in various states, test execution results showing all T-01 through T-09 passing.
