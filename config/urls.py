from django.contrib import admin
from django.urls import path
from movies.views import health, MovieList, MovieMethods, RatingList, MovieStats, index, frontend_file, MovieReport
from drf_spectacular.views import SpectacularJSONAPIView, SpectacularSwaggerView
from movies.auth_views import Register, Me, SessionLogin, SessionLogout

urlpatterns = [
    path("", index),
    path("app.js", frontend_file("app.js", "text/javascript; charset=utf-8")),
    path("style.css", frontend_file("style.css", "text/css; charset=utf-8")),
    path('admin/', admin.site.urls),
    path('health', health),
    path('api/movies', MovieList.as_view()),
    path("api/movies/stats", MovieStats.as_view()),
    path('api/movies/<str:movie_id>', MovieMethods.as_view()),
    path("openapi.json", SpectacularJSONAPIView.as_view(), name="schema"),
    path("docs", SpectacularSwaggerView.as_view(url_name="schema")),
    path("api/movies/<str:movie_id>/ratings", RatingList.as_view()),
    path("api/movies/<str:movie_id>", MovieMethods.as_view()),
    path("auth/register", Register.as_view()),
    path("auth/me", Me.as_view()),
    path("auth/session", SessionLogin.as_view()),
    path("auth/logout", SessionLogout.as_view()),
    path("api/movies/<str:movie_id>/report", MovieReport.as_view()),
]
