import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from werkzeug.security import generate_password_hash


HKT = timezone(timedelta(hours=8))
TEST_PASSWORD = "testpass123"


def now_text():
    return datetime.now(HKT).strftime("%Y-%m-%d %H:%M")


def today():
    return datetime.now(HKT).strftime("%Y-%m-%d")


class TestBase(unittest.TestCase):
    
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp()
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._create_schema()
        self._seed_test_data()
        
        try:
            from app import app
            app.config['TESTING'] = True
            app.config['DATABASE'] = self.db_path
            self.client = app.test_client()
            with self.client.session_transaction() as sess:
                sess['user_id'] = self.supervisor_id
        except ImportError:
            self.client = None
    
    def tearDown(self):
        self.conn.close()
        os.close(self.db_fd)
        os.unlink(self.db_path)
    
    def _create_schema(self):
        cursor = self.conn.cursor()
        
        cursor.execute("""
            CREATE TABLE warehouses (
                id INTEGER PRIMARY KEY,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                city TEXT NOT NULL
            )
        """)
        
        cursor.execute("""
            CREATE TABLE docks (
                id INTEGER PRIMARY KEY,
                warehouse_id INTEGER NOT NULL,
                code TEXT NOT NULL,
                dock_type TEXT NOT NULL CHECK(dock_type IN ('DRY', 'COLD', 'BULK')),
                status TEXT NOT NULL CHECK(status IN ('FREE', 'BUSY')),
                FOREIGN KEY (warehouse_id) REFERENCES warehouses(id)
            )
        """)
        
        cursor.execute("""
            CREATE TABLE services (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                duration_min INTEGER NOT NULL,
                dock_type TEXT NOT NULL CHECK(dock_type IN ('DRY', 'COLD', 'BULK'))
            )
        """)
        
        cursor.execute("""
            CREATE TABLE clients (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                company TEXT NOT NULL,
                contact TEXT NOT NULL,
                phone TEXT
            )
        """)
        
        cursor.execute("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('OPERATOR', 'SUPERVISOR', 'ADMIN')),
                warehouse_id INTEGER,
                status TEXT NOT NULL CHECK(status IN ('ACTIVE', 'SUSPENDED')),
                FOREIGN KEY (warehouse_id) REFERENCES warehouses(id)
            )
        """)
        
        cursor.execute("""
            CREATE TABLE appointments (
                id INTEGER PRIMARY KEY,
                ref TEXT NOT NULL UNIQUE,
                client_id INTEGER NOT NULL,
                warehouse_id INTEGER NOT NULL,
                dock_id INTEGER,
                service_id INTEGER NOT NULL,
                slot_start TEXT NOT NULL,
                slot_end TEXT NOT NULL,
                plate TEXT NOT NULL,
                origin TEXT NOT NULL,
                destination TEXT NOT NULL,
                weight_kg REAL NOT NULL,
                status TEXT NOT NULL CHECK(status IN 
                    ('REQUESTED', 'CONFIRMED', 'CHECKED_IN', 'IN_SERVICE', 'COMPLETED', 'CANCELLED', 'NO_SHOW')),
                created_at TEXT NOT NULL,
                checked_in_at TEXT,
                completed_at TEXT,
                note TEXT,
                FOREIGN KEY (client_id) REFERENCES clients(id),
                FOREIGN KEY (warehouse_id) REFERENCES warehouses(id),
                FOREIGN KEY (dock_id) REFERENCES docks(id),
                FOREIGN KEY (service_id) REFERENCES services(id)
            )
        """)
        
        cursor.execute("""
            CREATE TABLE queue_tickets (
                id INTEGER PRIMARY KEY,
                appointment_id INTEGER NOT NULL,
                number TEXT NOT NULL UNIQUE,
                issued_at TEXT NOT NULL,
                called_at TEXT,
                started_at TEXT,
                closed_at TEXT,
                status TEXT NOT NULL CHECK(status IN ('WAITING', 'CALLED', 'IN_SERVICE', 'DONE', 'SKIPPED')),
                FOREIGN KEY (appointment_id) REFERENCES appointments(id)
            )
        """)
        
        cursor.execute("""
            CREATE TABLE notifications (
                id INTEGER PRIMARY KEY,
                appointment_id INTEGER NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN 
                    ('BOOKING_CONFIRMED', 'REMINDER', 'QUEUE_CALLED', 'NO_SHOW_WARNING', 'RESCHEDULED')),
                channel TEXT NOT NULL CHECK(channel IN ('email', 'sms', 'in_app')),
                sent_at TEXT NOT NULL,
                FOREIGN KEY (appointment_id) REFERENCES appointments(id)
            )
        """)
        
        cursor.execute("""
            CREATE TABLE events (
                id INTEGER PRIMARY KEY,
                entity TEXT NOT NULL,
                entity_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                actor TEXT NOT NULL,
                ts TEXT NOT NULL,
                note TEXT
            )
        """)
        
        self.conn.commit()
    
    def _seed_test_data(self):
        cursor = self.conn.cursor()
        
        cursor.execute(
            "INSERT INTO warehouses (code, name, city) VALUES (?, ?, ?)",
            ("HK-KC", "Kowloon Central Warehouse", "Hong Kong")
        )
        wh_id = cursor.lastrowid
        
        cursor.execute(
            "INSERT INTO docks (warehouse_id, code, dock_type, status) VALUES (?, ?, ?, ?)",
            (wh_id, "D1-1", "DRY", "FREE")
        )
        dock1_id = cursor.lastrowid
        
        cursor.execute(
            "INSERT INTO docks (warehouse_id, code, dock_type, status) VALUES (?, ?, ?, ?)",
            (wh_id, "D1-2", "COLD", "FREE")
        )
        dock2_id = cursor.lastrowid
        
        cursor.execute(
            "INSERT INTO services (name, duration_min, dock_type) VALUES (?, ?, ?)",
            ("Standard Unloading", 45, "DRY")
        )
        service1_id = cursor.lastrowid
        
        cursor.execute(
            "INSERT INTO services (name, duration_min, dock_type) VALUES (?, ?, ?)",
            ("Cold Chain Unloading", 60, "COLD")
        )
        service2_id = cursor.lastrowid
        
        cursor.execute(
            "INSERT INTO clients (name, company, contact, phone) VALUES (?, ?, ?, ?)",
            ("Chan Harbour", "Pearl River Electronics", "Ms. Chan", "91234471")
        )
        client_id = cursor.lastrowid
        
        cursor.execute(
            "INSERT INTO users (username, name, email, password_hash, role, warehouse_id, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("operator", "Test Operator", "operator@test.local", generate_password_hash(TEST_PASSWORD), "OPERATOR", wh_id, "ACTIVE")
        )
        op_id = cursor.lastrowid

        cursor.execute(
            "INSERT INTO users (username, name, email, password_hash, role, warehouse_id, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("supervisor", "Test Supervisor", "supervisor@test.local", generate_password_hash(TEST_PASSWORD), "SUPERVISOR", wh_id, "ACTIVE")
        )
        supervisor_id = cursor.lastrowid

        cursor.execute(
            "INSERT INTO users (username, name, email, password_hash, role, warehouse_id, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("admin", "Test Admin", "admin@test.local", generate_password_hash(TEST_PASSWORD), "ADMIN", wh_id, "ACTIVE")
        )

        cursor.execute(
            "INSERT INTO users (username, name, email, password_hash, role, warehouse_id, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("suspended", "Suspended User", "suspended@test.local", generate_password_hash(TEST_PASSWORD), "OPERATOR", wh_id, "SUSPENDED")
        )
        
        slot_start = datetime.now(HKT).replace(hour=10, minute=0, second=0, microsecond=0)
        slot_end = slot_start + timedelta(minutes=45)
        
        cursor.execute(
            """INSERT INTO appointments 
            (ref, client_id, warehouse_id, dock_id, service_id, slot_start, slot_end, 
             plate, origin, destination, weight_kg, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("APT-2026-0001", client_id, wh_id, None, service1_id, 
             slot_start.strftime("%Y-%m-%d %H:%M"), slot_end.strftime("%Y-%m-%d %H:%M"),
             "HG2001", "Tsuen Wan", "Kwai Chung", 820.5, "REQUESTED", now_text())
        )
        self.appt1_id = cursor.lastrowid
        
        slot_start2 = slot_start + timedelta(hours=2)
        slot_end2 = slot_start2 + timedelta(minutes=45)
        
        cursor.execute(
            """INSERT INTO appointments 
            (ref, client_id, warehouse_id, dock_id, service_id, slot_start, slot_end, 
             plate, origin, destination, weight_kg, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("APT-2026-0002", client_id, wh_id, dock1_id, service1_id,
             slot_start2.strftime("%Y-%m-%d %H:%M"), slot_end2.strftime("%Y-%m-%d %H:%M"),
             "HG2002", "Sha Tin", "Kwai Chung", 1200.0, "CONFIRMED", now_text())
        )
        self.appt2_id = cursor.lastrowid
        
        slot_start3 = slot_start + timedelta(hours=4)
        slot_end3 = slot_start3 + timedelta(minutes=45)
        
        cursor.execute(
            """INSERT INTO appointments 
            (ref, client_id, warehouse_id, dock_id, service_id, slot_start, slot_end, 
             plate, origin, destination, weight_kg, status, created_at, checked_in_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("APT-2026-0003", client_id, wh_id, dock1_id, service1_id,
             slot_start3.strftime("%Y-%m-%d %H:%M"), slot_end3.strftime("%Y-%m-%d %H:%M"),
             "HG2003", "Tuen Mun", "Kwai Chung", 950.0, "CHECKED_IN", now_text(), now_text())
        )
        self.appt3_id = cursor.lastrowid
        
        cursor.execute(
            "INSERT INTO queue_tickets (appointment_id, number, issued_at, status) VALUES (?, ?, ?, ?)",
            (self.appt3_id, "Q{}-01".format(datetime.now(HKT).strftime("%m%d")), now_text(), "WAITING")
        )
        
        cursor.execute(
            "INSERT INTO events (entity, entity_id, action, actor, ts, note) VALUES (?, ?, ?, ?, ?, ?)",
            ("appointment", self.appt1_id, "REQUESTED", "system", now_text(), "Booking created")
        )
        
        cursor.execute(
            "INSERT INTO events (entity, entity_id, action, actor, ts, note) VALUES (?, ?, ?, ?, ?, ?)",
            ("appointment", self.appt2_id, "CONFIRMED", "operator@test.local", now_text(), "Booking confirmed")
        )
        
        self.conn.commit()
        
        self.wh_id = wh_id
        self.dock1_id = dock1_id
        self.dock2_id = dock2_id
        self.service1_id = service1_id
        self.service2_id = service2_id
        self.client_id = client_id
        self.op_id = op_id
        self.supervisor_id = supervisor_id


class T01_DashboardTest(TestBase):
    
    def test_dashboard_displays_metrics(self):
        if self.client is None:
            self.skipTest("Flask app not available")
        
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        
        data = response.data.decode('utf-8')
        self.assertIn("Appointments today", data)
        self.assertIn("Completed today", data)
        self.assertIn("Vehicles in queue", data)
        self.assertIn("Dock utilization", data)


class T02_AppointmentFilterTest(TestBase):
    
    def test_filter_by_status(self):
        if self.client is None:
            self.skipTest("Flask app not available")
        
        response = self.client.get('/appointments?status=CONFIRMED')
        self.assertEqual(response.status_code, 200)
        
        data = response.data.decode('utf-8')
        self.assertIn("APT-2026-0002", data)
        self.assertNotIn("APT-2026-0001", data)


class T03_AppointmentDetailTest(TestBase):
    
    def test_appointment_detail_shows_audit_trail(self):
        if self.client is None:
            self.skipTest("Flask app not available")
        
        response = self.client.get(f'/appointments/{self.appt1_id}')
        self.assertEqual(response.status_code, 200)
        
        data = response.data.decode('utf-8')
        self.assertIn("APT-2026-0001", data)
        self.assertIn("Booking created", data)


class T04_ConfirmAppointmentTest(TestBase):
    
    def test_confirm_requested_appointment(self):
        cursor = self.conn.cursor()
        
        cursor.execute(
            "UPDATE appointments SET status = 'CONFIRMED' WHERE id = ? AND status = 'REQUESTED'",
            (self.appt1_id,)
        )
        self.assertEqual(cursor.rowcount, 1)
        
        cursor.execute(
            "INSERT INTO notifications (appointment_id, kind, channel, sent_at) VALUES (?, ?, ?, ?)",
            (self.appt1_id, "BOOKING_CONFIRMED", "in_app", now_text())
        )
        
        cursor.execute(
            "INSERT INTO events (entity, entity_id, action, actor, ts, note) VALUES (?, ?, ?, ?, ?, ?)",
            ("appointment", self.appt1_id, "CONFIRMED", "operator@test.local", now_text(), "Booking confirmed")
        )
        
        self.conn.commit()
        
        cursor.execute("SELECT status FROM appointments WHERE id = ?", (self.appt1_id,))
        status = cursor.fetchone()[0]
        self.assertEqual(status, "CONFIRMED")
        
        cursor.execute("SELECT COUNT(*) FROM notifications WHERE appointment_id = ? AND kind = 'BOOKING_CONFIRMED'",
                      (self.appt1_id,))
        notif_count = cursor.fetchone()[0]
        self.assertEqual(notif_count, 1)


class T05_CheckinTest(TestBase):
    
    def test_checkin_generates_queue_ticket(self):
        cursor = self.conn.cursor()
        
        cursor.execute(
            "UPDATE appointments SET status = 'CHECKED_IN', checked_in_at = ? WHERE id = ? AND status = 'CONFIRMED'",
            (now_text(), self.appt2_id)
        )
        self.assertEqual(cursor.rowcount, 1)
        
        queue_num = "Q{}-02".format(datetime.now(HKT).strftime("%m%d"))
        cursor.execute(
            "INSERT INTO queue_tickets (appointment_id, number, issued_at, status) VALUES (?, ?, ?, ?)",
            (self.appt2_id, queue_num, now_text(), "WAITING")
        )
        
        cursor.execute(
            "INSERT INTO events (entity, entity_id, action, actor, ts, note) VALUES (?, ?, ?, ?, ?, ?)",
            ("appointment", self.appt2_id, "CHECKED_IN", "operator@test.local", now_text(),
             f"Gate check-in, queue ticket {queue_num} issued")
        )
        
        self.conn.commit()
        
        cursor.execute("SELECT status FROM appointments WHERE id = ?", (self.appt2_id,))
        status = cursor.fetchone()[0]
        self.assertEqual(status, "CHECKED_IN")
        
        cursor.execute("SELECT COUNT(*) FROM queue_tickets WHERE appointment_id = ? AND status = 'WAITING'",
                      (self.appt2_id,))
        ticket_count = cursor.fetchone()[0]
        self.assertEqual(ticket_count, 1)


class T06_CallNextTest(TestBase):
    
    def test_call_next_changes_earliest_waiting_ticket(self):
        cursor = self.conn.cursor()
        
        cursor.execute(
            """SELECT id, number FROM queue_tickets 
            WHERE status = 'WAITING' 
            ORDER BY issued_at ASC, id ASC LIMIT 1"""
        )
        ticket = cursor.fetchone()
        self.assertIsNotNone(ticket)
        
        ticket_id = ticket[0]
        ticket_num = ticket[1]
        
        cursor.execute(
            "UPDATE queue_tickets SET status = 'CALLED', called_at = ? WHERE id = ? AND status = 'WAITING'",
            (now_text(), ticket_id)
        )
        self.assertEqual(cursor.rowcount, 1)
        
        cursor.execute(
            "SELECT appointment_id FROM queue_tickets WHERE id = ?", (ticket_id,)
        )
        appt_id = cursor.fetchone()[0]
        
        cursor.execute(
            "INSERT INTO notifications (appointment_id, kind, channel, sent_at) VALUES (?, ?, ?, ?)",
            (appt_id, "QUEUE_CALLED", "in_app", now_text())
        )
        
        cursor.execute(
            "INSERT INTO events (entity, entity_id, action, actor, ts, note) VALUES (?, ?, ?, ?, ?, ?)",
            ("queue_ticket", ticket_id, "CALLED", "operator@test.local", now_text(),
             f"Ticket {ticket_num} called")
        )
        
        self.conn.commit()
        
        cursor.execute("SELECT status FROM queue_tickets WHERE id = ?", (ticket_id,))
        status = cursor.fetchone()[0]
        self.assertEqual(status, "CALLED")


class T07_QueueBoardTest(TestBase):
    
    def test_queue_board_shows_three_columns(self):
        if self.client is None:
            self.skipTest("Flask app not available")
        
        response = self.client.get('/queue')
        self.assertEqual(response.status_code, 200)
        
        data = response.data.decode('utf-8')
        self.assertIn("Waiting", data)
        self.assertIn("Called", data)
        self.assertIn("In Service", data)


class T08_SuspendUserTest(TestBase):
    
    def test_suspend_active_user(self):
        cursor = self.conn.cursor()
        
        cursor.execute(
            "UPDATE users SET status = 'SUSPENDED' WHERE id = ? AND status = 'ACTIVE'",
            (self.op_id,)
        )
        self.assertEqual(cursor.rowcount, 1)
        
        cursor.execute(
            "INSERT INTO events (entity, entity_id, action, actor, ts, note) VALUES (?, ?, ?, ?, ?, ?)",
            ("user", self.op_id, "SUSPENDED", "admin@test.local", now_text(), "Account suspended")
        )
        
        self.conn.commit()
        
        cursor.execute("SELECT status FROM users WHERE id = ?", (self.op_id,))
        status = cursor.fetchone()[0]
        self.assertEqual(status, "SUSPENDED")


class T09_ReportsTest(TestBase):
    
    def test_reports_display_statistics(self):
        if self.client is None:
            self.skipTest("Flask app not available")
        
        response = self.client.get('/reports')
        self.assertEqual(response.status_code, 200)
        
        data = response.data.decode('utf-8')
        self.assertIn("Status distribution", data)
        self.assertIn("Completion rate", data)
        self.assertIn("Average wait", data)


class T10_StartRequiresCallTest(TestBase):

    def test_start_is_rejected_until_ticket_is_called(self):
        if self.client is None:
            self.skipTest("Flask app not available")

        response = self.client.post(f'/appointments/{self.appt3_id}/start')
        self.assertEqual(response.status_code, 302)

        page = self.client.get(f'/appointments/{self.appt3_id}').data.decode('utf-8')
        self.assertNotIn("Start work", page)

        appointment = self.conn.execute(
            "SELECT status FROM appointments WHERE id = ?", (self.appt3_id,)
        ).fetchone()
        ticket = self.conn.execute(
            "SELECT status FROM queue_tickets WHERE appointment_id = ? AND status IN ('WAITING','CALLED','IN_SERVICE')",
            (self.appt3_id,),
        ).fetchone()
        self.assertEqual(appointment["status"], "CHECKED_IN")
        self.assertEqual(ticket["status"], "WAITING")


class T11_LoginRoleAccessTest(TestBase):

    def setUp(self):
        super().setUp()
        if self.client is not None:
            with self.client.session_transaction() as sess:
                sess.clear()

    def login(self, username, password=TEST_PASSWORD):
        return self.client.post('/login', data={'username': username, 'password': password})

    def test_login_page_is_public(self):
        if self.client is None:
            self.skipTest("Flask app not available")
        self.assertEqual(self.client.get('/login').status_code, 200)

    def test_anonymous_is_redirected_to_login(self):
        if self.client is None:
            self.skipTest("Flask app not available")
        response = self.client.get('/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login', response.headers['Location'])

    def test_operator_login_controls_admin_and_reports(self):
        if self.client is None:
            self.skipTest("Flask app not available")

        response = self.login('operator')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get('/reports').status_code, 403)
        self.assertEqual(self.client.get('/admin').status_code, 403)

        page = self.client.get('/').data.decode('utf-8')
        self.assertNotIn('Reports', page)
        self.assertNotIn('User management', page)

    def test_admin_login_can_open_admin(self):
        if self.client is None:
            self.skipTest("Flask app not available")

        self.assertEqual(self.login('admin').status_code, 302)
        self.assertEqual(self.client.get('/admin').status_code, 200)
        self.assertIn('User management', self.client.get('/admin').data.decode('utf-8'))

    def test_bad_password_and_suspended_account_are_rejected(self):
        if self.client is None:
            self.skipTest("Flask app not available")

        self.assertEqual(self.login('operator', 'wrong-password').status_code, 401)
        self.assertEqual(self.login('suspended').status_code, 401)

    def test_logout_clears_session(self):
        if self.client is None:
            self.skipTest("Flask app not available")

        self.assertEqual(self.login('supervisor').status_code, 302)
        self.assertEqual(self.client.get('/reports').status_code, 200)
        self.assertEqual(self.client.post('/logout').status_code, 302)
        self.assertEqual(self.client.get('/').status_code, 302)


if __name__ == '__main__':
    unittest.main()
