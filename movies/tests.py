from django.test import TestCase
from rest_framework.test import APIClient


class MovieAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user_data = {"username": "testuser", "password": "StrongPassword123!"}
        self.client.post("/auth/register", self.user_data, format="json")

    def test_create_movie_authorized(self):
        self.client.force_authenticate(user=None)
        self.client.credentials()  
        import base64
        token = base64.b64encode(
            f"{self.user_data['username']}:{self.user_data['password']}".encode()
        ).decode()
        self.client.credentials(HTTP_AUTHORIZATION=f"Basic {token}")

        payload = {"title": "Матрица", "year": 1999, "genre": "фантастика"}
        response = self.client.post("/api/movies", payload, format="json")
        if response.status_code == 301:
            response = self.client.post("/api/movies/", payload, format="json")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["title"], "Матрица")

    def test_movie_not_found_404(self):
        response = self.client.get("/api/movies/999999")
        if response.status_code == 301:
            response = self.client.get("/api/movies/999999/")

        self.assertEqual(response.status_code, 404)

    def test_create_movie_unauthorized_401(self):
        payload = {"title": "Без токена", "year": 2020, "genre": "драма"}
        response = self.client.post("/api/movies", payload, format="json")
        if response.status_code == 301:
            response = self.client.post("/api/movies/", payload, format="json")

        self.assertEqual(response.status_code, 401)
