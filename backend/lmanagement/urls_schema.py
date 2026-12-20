"""Urlconf used ONLY for OpenAPI generation (manage.py spectacular --urlconf, /api/schema/).

It exposes the legacy /api/ surface. The /api/v1/ aliases (OD-07) serve the very same
views, so documenting both would duplicate every operation and operationId. When the
frontend cuts over to v1, point this at ``v1_patterns`` instead (prefix ``api/v1/``).
"""
from lmanagement.urls import legacy_api_patterns

urlpatterns = legacy_api_patterns
