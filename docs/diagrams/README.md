# Diagrams

This directory contains PlantUML source files for system architecture, database schema, and workflow diagrams.

## Files

**state_machines.puml** - Status flow diagrams for appointments, queue tickets, and docks (3 diagrams)

**er_diagram.puml** - Database entity-relationship diagram with all tables and relationships (1 diagram)

**use_cases.puml** - Actor-use case diagram showing system functions by role (1 diagram)

**architecture.puml** - System architecture layers and deployment view (3 diagrams)

**workflows.puml** - Process flows for appointment lifecycle, queue operations, dock assignment (3 diagrams)

## Rendering Diagrams

### Online viewer

Visit http://www.plantuml.com/plantuml/uml/ and paste file contents.

### VS Code extension

1. Install PlantUML extension by jebbs
2. Open `.puml` file
3. Press `Alt+D` to preview

### Command line

Install PlantUML and Graphviz:

```bash
brew install plantuml graphviz

sudo apt-get install plantuml graphviz

choco install plantuml graphviz
```

Render diagrams:

```bash
plantuml -tpng *.puml                # all five sources
plantuml -tpng state_machines.puml   # a single file
```

Output files are created in the same directory (`.png`).

### IntelliJ IDEA / PyCharm

1. Install PlantUML Integration plugin
2. Right-click `.puml` file
3. Select "Show PlantUML Diagram"

## Diagram Contents

### State Machines

**Appointment Status Flow**: Transitions between REQUESTED, CONFIRMED, CHECKED_IN, IN_SERVICE, COMPLETED, CANCELLED, NO_SHOW. Terminal states highlighted with notes explaining state meanings.

**Queue Ticket Status Flow**: Transitions between WAITING, CALLED, IN_SERVICE, DONE, SKIPPED. Linked to appointment lifecycle.

**Dock Status Flow**: Simple two-state machine (FREE ⇄ BUSY). Triggers tied to appointment state.

### ER Diagram

Shows all 9 database tables: warehouses (physical locations), docks (loading bays with type and status), services (work types with duration), clients (customers), users (operators and administrators), appointments (core booking entity linking all others), queue_tickets (daily queue numbers), notifications (delivery records), events (append-only audit log).

Relationships: one-to-many between warehouses and docks, one-to-many between clients and appointments, one-to-zero-or-one between appointments and active queue ticket, one-to-many from appointments to notifications and events.

### Use Cases

Three actors: Logistics Client (create appointment, view own appointments, check queue status), Warehouse Operator (confirm/cancel bookings, check in vehicles, manage queue, assign docks), System Admin (manage users, view reports, audit trail).

Use cases grouped by functional area: Appointment Management, Gate Operations, Queue Management, Reporting, Administration.

### Architecture

**System Architecture**: Four layers (Presentation/Jinja2, Application/Flask, Domain/pure functions, Data/SQL). Dependency flow from browser through layers to database. Notes on framework-agnostic domain layer.

**Deployment View (Production)**: Client browser → Nginx (SSL) → Gunicorn (4 workers) → PostgreSQL. Shows reverse proxy, WSGI server, and database backup service.

**Check-in Sequence**: Detailed interaction between operator, Flask route, domain logic, and database. Shows transaction boundaries and validation steps.

### Workflows

**Appointment Lifecycle**: Complete flow from creation to completion or cancellation. Decision points for confirmation, arrival, dock assignment. Notification triggers highlighted.

**Queue Operations**: Three phases (gate check-in, queue management, dock operations). Shows parallel paths (call next vs skip). Status transitions at each step.

**Dock Assignment**: Validation sequence for dock assignment. Type matching, warehouse validation, slot conflict detection. Error paths for each validation failure.

## Embedding in Documentation

To include rendered images in Markdown:

1. Render diagrams to PNG (`plantuml -tpng *.puml`)
2. Commit image files to repository
3. Reference in Markdown:

```markdown
## System Architecture
![System Layers](diagrams/architecture_system.png)

## Database Schema
![ER Diagram](diagrams/er_diagram.png)
```

## Updating Diagrams

When updating:
1. Edit `.puml` source file
2. Render to verify syntax
3. Regenerate output images if embedded elsewhere
4. Commit both source and rendered versions

## Style Guidelines

All diagrams use plain theme for clean output, black borders on white background. Consistent color coding: terminal states (light gray), components (light yellow), packages (light gray). Notes for important clarifications. Left-to-right or top-to-bottom flow.

## Common PlantUML Syntax

### State diagram
```
[*] --> StateA
StateA --> StateB : transition
StateB --> [*]
```

### ER diagram
```
entity "table_name" {
  * id : INTEGER <<PK>>
  --
  * field : TYPE <<FK>>
}
```

### Use case
```
actor User
usecase "Action" as UC1
User --> UC1
```

### Activity diagram
```
start
:Action;
if (condition?) then (yes)
  :True path;
else (no)
  :False path;
endif
stop
```

### Sequence diagram
```
Actor -> System : request
activate System
System -> Database : query
Database --> System : result
System --> Actor : response
deactivate System
```

## Resources

- PlantUML Official: https://plantuml.com/
- Language Reference: https://plantuml.com/guide
- Real World Examples: https://real-world-plantuml.com/
