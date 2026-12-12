"""
Automated unit and integration test suite for Smart Traffic Prediction System Backend.
"""

import sys
import unittest
from pathlib import Path
from datetime import datetime

# Setup paths
BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(PROJECT_DIR / "data_collection"))

from fastapi.testclient import TestClient
from main import app, MODELS, FEATURES, ROUTES
from config import settings
from database import db
from auth import (
    hash_password,
    verify_password,
    create_access_token,
    decode_token
)


class TestBackendSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.test_email = f"test_{int(datetime.now().timestamp())}@example.com"
        cls.test_password = "Password123!"
        cls.access_token = None

    def test_01_health_check(self):
        """Test GET /health endpoint."""
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["application"], "SMART TRAFFIC PREDICTION")
        self.assertIn(data["database"], ["connected", "degraded"])
        self.assertEqual(len(data["loaded_models"]), 3)

    def test_02_routes_endpoint(self):
        """Test GET /routes endpoint."""
        response = self.client.get("/routes")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total_routes"], len(ROUTES))
        self.assertEqual(len(data["routes"]), 6)

    def test_03_auth_registration(self):
        """Test POST /auth/register endpoint."""
        payload = {
            "email": self.test_email,
            "password": self.test_password
        }
        response = self.client.post("/auth/register", json=payload)
        if db is not None:
            self.assertEqual(response.status_code, 201)
            data = response.json()
            self.assertEqual(data["email"], self.test_email)
            self.assertTrue(data["is_active"])
        else:
            self.assertEqual(response.status_code, 533) # Service unavailable if DB down

    def test_04_auth_login(self):
        """Test POST /auth/login endpoint."""
        if db is None:
            self.skipTest("Database not connected")
        payload = {
            "email": self.test_email,
            "password": self.test_password
        }
        response = self.client.post("/auth/login", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("access_token", data)
        self.assertEqual(data["token_type"], "bearer")
        TestBackendSuite.access_token = data["access_token"]

    def test_05_auth_me(self):
        """Test GET /auth/me endpoint with Bearer token."""
        if not TestBackendSuite.access_token:
            self.skipTest("No access token available")
        headers = {"Authorization": f"Bearer {TestBackendSuite.access_token}"}
        response = self.client.get("/auth/me", headers=headers)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["email"], self.test_email)

    def test_06_predict_route(self):
        """Test GET /predict/{route_name} endpoint for all 3 horizons."""
        if not TestBackendSuite.access_token:
            self.skipTest("No access token available")
        headers = {"Authorization": f"Bearer {TestBackendSuite.access_token}"}
        route_name = "Pune-Hinjewadi"
        response = self.client.get(f"/predict/{route_name}", headers=headers)
        if response.status_code == 200:
            data = response.json()
            self.assertEqual(data["route"], route_name)
            self.assertIn("15_minute", data["predicted_traffic_delay_min"])
            self.assertIn("30_minute", data["predicted_traffic_delay_min"])
            self.assertIn("60_minute", data["predicted_traffic_delay_min"])
        else:
            # 404 if no observation in DB yet
            self.assertIn(response.status_code, [200, 404])

    def test_07_predict_live(self):
        """Test POST /predict-live endpoint."""
        if not TestBackendSuite.access_token:
            self.skipTest("No access token available")
        headers = {"Authorization": f"Bearer {TestBackendSuite.access_token}"}
        payload = {
            "origin": "Pune, Maharashtra, India",
            "destination": "Hinjawadi Phase 1, Pune, Maharashtra, India",
            "vehicle_type": "car"
        }
        response = self.client.post("/predict-live", json=payload, headers=headers)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["origin"], payload["origin"])
        self.assertGreaterEqual(data["total_alternatives"], 1)
        self.assertIn("weather", data)

    def test_08_analytics(self):
        """Test POST /analytics/summary endpoint."""
        if not TestBackendSuite.access_token:
            self.skipTest("No access token available")
        headers = {"Authorization": f"Bearer {TestBackendSuite.access_token}"}
        payload = {
            "start_date": "2026-01-01T00:00:00",
            "end_date": "2026-12-31T23:59:59",
            "granularity": "hourly"
        }
        response = self.client.post("/analytics/summary", json=payload, headers=headers)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("summary", data)

    def test_09_alerts(self):
        """Test GET and POST /alerts/rules endpoints."""
        if not TestBackendSuite.access_token:
            self.skipTest("No access token available")
        headers = {"Authorization": f"Bearer {TestBackendSuite.access_token}"}

        # Get rules
        response = self.client.get("/alerts/rules", headers=headers)
        self.assertEqual(response.status_code, 200)

        # Create rule
        rule_payload = {
            "name": "Test High Delay Alert",
            "route": "Pune-Hinjewadi",
            "condition": "delay_exceeds",
            "threshold": 15.0,
            "notification_channels": ["email"]
        }
        create_res = self.client.post("/alerts/rules", json=rule_payload, headers=headers)
        self.assertEqual(create_res.status_code, 200)
        rule_data = create_res.json()
        self.assertIn("rule", rule_data)
        rule_id = rule_data["rule"]["_id"]

        # Delete rule
        del_res = self.client.delete(f"/alerts/rules/{rule_id}", headers=headers)
        self.assertEqual(del_res.status_code, 200)

    def test_10_landmarks_and_recommendations(self):
        """Test /landmarks and /recommendations/route endpoints."""
        if not TestBackendSuite.access_token:
            self.skipTest("No access token available")
        headers = {"Authorization": f"Bearer {TestBackendSuite.access_token}"}

        # Landmarks GET
        res1 = self.client.get("/landmarks/Pune-Hinjewadi")
        self.assertEqual(res1.status_code, 200)

        # Recommendation POST
        rec_payload = {
            "origin": "Pune, Maharashtra, India",
            "destination": "Hinjawadi Phase 1, Pune, Maharashtra, India",
            "preferences": {"prefer_fastest": True}
        }
        res2 = self.client.post("/recommendations/route", json=rec_payload, headers=headers)
        self.assertEqual(res2.status_code, 200)


if __name__ == "__main__":
    unittest.main()