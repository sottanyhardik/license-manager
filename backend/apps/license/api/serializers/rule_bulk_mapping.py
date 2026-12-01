import re

from rest_framework import serializers

HSN_PATTERN = re.compile(r"(?:[0-9]{4}|[0-9]{6}|[0-9]{8})")


class DescriptionConditionSerializer(serializers.Serializer):
    operator = serializers.ChoiceField(choices=("contains", "not_contains", "equals", "starts_with", "ends_with"))
    value = serializers.CharField(max_length=200)

    def validate_value(self, value):
        return " ".join(value.split())


class RuleSearchSerializer(serializers.Serializer):
    logic = serializers.ChoiceField(choices=("and", "or"))
    conditions = DescriptionConditionSerializer(many=True, max_length=20)
    hsns = serializers.ListField(max_length=100)
    norms = serializers.ListField(child=serializers.CharField(max_length=10), max_length=100, default=list)

    hsn_operator = serializers.ChoiceField(choices=("equals", "starts_with", "not_starts_with"), default="equals")

    def validate(self, attrs):
        prefix = attrs["hsn_operator"] != "equals"
        pattern = re.compile(r"[0-9]{1,8}") if prefix else HSN_PATTERN
        cleaned = []
        for value in attrs["hsns"]:
            if not isinstance(value, str) or not pattern.fullmatch(value.strip()):
                raise serializers.ValidationError({"hsns": "Use HSN prefixes of 1 to 8 digits." if prefix else "Use HSN strings of 4, 6, or 8 digits."})
            cleaned.append(value.strip())
        attrs["hsns"] = sorted(set(cleaned))
        attrs["norms"] = sorted(set(attrs["norms"]))
        if not (attrs["conditions"] or attrs["hsns"] or attrs["norms"]):
            raise serializers.ValidationError("Add a description condition, HSN code, or SION norm.")
        return attrs


class RulePageSerializer(serializers.Serializer):
    snapshot = serializers.UUIDField()
    offset = serializers.IntegerField(min_value=0, max_value=2**31 - 1, default=0)


class RuleRequestSerializer(serializers.Serializer):
    request_id = serializers.UUIDField()


class RuleConfirmationSerializer(RuleRequestSerializer):
    snapshot = serializers.UUIDField()
    mode = serializers.ChoiceField(choices=("selected", "all"))
    ids = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=2**63 - 1), default=list, max_length=100_000)
    excluded_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=2**63 - 1), default=list, max_length=100_000,
    )
    item_id = serializers.IntegerField(min_value=1, max_value=2**63 - 1, required=False)
    item_ids = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=2**63 - 1),
                                     allow_empty=False, max_length=50, required=False)

    def validate(self, attrs):
        if ("item_id" in attrs) == ("item_ids" in attrs):
            raise serializers.ValidationError("Supply item_ids or item_id.")
        if "item_ids" in attrs:
            attrs["item_ids"] = sorted(set(attrs["item_ids"]))
        if attrs["mode"] == "all" and attrs["ids"]:
            raise serializers.ValidationError("Use record IDs only with individual selection.")
        return {
            **attrs, "snapshot": str(attrs["snapshot"]), "request_id": str(attrs["request_id"]),
            "ids": sorted(set(attrs["ids"])), "excluded_ids": sorted(set(attrs["excluded_ids"])),
        }
