import ipaddress
import logging
from datetime import timedelta

from django.conf import settings
from django.http import HttpResponseBadRequest
from django.utils import timezone

from django_blocklist.middleware import denial_template
from django_blocklist.models import BlockedIP, HttpMethod
from django_blocklist.utils import update_blocklist
from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError

logger = logging.getLogger(__name__)


def client_ip(request) -> str | None:
    # Dernière valeur de X-Forwarded-For, ajoutée par le routeur Scalingo : les
    # précédentes viennent du client. REMOTE_ADDR sans proxy. None si invalide.
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        candidate = forwarded.split(",")[-1]
    else:
        candidate = request.META.get("REMOTE_ADDR") or ""
    try:
        return str(ipaddress.ip_address(candidate.strip()))
    except ValueError:
        return None


class SearchEngineIndexingMiddleware:
    """Prevent search engines from indexing non-production environments."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not settings.ALLOW_SEARCH_ENGINE_INDEXING:
            response["X-Robots-Tag"] = "noindex, nofollow"
        return response


class BlocklistMiddleware2:
    """BlocklistMiddleware de django_blocklist, avec l'IP lue par client_ip :
    user_ip_from_request de la bibliothèque prend une valeur falsifiable."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Répond 400 aux IP de la blocklist, sauf méthode autorisée ; laisse
        # passer les fichiers statiques et les requêtes sans IP valide.
        if settings.DEBUG or request.path.startswith(
            f"/{settings.STATIC_URL.lstrip('/')}"
        ):
            return self.get_response(request)
        ip = client_ip(request)
        entry = None if ip is None else BlockedIP.objects.filter(ip=ip).first()
        method = getattr(HttpMethod, str(request.method), None)
        if entry is None or method is None or method in entry.allowed_methods:
            return self.get_response(request)
        logger.warning(f"{request.method} request blocked from {entry.ip}")
        entry.last_seen = timezone.now()
        entry.tally += 1
        entry.save()
        return HttpResponseBadRequest(
            denial_template().format(ip=entry.ip, cooldown=entry.cooldown)
        )


class ThrottleIPMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.redis_client: Redis = Redis.from_url(settings.REDIS_URL)

    def __call__(self, request):
        response = self.get_response(request)

        if settings.DEBUG:
            return response

        try:
            self.redis_client.ping()
        except RedisConnectionError:
            return response

        ip = client_ip(request)
        if ip is None:
            return response

        if response.status_code == 404:
            self.redis_client.setnx(ip, "0")
            num_fail = int(self.redis_client.incr(ip))
            self.redis_client.expire(
                ip, timedelta(seconds=settings.BLOCKLIST_EXPIRE_SECONDS)
            )

            if num_fail >= settings.BLOCKLIST_REQUEST_THRESHOLD:
                update_blocklist({ip})

        return response
