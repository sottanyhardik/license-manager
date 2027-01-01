"""Read-only unified rule catalog (planning + pivot) and line explainer. Thin: parse -> rule_catalog -> serialize."""
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import LicensePermission, LicenseReadOnlyPermission
from apps.license.serializers.sion_rules import ExplainRequestSerializer, explain_to_dict, rule_to_dict
from apps.license.services.sion import rule_catalog


class SionRulesViewSet(viewsets.ViewSet):
    permission_classes = [LicensePermission]

    def get_permissions(self):
        # explain is a read that uses POST only for the body: viewers may use it.
        return [(LicenseReadOnlyPermission if self.action == "explain" else LicensePermission)()]

    def list(self, request):
        kinds = request.query_params.getlist("kind") or list(rule_catalog.KINDS)
        bad = [k for k in kinds if k not in rule_catalog.KINDS]
        if bad:
            return Response({"detail": f"Unknown kind {bad[0]!r}; use planning or pivot."}, status=400)
        active = request.query_params.get("active", "true").lower() not in ("false", "0", "no")
        rows = [rule_to_dict(r) for r in rule_catalog.list_rules(
            request.query_params.get("norm"), kinds=kinds, active_only=active)]
        return Response({"count": len(rows), "results": rows})

    @action(detail=False, methods=("post",))
    def explain(self, request):
        s = ExplainRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(explain_to_dict(rule_catalog.explain_line(**s.validated_data)))
