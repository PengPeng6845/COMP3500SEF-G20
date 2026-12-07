Harbour LMS - Technical Design

## Architecture Overview
Harbour LMS follows a classic layered architecture with server-side rendering, optimized for small-team delivery and operational simplicity.

### System Layers
┌─────────────────────────────────────┐
│   Presentation Layer (Jinja2)       │  HTML templates, status rendering
├─────────────────────────────────────┤
│   Application Layer (Flask)         │  Route handlers, parameter validation
├─────────────────────────────────────┤
│   Domain Layer (Pure Functions)     │  Business rules, state transitions
├─────────────────────────────────────┤
│   Data Layer (SQLite/PostgreSQL)    │  Persistence, event log
└─────────────────────────────────────┘
**Dependency Rule**: Each layer depends only on layers below. Domain logic remains framework-agnostic for fast unit testing.

### Technology Stack
| Component          | Technology   | Rationale |
| Runtime            | Python 3.10+ | Team familiarity, rapid prototyping |
| Web Framework      | Flask 3.x    | Lightweight, minimal boilerplate |
| Template Engine    | Jinja2       | Server-side rendering, no build step |
| Database (dev)     | SQLite       | Zero configuration, file-based |
| Database (prod)    | PostgreSQL   | ACID compliance, concurrent writes |
| Testing            | unittest     | Standard library, no dependencies |

## State Machines

### Appointment Status Flow
REQUESTED ──┬──> CONFIRMED ──┬──> CHECKED_IN ──> IN_SERVICE ──> COMPLETED
            │                │
            │                └──> NO_SHOW
            │
            └──> CANCELLED


**Transition Rules**:
- `REQUESTED → CONFIRMED`: Operator confirms booking
- `CONFIRMED → CHECKED_IN`: Vehicle arrives at gate
- `REQUESTED → CHECKED_IN`: Walk-in vehicle checks in without prior confirmation (FR-02 allows REQUESTED or CONFIRMED)
- `CHECKED_IN → IN_SERVICE`: Work begins at assigned dock
- `IN_SERVICE → COMPLETED`: Work finished, dock released
- `CONFIRMED/CHECKED_IN → NO_SHOW`: Vehicle fails to arrive within grace period
- `REQUESTED/CONFIRMED → CANCELLED`: Booking cancelled before check-in

**Immutable States**: `COMPLETED`, `CANCELLED`, `NO_SHOW`

### Queue Ticket Status Flow
WAITING ──> CALLED ──> IN_SERVICE ──> DONE
   │           │
   └───────────┴──> SKIPPED

**Transition Rules**:
- `WAITING → CALLED`: Operator calls next ticket
- `CALLED → IN_SERVICE`: Work starts at dock
- `IN_SERVICE → DONE`: Work completes
- `WAITING/CALLED → SKIPPED`: Vehicle not present when called

## Dock Status

### FREE ⇄ BUSY
**Transition Rules**:
- `FREE → BUSY`: Work starts (appointment enters `IN_SERVICE`)
- `BUSY → FREE`: Work completes (appointment enters `COMPLETED`)

## Data Model

### Core Entities
**Warehouses**: Physical locations with docks
**Docks**: Loading bays with type constraints (DRY/COLD/BULK)
**Services**: Work types with duration and dock type requirements
**Clients**: Customers who make appointments
**Users**: Operators, supervisors and administrators with role-based access
**Appointments**: Bookings linking client, service, dock, and time slot
**Queue Tickets**: Day-scoped queue numbers issued at check-in
**Notifications**: Delivery records (v1: in-app only)
**Events**: Append-only audit log of all state changes

## Entity Relationships

Warehouses (1) ──< (N) Docks
Warehouses (1) ──< (N) Users
Clients (1) ──< (N) Appointments
Services (1) ──< (N) Appointments
Docks (1) ──< (N) Appointments
Appointments (1) ──< (0..1) Active Queue Ticket
Appointments (1) ──< (N) Notifications
All Entities (1) ──< (N) Events

### Key Constraints
**Dock Assignment**:
- Service dock type must match dock type
- No overlapping time slots on same dock
- Cannot change dock after check-in
**Queue Number**:
- Format: `QMMDD-NN` (e.g., `Q1129-03`)
- Unique per day, sequential within warehouse
- Generated atomically during check-in
**Appointment Reference**:
- Format: `APT-YYYY-NNNN` (e.g., `APT-2026-0247`)
- System-generated, globally unique
- Never reused

