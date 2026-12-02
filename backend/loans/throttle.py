"""Very small per-IP rate limiter using Django's cache."""
from django.conf import settings
from django.core.cache import cache


def client_ip(request):
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    return forwarded.split(',')[0].strip() if forwarded else request.META.get('REMOTE_ADDR', '')


def allowed(request, scope):
    """Count this request; return False once the limit for `scope` is used up."""
    limit, window = settings.RATE_LIMITS[scope]
    key = f'rl:{scope}:{client_ip(request)}'
    cache.add(key, 0, window)
    try:
        count = cache.incr(key)
    except ValueError:      # key expired between add and incr
        cache.set(key, 1, window)
        count = 1
    return count <= limit
