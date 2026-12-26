"""Run with:  python test_app.py -v   (uses a temporary database)"""
import os
import tempfile
import unittest

import app as system


class ComplaintTests(unittest.TestCase):
    def setUp(self):
        handle, self.path = tempfile.mkstemp()
        os.close(handle)
        system.app.config.update(DATABASE=self.path, TESTING=True)
        with system.app.app_context():
            system.init_db()
        self.client = system.app.test_client()

    def tearDown(self):
        os.remove(self.path)

    def post(self, url, **data):
        self.client.get("/")
        with self.client.session_transaction() as s:
            data["token"] = s.setdefault("token", "test-token")
        return self.client.post(url, data=data, follow_redirects=True)

    def login(self, who):
        with self.client.session_transaction() as s:
            s.clear()
        password = "admin123" if who == "admin" else "student123"
        return self.post("/login", login_id=who, password=password)

    def rows(self, sql):
        with system.app.app_context():
            return [tuple(r) for r in system.get_db().execute(sql)]

    def submit(self, description="Fan not working"):
        return self.post("/complaints/new", category_id="4",
                         location="Room 12", description=description)

    def test_tc1_submit_complaint(self):
        self.login("student1")
        self.submit()
        self.assertEqual(self.rows("SELECT status FROM complaints"),
                         [("Pending",)])

    def test_tc2_empty_description_is_refused(self):
        self.login("student1")
        page = self.submit(description="   ")
        self.assertIn(b"Please fill in every field", page.data)
        self.assertEqual(self.rows("SELECT * FROM complaints"), [])

    def test_tc3_admin_updates_status(self):
        self.login("student1")
        self.submit()
        self.login("admin")
        self.post("/admin/complaints/1", status="In Progress",
                  remark="Technician assigned")
        self.assertEqual(len(self.rows("SELECT * FROM status_history")), 2)
        page = self.login("student1")
        self.assertIn(b"In Progress", page.data)
        self.assertIn(b"Technician assigned", page.data)

    def test_tc4_student_cannot_open_admin(self):
        self.login("student1")
        for url in ["/admin", "/admin/summary", "/admin/complaints/1"]:
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_tc5_summary_matches_records(self):
        self.login("student1")
        self.submit()
        self.submit("Light broken")
        self.login("admin")
        page = self.client.get("/admin/summary").data
        self.assertIn(b"Summary: 2 complaints", page)
        self.assertIn(b"<td>Pending</td><td>2</td>", page)
        self.assertIn(b"<td>Electricity</td><td>2</td>", page)


if __name__ == "__main__":
    unittest.main()