### Concurrency & Consistency
Transaction Boundaries
Multi-step operations execute within single database transactions:
1. **Check-in**: Update appointment status + create queue ticket + write event
2. **Start work**: Update appointment + update queue ticket + mark dock busy + write event
3. **Complete work**: Update appointment + close queue ticket + free dock + write event

### Optimistic Locking
State transitions use conditional updates:
sql
UPDATE appointments 
SET status = ? 
WHERE id = ? AND status = ?
If `rowcount = 0`, the state changed elsewhere; operation fails and user refreshes.

## Queue Number Generation

### Daily sequence generated within transaction:
prefix = f"Q{today.strftime('%m%d')}-"
count = db.execute("SELECT COUNT(*) FROM queue_tickets WHERE number LIKE ?", (prefix + "%",))
number = f"{prefix}{count + 1:02d}"
No explicit locking required due to transaction isolation.

## Security Model (v1 Scope)

### Input Validation
All user input validated server-side:
- Plate numbers normalized to uppercase, no spaces/hyphens
- Status values checked against enumeration
- Cross-entity references validated (dock belongs to warehouse)

### Authentication
The v1 build now uses account sign-in:
- Users sign in with username and password; the database stores only a Werkzeug password hash
- Flask session stores the user id; `current_user()` reloads the account on every request
- Suspended accounts are rejected and unauthenticated pages redirect to `/login`
- Role comes from `users.role`; there is no in-app role switch

Future hardening: Flask-Login, bcrypt and CSRF protection.

### Authorization
Three roles with distinct permissions. Roles come from `users.role`; navigation and routes are filtered by the signed-in user's role, and a disallowed route returns 403.

| Role       | Can Access |
| OPERATOR   | Dashboard, appointments and queue board; no reports, no user management |
| SUPERVISOR | Everything an operator can do, plus reports |
| ADMIN      | Everything above, plus user management and account control |

### Performance Requirements
| Metric             | Target       | Verification |
| Page load (p95)    | < 400ms      | Load testing with 1000 appointments |
| Concurrent users   | 50 operators | Concurrent POST requests |
| Queue call latency | < 10s        | Timestamp difference between call and notification |
| Appointment search | < 200ms      | Query with keyword + status filter |

## Deployment Architecture

### Development
┌────────────┐
│   Browser  │
└──────┬─────┘
       │ HTTP
┌──────▼─────────┐
│  Flask (dev)   │
│  port 5000     │
└──────┬─────────┘
       │
┌──────▼─────────┐
│  SQLite file   │
└────────────────┘


### Production
┌────────────┐
│   Browser  │
└──────┬─────┘
       │ HTTPS
┌──────▼─────────┐
│  Nginx/Gunicorn│
└──────┬─────────┘
       │
┌──────▼─────────┐
│  PostgreSQL    │
└────────────────┘
**Deployment Steps**:
1. Set `DATABASE_URL` environment variable
2. Run `db.py` to create schema and seed data
3. Launch Gunicorn with 4 worker processes
4. Configure Nginx reverse proxy with SSL

## Testing Strategy

### Unit Tests (Domain Layer)
Test business rules without database or framework:
- Slot conflict detection
- Queue number sequencing
- Status transition validation

### Integration Tests (Application Layer)
Test routes with in-memory SQLite:
- T-01 to T-11 acceptance scenarios
- Error handling and rollback
- Concurrent state changes

### Manual Tests (Presentation Layer)
Verify rendering across devices:
- Desktop browsers (Chrome, Firefox, Safari)
- Mobile browsers (iOS Safari, Android Chrome)
- Responsive layout at 320px, 768px, 1024px widths

## Extension Points (v1.1+)

### Notification Delivery
Replace in-app records with actual delivery:
- SMS via Twilio API
- Email via SendGrid API
- WebSocket for real-time updates

### ANPR Integration
Automatic check-in from license plate recognition:
- Camera at gate sends plate image
- OCR service returns normalized plate
- System matches against confirmed appointments
- Auto-generates queue ticket on match

### Multi-Warehouse
Current schema supports multiple warehouses; add:
- Warehouse selector in navigation
- Cross-warehouse transfer workflow
- Aggregated reporting across sites

### Predictive Wait Time
Replace queue position estimate with per-dock history:
- Track actual vs. scheduled duration
- Build per-service, per-dock average
- Display predicted completion time instead of position

### Diagram Sources
All diagrams generated with PlantUML for version control:
- `docs/diagrams/architecture.puml`: System layers
- `docs/diagrams/state_machines.puml`: Status flow diagrams
- `docs/diagrams/er_diagram.puml`: Database schema
- `docs/diagrams/deployment.puml`: Infrastructure views
