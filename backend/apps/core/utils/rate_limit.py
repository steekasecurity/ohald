import time
from functools import wraps
from django.core.cache import cache
from django.http import JsonResponse
from rest_framework import status

def rate_limit(limit_num: int, period_seconds: int, key_prefix: str = "rate_limit"):
    """
    A lightweight, Django cache-backed token-bucket rate limiter decorator.
    Can limit requests per IP or per authenticated user.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            # Resolve rate limit key (user_id if authenticated, otherwise client IP)
            user = getattr(request, 'user', None)
            if user and user.is_authenticated:
                client_id = f"user_{user.id}"
            else:
                from django.conf import settings

                x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
                num_proxies = max(int(getattr(settings, 'NUM_PROXIES', 1)), 1)
                if x_forwarded_for:
                    hops = [h.strip() for h in x_forwarded_for.split(',') if h.strip()]
                    idx = max(len(hops) - num_proxies, 0)
                    client_id = hops[idx] if hops else request.META.get('REMOTE_ADDR', 'anonymous')
                else:
                    client_id = request.META.get('REMOTE_ADDR', 'anonymous')

            cache_key = f"{key_prefix}:{client_id}"
            
            # Simple Token Bucket Algorithm implementation using Django cache
            now = time.time()
            bucket = cache.get(cache_key)
            
            if bucket is None:
                # First request: initialize bucket
                bucket = {
                    "tokens": limit_num - 1,
                    "last_updated": now
                }
                cache.set(cache_key, bucket, period_seconds)
            else:
                # Add tokens based on time elapsed
                elapsed = now - bucket["last_updated"]
                add_tokens = elapsed * (limit_num / period_seconds)
                new_tokens = min(limit_num, bucket["tokens"] + add_tokens)
                
                if new_tokens < 1:
                    # Rate limit exceeded!
                    return JsonResponse(
                        {"error": "Too Many Requests", "message": "Rate limit exceeded. Please try again later."},
                        status=status.HTTP_429_TOO_MANY_REQUESTS
                    )
                
                bucket["tokens"] = new_tokens - 1
                bucket["last_updated"] = now
                cache.set(cache_key, bucket, period_seconds)

            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator
