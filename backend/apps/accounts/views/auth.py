from datetime import datetime, timezone

from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.generics import RetrieveUpdateAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.middleware import log_login, log_logout
from apps.core.throttling import LoginRateThrottle
from ..models import RevokedAccessToken
from ..serializers import UserSerializer


class LoginView(APIView):
    authentication_classes = []  # Disable authentication
    permission_classes = [AllowAny]  # Allow unauthenticated access
    throttle_classes = [LoginRateThrottle]  # Apply strict login throttling

    def post(self, request, *args, **kwargs):
        username = request.data.get("username")
        password = request.data.get("password")
        if not username or not password:
            return Response({"detail": "username & password required"}, status=status.HTTP_400_BAD_REQUEST)

        user = authenticate(request, username=username, password=password)
        if not user:
            return Response({"detail": "invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)

        refresh = RefreshToken.for_user(user)
        log_login(user, request)
        return Response({
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "user": UserSerializer(user, context={"request": request}).data,
        }, status=status.HTTP_200_OK)


class LogoutView(APIView):
    """
    Invalidate refresh token (blacklist). Expects {"refresh": "<token>"}.
    Requires rest_framework_simplejwt.token_blacklist app installed.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        token = request.data.get("refresh")
        if not token:
            return Response({"detail": "refresh token required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            refresh = RefreshToken(token)
            owner_id = getattr(request.user, api_settings.USER_ID_FIELD)
            if str(refresh.get(api_settings.USER_ID_CLAIM)) != str(owner_id):
                raise TokenError("Refresh token belongs to another user.")
            refresh.blacklist()
        except TokenError:
            return Response({"detail": "invalid token"}, status=status.HTTP_400_BAD_REQUEST)
        # Deny-list the presenting access token too; it is otherwise valid until expiry.
        access = request.auth
        if access is not None and access.get("jti"):
            RevokedAccessToken.objects.get_or_create(
                jti=access["jti"],
                defaults={"expires_at": datetime.fromtimestamp(access["exp"], tz=timezone.utc)},
            )
        log_logout(request.user, request)
        return Response({"detail": "logged out"}, status=status.HTTP_205_RESET_CONTENT)


class MeView(RetrieveUpdateAPIView):
    """
    GET  - returns the authenticated user's info
    PUT  - updates user profile fields (first_name, last_name, etc.)
    PATCH - partial update
    """
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user
