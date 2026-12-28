# FILE: accounts/services.py
"""
Service layer for user creation.
"""

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from rest_framework import serializers

User = get_user_model()


def create_user(username: str, password: str, email: str, first_name: str = "", last_name: str = "") -> User:
    try:
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name or "",
            last_name=last_name or ""
        )
        return user
    except (IntegrityError, ValueError) as exc:
        raise serializers.ValidationError(f"Failed to create user: {exc}") from exc


def revoke_access_token(jti, expires_at):
    from .models import RevokedAccessToken

    return RevokedAccessToken.objects.get_or_create(jti=jti, defaults={"expires_at": expires_at})


def revoke_user_refresh_tokens(user, keep_refresh=None) -> int:
    """Blacklist every outstanding refresh token of `user`; returns how many were revoked.

    `keep_refresh` (an encoded refresh token) is spared only if it is valid and belongs to `user`, so a caller
    changing their own password keeps their current session. Access tokens are short-lived and expire on their own.
    """
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
    from rest_framework_simplejwt.tokens import RefreshToken

    keep_jti = None
    if keep_refresh:
        try:
            parsed = RefreshToken(keep_refresh)
            if str(parsed.get("user_id")) == str(user.pk):
                keep_jti = parsed["jti"]
        except TokenError:
            pass  # invalid/expired/already blacklisted: nothing to keep

    live = OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True)
    if keep_jti:
        live = live.exclude(jti=keep_jti)
    return len(BlacklistedToken.objects.bulk_create([BlacklistedToken(token=t) for t in live], ignore_conflicts=True))


def set_password_and_revoke_sessions(user, raw_password, keep_refresh=None) -> None:
    """Change the password and end the user's sessions in ONE transaction (both happen or neither)."""
    from django.db import transaction

    with transaction.atomic():
        user.set_password(raw_password)
        user.save()
        revoke_user_refresh_tokens(user, keep_refresh=keep_refresh)
