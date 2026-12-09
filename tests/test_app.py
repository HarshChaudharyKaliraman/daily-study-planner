from datetime import date, timedelta
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import app as planner_app


class DailyStudyPlannerTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_study.db")
        planner_app.app.config["DATABASE_PATH"] = self.db_path
        planner_app.app.config["TESTING"] = True

        # Seed a legacy 2-column SQLite table to verify safe migration
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, task TEXT NOT NULL)"
        )
        conn.execute("INSERT INTO tasks (id, task) VALUES (12, 'Complete Project')")
        conn.commit()
        conn.close()

        planner_app.init_db()
        self.client = planner_app.app.test_client()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_migration_preserves_existing_data(self):
        conn = planner_app.get_db_connection()
        row = conn.execute("SELECT * FROM tasks WHERE id = 12").fetchone()
        conn.close()
        self.assertIsNotNone(row)
        self.assertEqual(row["task"], "Complete Project")
        self.assertEqual(row["subject"], "General")
        self.assertEqual(row["priority"], "Medium")
        self.assertEqual(row["status"], "Pending")

    def test_web_crud_and_filters(self):
        today = date.today().isoformat()
        yesterday = (date.today() - timedelta(days=1)).isoformat()

        # Blank title rejected
        res_bad = self.client.post(
            "/add",
            data={"task": "   ", "subject": "DevOps"},
            follow_redirects=True,
        )
        self.assertIn(b"Study topic is required.", res_bad.data)

        # Add task
        res_add = self.client.post(
            "/add",
            data={
                "task": "Revise Docker Networking",
                "subject": "INT361 DevOps",
                "priority": "High",
                "due_date": yesterday,
            },
            follow_redirects=True,
        )
        self.assertEqual(res_add.status_code, 200)
        self.assertIn(b"Revise Docker Networking", res_add.data)
        self.assertIn(b"INT361 DevOps", res_add.data)
        self.assertIn(b"Overdue", res_add.data)

        conn = planner_app.get_db_connection()
        added = conn.execute(
            "SELECT * FROM tasks WHERE task = 'Revise Docker Networking'"
        ).fetchone()
        conn.close()
        task_id = added["id"]

        # Edit task
        res_edit = self.client.post(
            f"/edit/{task_id}",
            data={
                "task": "Revise Docker and Nginx",
                "subject": "Cloud",
                "priority": "Low",
                "due_date": today,
                "status": "Pending",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Revise Docker and Nginx", res_edit.data)
        self.assertIn(b"Today", res_edit.data)

        # Filter today & search
        res_today = self.client.get("/?filter=today")
        self.assertIn(b"Revise Docker and Nginx", res_today.data)
        self.assertNotIn(b"Complete Project", res_today.data)

        res_search = self.client.get("/?q=Cloud")
        self.assertIn(b"Revise Docker and Nginx", res_search.data)

        # Toggle completion
        res_toggle = self.client.post(f"/toggle/{task_id}", follow_redirects=True)
        self.assertIn(b"as completed", res_toggle.data)

        # Delete
        res_del = self.client.post(f"/delete/{task_id}", follow_redirects=True)
        self.assertIn(b"Removed", res_del.data)

    def test_postman_rest_api_endpoints(self):
        today = date.today().isoformat()

        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json()["service"], "daily-study-planner")

        create_res = self.client.post(
            "/api/tasks",
            json={
                "task": "Jenkins Pipeline Lab",
                "subject": "INT361 DevOps",
                "priority": "High",
                "due_date": today,
            },
        )
        self.assertEqual(create_res.status_code, 201)
        task_id = create_res.get_json()["task"]["id"]

        list_res = self.client.get("/api/tasks?filter=today")
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(list_res.get_json()["count"], 1)

        patch_res = self.client.patch(
            f"/api/tasks/{task_id}",
            json={"priority": "Medium"},
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.get_json()["task"]["priority"], "Medium")

        toggle_res = self.client.patch(f"/api/tasks/{task_id}/toggle")
        self.assertEqual(toggle_res.status_code, 200)
        self.assertEqual(toggle_res.get_json()["task"]["status"], "Completed")

        stats_res = self.client.get("/api/stats")
        self.assertEqual(stats_res.status_code, 200)
        stats = stats_res.get_json()
        self.assertEqual(stats["total"], 2)
        self.assertEqual(stats["completed"], 1)
        self.assertEqual(stats["today"], 1)

        del_res = self.client.delete(f"/api/tasks/{task_id}")
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(self.client.get(f"/api/tasks/{task_id}").status_code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
