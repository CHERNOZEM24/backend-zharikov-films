from django.http import JsonResponse
from .serializers import MovieSerializer, ListQuerySerializer, RatingSerializer
from rest_framework.views import APIView
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema
from .models import Movie, Rating
from django.db import transaction
from django.db.models import Avg, Count, F
from django.conf import settings
from django.http import FileResponse
from django.views.decorators.csrf import ensure_csrf_cookie
import json
import os
import urllib.error
import urllib.request
import redis

REPORTS_URL = os.environ.get("REPORTS_URL", "http://reports:8001")

REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")
STATS_CACHE_KEY = "cache:movies:stats"
EVENTS_CHANNEL = "movies_events"

@ensure_csrf_cookie
def index(request):
    response = FileResponse(
        open(settings.BASE_DIR / "frontend" / "index.html", "rb"),
        content_type="text/html; charset=utf-8",
    )
    response["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'"
    )
    return response


def frontend_file(name, content_type):
    def view(request):
        return FileResponse(
            open(settings.BASE_DIR / "frontend" / name, "rb"),
            content_type=content_type,
        )
    return view

def health(request):
    return JsonResponse({"status": "ok"})

class MovieList(APIView):
    @extend_schema(parameters=[ListQuerySerializer], responses=MovieSerializer(many=True))
    def get(self, request):
        query = ListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        q = query.validated_data

        items = Movie.objects.order_by("id")
        if "genre" in q:
            items = items.filter(genre__iexact=q["genre"])
        if "year" in q:
            items = items.filter(year=q["year"])
        if "q" in q:
            items = items.filter(title__icontains=q["q"])

        start = q["offset"]
        return Response(MovieSerializer(items[start : start + q["limit"]], many=True).data)

    @extend_schema(request=MovieSerializer, responses={201: MovieSerializer})
    def post(self, request):
        serializer = MovieSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        movie = Movie.objects.create(owner=request.user, **serializer.validated_data)      
        invalidate_cache()
        publish_event("movie.created", {
            "id": movie.id,
            "title": movie.title,
            "genre": movie.genre,
            "year": movie.year,
        })
        return Response(MovieSerializer(movie).data, status=201)

def find_movie(movie_id):
    try:
        return Movie.objects.filter(pk=int(movie_id)).first()
    except (ValueError, OverflowError):
        return None

def not_found():
    return Response({"error": "Фильм не найден", "field": "id"}, status=404)\

class MovieMethods(APIView):
    @extend_schema(responses=MovieSerializer)
    def get(self, request, movie_id):
        movie = find_movie(movie_id)
        if movie is None:
            return not_found()
        return Response(MovieSerializer(movie).data)

    @extend_schema(request=MovieSerializer, responses=MovieSerializer)
    def patch(self, request, movie_id):
        movie = find_movie(movie_id)
        if movie is None:
            return not_found()
        self.check_object_permissions(request, movie)
        serializer = MovieSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(movie, field, value)
        movie.save()
        invalidate_cache()
        publish_event("movie.created", {
            "id": movie.id,
            "title": movie.title,
            "genre": movie.genre,
            "year": movie.year,
        })

    @extend_schema(responses={204: None})
    def delete(self, request, movie_id):
        movie = find_movie(movie_id)
        if movie is None:
            return not_found()
        self.check_object_permissions(request, movie)
        movie.delete()
        invalidate_cache()
        publish_event("movie.deleted", {"id": int(movie_id)})

class RatingList(APIView):
    def get(self, request, movie_id):
        movie = find_movie(movie_id)
        if movie is None:
            return not_found()
        ratings = movie.ratings.order_by("id")
        return Response(RatingSerializer(ratings, many=True).data)

    def post(self, request, movie_id):
        movie = find_movie(movie_id)
        if movie is None:
            return not_found()
        serializer = RatingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        with transaction.atomic():
            Movie.objects.select_for_update().get(pk=movie.pk)
            if Rating.objects.filter(movie=movie, viewer=data["viewer"]).exists():
                return Response(
                    {"error": "Этот зритель уже оценил фильм", "field": "viewer"},
                    status=409,
                )
            rating = Rating.objects.create(movie=movie, **data)

        invalidate_cache()
        publish_event("rating.created", {"movie_id": movie.id, "viewer": rating.viewer, "score": rating.score})

class MovieStats(APIView):
    @extend_schema(responses={200: dict})
    def get(self, request):
        r = get_redis()
        if r:
            try:
                cached = r.get(STATS_CACHE_KEY)
                if cached is not None:
                    return Response(json.loads(cached), headers={"X-Cache": "HIT"})
            except Exception:
                pass

        rows = (
            Movie.objects
            .annotate(avg_score=Avg("ratings__score"), ratings_count=Count("ratings"))
            .order_by(F("avg_score").desc(nulls_last=True), "id")
            .values("id", "title", "avg_score", "ratings_count")[:100]
        )
        data = [
            {
                "id": r_item["id"],
                "title": r_item["title"],
                "avg_score": round(r_item["avg_score"], 2) if r_item["avg_score"] is not None else None,
                "ratings_count": r_item["ratings_count"],
            }
            for r_item in rows
        ]

        if r:
            try:
                r.setex(STATS_CACHE_KEY, 60, json.dumps(data, ensure_ascii=False))
            except Exception:
                pass

        return Response(data, headers={"X-Cache": "MISS"})


class MovieReport(APIView):
    def get(self, request, movie_id):
        movie = find_movie(movie_id)
        if movie is None:
            return not_found()
        scores = list(movie.ratings.values_list("score", flat=True))
        req = urllib.request.Request(
            REPORTS_URL + "/summary",
            data=json.dumps({"scores": scores}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=2) as resp:
                summary = json.loads(resp.read())
        except (urllib.error.URLError, OSError):
            return Response({"error": "Сервис отчётов недоступен", "field": None}, status=503)
        return Response({"movie_id": movie.id, "title": movie.title, **summary})
    
def get_redis():
    try:
        return redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=1)
    except Exception:
        return None


def invalidate_cache():
    r = get_redis()
    if r:
        try:
            r.delete(STATS_CACHE_KEY)
        except Exception:
            pass


def publish_event(event_type, payload):
    r = get_redis()
    if r:
        try:
            message = json.dumps({"event": event_type, **payload})
            r.rpush(EVENTS_CHANNEL, message)
        except Exception:
            pass
