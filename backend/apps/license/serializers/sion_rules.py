from decimal import Decimal

from rest_framework import serializers


class Decimal3Field(serializers.DecimalField):
    def __init__(self, **kw):
        super().__init__(max_digits=18, decimal_places=3, **kw)


class ExplainRequestSerializer(serializers.Serializer):
    norm = serializers.CharField(max_length=20)
    hs_code = serializers.CharField(required=False, allow_blank=True, default="", max_length=20)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    quantity = Decimal3Field(required=False, allow_null=True, default=None)
    cif = serializers.DecimalField(max_digits=18, decimal_places=2, required=False, allow_null=True, default=None)

    def validate_norm(self, value):
        value = value.strip().upper()
        if not value:
            raise serializers.ValidationError("A SION norm is required.")
        return value


def _s(v):
    return None if v is None else str(v)


def rule_to_dict(r):
    return {
        "kind": r.kind, "id": r.id, "norm": r.norm, "name": r.name, "priority": r.priority,
        "is_active": r.is_active, "strategy": r.strategy, "category": r.category,
        "condition": r.condition,
        "split_rows": [{"import_item_id": s.import_item_id, "item_name": s.item_name,
                        "percentage": _s(s.percentage), "unit_price": _s(s.unit_price)} for s in r.split_rows],
    }


def explain_to_dict(res):
    return {
        "planning": [{"rule_id": p["id"], "name": p["name"], "priority": p["priority"],
                      "strategy": p["strategy"], "matched": True,
                      "role": p["role"], "conflict": p["conflict"]} for p in res.planning],
        "pivot": res.pivot,
        "split_preview": [{"item": s["item"], "percentage": _s(s["percentage"]),
                           "quantity": _s(s["quantity"]), "cif": _s(s["cif"])} for s in res.split_preview],
    }
