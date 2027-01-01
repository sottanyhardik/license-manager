"""
Allotment services for business logic.

This package contains service classes for allotment operations:
- filter_service: License filtering for allocation
"""

from .filter_service import LicenseFilterService

__all__ = [
    'LicenseFilterService',
]
