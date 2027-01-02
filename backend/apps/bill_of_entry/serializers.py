# bill_of_entry/serializers.py
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction
from rest_framework import serializers

from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT
from apps.license.models import LicenseDetailsModel
from apps.license.services.effective_cif_mode import (
    INDIVIDUAL_ITEM,
    LEGACY,
    effective_source_row_cif_available,
    live_source_row_ceiling,
    lock_licences_then_sources,
    individual_licence_ids,
    resolve_effective_cif_mode,
)


def assert_individual_cif_ceiling(item, requested_cif, addback=Decimal('0'), transaction_type=DEBIT):
    """Individual-mode guard (opt-in: legacy licences keep the historical path).

    The ceiling is the live ledger balance of this exact source row plus ``addback`` (the row's own persisted debit).
    Called at validation and again under the licence lock at save, so concurrent requests cannot both pass.
    """
    # Only a debit consumes balance; a credit/return raises it and is never capped. ``addback=None`` means skip (frozen row).
    if item is None or requested_cif is None or addback is None or transaction_type != DEBIT:
        return
    if resolve_effective_cif_mode(item.license) != INDIVIDUAL_ITEM:
        return
    ceiling = live_source_row_ceiling(licence=item.license, item=item, addback=addback)
    if requested_cif > ceiling:
        raise serializers.ValidationError({
            'cif_fc': f'CIF {requested_cif} exceeds the available CIF {ceiling} for import source row {item.pk}.'
        })


def persisted_row(boe, item_id, sr_number_id, transaction_type):
    """The row an edit would overwrite (same lookup ``update()`` uses), or None."""
    if boe is None:
        return None
    rows = RowDetails.objects.filter(bill_of_entry=boe)
    return (rows.filter(pk=item_id) if item_id else rows.filter(sr_number_id=sr_number_id, transaction_type=transaction_type)).first()


def persisted_debit_addback(boe, item_id, sr_number_id, transaction_type):
    """CIF of the debit an edit would overwrite, if on the same source row (already inside the ledger balance); None = frozen, skip."""
    existing = persisted_row(boe, item_id, sr_number_id, transaction_type)
    if existing is not None and existing.is_frozen:
        return None  # frozen rows are skipped on save; do not re-check them
    if existing is None or existing.sr_number_id != sr_number_id or existing.transaction_type != DEBIT:
        return Decimal('0')
    return Decimal(str(existing.cif_fc or 0))


def assert_boe_target_legitimate(boe, target):
    """A chosen planning target must be one of the configured targets of every debit source row that HAS configured targets.

    Only a real conflict blocks: a source with no configured targets (no rules / no SION) cannot be judged, so it does not
    block (HSN/SION "Not verified" policy). Clearing the target (None) is always allowed.
    """
    if target is None:
        return
    from apps.license.services.planning_actual_target_mapping import resolve_targets_for_source
    seen = set()
    for row in RowDetails.objects.filter(bill_of_entry=boe, transaction_type=DEBIT).select_related("sr_number__hs_code"):
        source = row.sr_number
        if source is None or source.pk in seen:
            continue
        seen.add(source.pk)
        resolved = resolve_targets_for_source(source).target_ids
        if resolved and target.pk not in resolved:
            raise serializers.ValidationError({
                'planning_target_item': f'"{target.name}" is not a configured planning target for import item {source.pk}.'
            })


class RowDetailsSerializer(serializers.ModelSerializer):
    """Serializer for BOE row details (nested items) with decimal precision enforcement."""
    # Make id writable so it can be passed during updates
    id = serializers.IntegerField(required=False)

    # Enforce CIF INR to 2 decimal places
    cif_inr = serializers.DecimalField(
        max_digits=15,
        decimal_places=2,
        min_value=Decimal('0'),  # a negative debit would credit the licence
        coerce_to_string=False,
    )

    # Enforce CIF FC to 2 decimal places
    cif_fc = serializers.DecimalField(
        max_digits=15,
        decimal_places=2,
        min_value=Decimal('0'),
        coerce_to_string=False,
    )

    # Enforce Quantity to 3 decimal places
    qty = serializers.DecimalField(
        max_digits=15,
        decimal_places=3,
        min_value=Decimal('0'),
        coerce_to_string=False,
    )

    license_number = serializers.CharField(source='sr_number.license.license_number', read_only=True)
    license_id = serializers.IntegerField(source='sr_number.license.id', read_only=True)
    item_description = serializers.CharField(source='sr_number.description', read_only=True)
    hs_code = serializers.CharField(source='sr_number.hs_code.hs_code', read_only=True)
    item_serial_number = serializers.IntegerField(source='sr_number.serial_number', read_only=True)
    condition_type = serializers.CharField(source='sr_number.condition_type', read_only=True)
    purchase_status = serializers.SerializerMethodField()
    source_row_id = serializers.IntegerField(source='sr_number_id', read_only=True)
    authoritative_available_cif = serializers.SerializerMethodField()

    def _source_rows_in_scope(self):
        """Every import row the response is about to serialise: the whole page for a list, one BOE otherwise."""
        instance = getattr(self.root, "instance", None)
        parents = instance if isinstance(instance, (list, tuple)) else (list(instance) if hasattr(instance, "__iter__") and not hasattr(instance, "item_details") else [instance])
        rows = {}
        for parent in parents:
            if hasattr(parent, "item_details"):
                for detail in parent.item_details.all():
                    if detail.sr_number_id:
                        rows[detail.sr_number_id] = detail.sr_number
            elif getattr(parent, "sr_number_id", None):
                rows[parent.sr_number_id] = parent.sr_number
        return rows

    def _cif_batch(self):
        """Licence balances and CIF modes for every licence on the page, in a fixed number of queries (PERF-001).

        The helper below already supports this: it reads a licence's balance from `_effective_cif_license_balance`
        when present, and takes `effective_mode` from the caller. Values are the same as the per-row path."""
        batch = self.context.get("_boe_cif_batch")
        if batch is None:
            from apps.license.services.balance_calculator import LicenseBalanceCalculator

            licences = {it.license_id: it.license for it in self._source_rows_in_scope().values() if it.license_id}
            balances = LicenseBalanceCalculator.calculate_financial_balance_for_licenses(list(licences))
            for lid, licence in licences.items():
                licence._effective_cif_license_balance = Decimal(str(balances.get(lid, 0) or 0))
            individual = individual_licence_ids(licences)
            # Individual-mode rows with their own CIF: `item CIF - non-hidden BOE debits - outstanding unlinked allotments`,
            # the same primitives as the per-row `calculate_item_balance`, batched. Zero/NULL-CIF rows are not returned here
            # (their credit is the licence's export CIF), so they stay on the exact per-row path.
            from apps.license.services.balance_calculator import ItemBalanceCalculator

            attributed = ItemBalanceCalculator.calculate_item_attributed_balances_for_items(
                [it for it in self._source_rows_in_scope().values() if it.license_id in individual])
            batch = {"modes": {lid: INDIVIDUAL_ITEM if lid in individual else LEGACY for lid in licences}, "attributed": attributed}
            self.context["_boe_cif_batch"] = batch
        return batch

    def get_authoritative_available_cif(self, obj):
        item = obj.sr_number
        mode = self._cif_batch()["modes"].get(item.license_id)
        kwargs = {}
        if mode is not None:
            kwargs["effective_mode"] = mode
            if mode != INDIVIDUAL_ITEM:
                # Outside individual mode the ceiling is the licence balance; the per-row ledger balance is not used.
                kwargs["individual_item_balance"] = Decimal("0")
            elif item.id in self._cif_batch()["attributed"]:
                kwargs["individual_item_balance"] = self._cif_batch()["attributed"][item.id]
            elif item.cif_fc is not None and item.cif_fc <= 0:
                # Zero-CIF row: the helper uses the live licence balance and ignores the item balance.
                kwargs["individual_item_balance"] = Decimal("0")
            # else (NULL CIF): leave it to the helper's exact per-row calculation.
        return str(effective_source_row_cif_available(
            licence=item.license,
            item=item,
            # Only feeds the projection's informational `legacy_row_balance`; the returned ceiling never depends on it,
            # and evaluating `available_value_calculated` per row was the bulk of the cost.
            legacy_available=Decimal("0"),
            **kwargs,
        ))

    def get_purchase_status(self, obj):
        """Get purchase status code safely"""
        if obj.sr_number and obj.sr_number.license and obj.sr_number.license.purchase_status:
            return obj.sr_number.license.purchase_status.code
        return None

    def validate_cif_inr(self, value):
        """Ensure CIF INR is rounded to 2 decimal places using ROUND_HALF_UP."""
        if value is not None:
            return value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        return value

    def validate_cif_fc(self, value):
        """Ensure CIF FC is rounded to 2 decimal places using ROUND_HALF_UP."""
        if value is not None:
            return value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        return value

    def validate_qty(self, value):
        """Ensure Quantity is rounded to 3 decimal places using ROUND_HALF_UP."""
        if value is not None:
            return value.quantize(Decimal('0.001'), rounding=ROUND_HALF_UP)
        return value

    def validate(self, attrs):
        # Planning target metadata belongs to the BOE header.  RowDetails
        # stopped storing these fields in migration 0009; adding them to this
        # nested payload makes Django reject a PDF-imported BOE at save time.
        item = attrs.get('sr_number') or getattr(self.instance, 'sr_number', None)
        # An edit gets its currently persisted debit back before comparing. Nested rows have no instance of their own:
        # reach the parent BOE (row -> ListSerializer -> BillOfEntrySerializer).
        ttype = attrs.get('transaction_type') or getattr(self.instance, 'transaction_type', None) or DEBIT
        if self.instance is not None:
            addback = None if self.instance.is_frozen else (
                Decimal(str(self.instance.cif_fc or 0)) if self.instance.transaction_type == DEBIT else Decimal('0'))
        else:
            boe = getattr(getattr(self.parent, 'parent', None), 'instance', None)
            persisted = persisted_row(boe, attrs.get('id'), getattr(item, 'pk', None), ttype)
            if persisted is not None:
                ttype = persisted.transaction_type  # the type is not a serializer field: an edit keeps the row's own
            addback = persisted_debit_addback(
                boe, attrs.get('id'), getattr(item, 'pk', None), attrs.get('transaction_type', DEBIT))
        assert_individual_cif_ceiling(item, attrs.get('cif_fc'), addback, ttype)
        return attrs

    class Meta:
        model = RowDetails
        fields = [
            'id',
            'sr_number',
            'cif_inr',
            'cif_fc',
            'qty',
            'is_frozen',
            'is_dispute',
            'license_number',
            'license_id',
            'item_description',
            'hs_code',
            'item_serial_number',
            'condition_type',
            'purchase_status',
            'source_row_id',
            'authoritative_available_cif',
        ]
        read_only_fields = ['is_frozen', 'is_dispute']


class BillOfEntrySerializer(serializers.ModelSerializer):
    """Serializer for Bill of Entry with nested items"""
    item_details = RowDetailsSerializer(many=True, read_only=False, required=False)

    # Read-only computed fields
    total_inr = serializers.DecimalField(
        source='get_total_inr',
        max_digits=15,
        decimal_places=2,
        read_only=True
    )
    total_fc = serializers.DecimalField(
        source='get_total_fc',
        max_digits=15,
        decimal_places=2,
        read_only=True
    )
    total_quantity = serializers.DecimalField(
        source='get_total_quantity',
        max_digits=15,
        decimal_places=3,
        read_only=True
    )
    licenses = serializers.CharField(source='get_licenses', read_only=True)
    unit_price = serializers.DecimalField(
        source='get_unit_price',
        max_digits=15,
        decimal_places=2,
        read_only=True
    )
    planning_target_item_name = serializers.CharField(source="planning_target_item.name", read_only=True)

    # Display fields for foreign keys
    port_name = serializers.CharField(source='port.name', read_only=True)
    company_name = serializers.CharField(source='company.name', read_only=True)

    class Meta:
        model = BillOfEntryModel
        fields = [
            'id',
            'company',
            'company_name',
            'bill_of_entry_number',
            'bill_of_entry_date',
            'port',
            'port_name',
            'allotment',
            'exchange_rate',
            'product_name',
            'invoice_no',
            'invoice_date',
            'is_fetch',
            'boe_pdf_copy',
            'failed',
            'appraisement',
            'ooc_date',
            'cha',
            'comments',
            'planning_target_item',
            'planning_target_item_name',
            'item_details',
            'total_inr',
            'total_fc',
            'total_quantity',
            'licenses',
            'unit_price',
            'created_on',
            'modified_on',
            'created_by',
            'modified_by',
        ]
        read_only_fields = ['created_on', 'modified_on', 'created_by', 'modified_by']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Auto-calculate exchange_rate from row totals when stored value is 0 or null
        exc = data.get('exchange_rate')
        if not exc or float(exc) == 0:
            total_fc = float(data.get('total_fc') or 0)
            total_inr = float(data.get('total_inr') or 0)
            if total_fc > 0:
                data['exchange_rate'] = round(total_inr / total_fc, 4)

        # Add allotment information if available
        allotments = instance.allotment.all()
        if allotments:
            data['allotments'] = [
                {
                    'id': allot.id,
                    'item_name': allot.item_name,
                    'invoice': allot.invoice,
                    'required_quantity': str(allot.required_quantity),
                    'estimated_arrival_date': allot.estimated_arrival_date,
                    'company': allot.company.name if allot.company else None,
                }
                for allot in allotments
            ]
        return data

    def to_internal_value(self, data):
        """Parse JSON strings or flattened FormData from multipart/form-data"""
        import json
        import re

        # Create a mutable copy of the data
        data = data.copy() if hasattr(data, 'copy') else dict(data)

        # Handle JSON string format (when frontend sends JSON.stringify for nested arrays)
        if 'item_details' in data and isinstance(data['item_details'], str):
            try:
                data['item_details'] = json.loads(data['item_details'])
            except (json.JSONDecodeError, TypeError):
                pass

        # Handle flattened FormData format (item_details[0][field])
        if hasattr(data, 'getlist'):
            nested_items = {}
            for key in list(data.keys()):
                match = re.match(r'item_details\[(\d+)\]\.(.+)', key)
                if match:
                    index = int(match.group(1))
                    field_name = match.group(2)
                    if index not in nested_items:
                        nested_items[index] = {}
                    nested_items[index][field_name] = data[key]

            if nested_items:
                data['item_details'] = [nested_items[i] for i in sorted(nested_items.keys())]

        return super().to_internal_value(data)

    @transaction.atomic
    def create(self, validated_data):
        """Create BOE with nested item details"""
        item_details_data = validated_data.pop('item_details', [])
        allotment_data = validated_data.pop('allotment', [])
        planning_target_item = validated_data.pop('planning_target_item', None)

        # Look up on the DB unique key (number, date) only; port is not part of it, so
        # keying on port raised IntegrityError when a racing request used another port.
        # Plain duplicates are already rejected with 400 by the serializer's UniqueTogetherValidator.
        boe_number = validated_data.pop('bill_of_entry_number')
        boe_date = validated_data.pop('bill_of_entry_date', None)
        boe, _ = BillOfEntryModel.objects.update_or_create(
            bill_of_entry_number=boe_number,
            bill_of_entry_date=boe_date,
            defaults=validated_data,
        )

        # Set many-to-many allotment field
        if allotment_data:
            boe.allotment.set(allotment_data)

            # Mark all associated allotments as having BOE
            for allotment in allotment_data:
                allotment.is_boe = True
                allotment.save()

        # Serialise debits per licence, then re-check the ceiling: validation ran before any lock (check-then-act race).
        lock_licences_then_sources({d['sr_number'].pk for d in item_details_data if d.get('sr_number')})
        # Check then write row by row, so each check sees the debits written before it (cumulative per licence).
        for item_data in item_details_data:
            item_data = dict(item_data)
            item = item_data.pop('sr_number')
            ttype = item_data.pop('transaction_type', DEBIT)
            # replay: its own debit is already in the ledger; None = frozen row, leave it alone
            addback = persisted_debit_addback(boe, None, item.pk, ttype)
            assert_individual_cif_ceiling(item, item_data.get('cif_fc'), addback, ttype)
            # Keyed on the DB unique key (boe, sr_number, transaction_type): a replayed create cannot double-debit.
            RowDetails.objects.update_or_create(
                bill_of_entry=boe, sr_number=item, transaction_type=ttype, defaults=item_data)

        if planning_target_item is not None:
            # Same contract as update(): a chosen target is explicit + legality-checked (raises -> create rolls back).
            boe.planning_target_item = planning_target_item
            boe.planning_mapping_status = "MAPPED_EXPLICIT"
            boe.planning_mapping_source = "USER_SELECTED"
            boe.save(update_fields=["planning_target_item", "planning_mapping_status", "planning_mapping_source", "modified_on"])
            assert_boe_target_legitimate(boe, planning_target_item)

        return boe

    @staticmethod
    def _recheck_ceiling_under_lock(boe, sr_number, sr_number_id, transaction_type, item_id, item_data):
        """Re-check the individual-mode CIF ceiling from live data. update() already holds the item/licence locks (validation ran before them)."""
        from apps.license.models import LicenseImportItemsModel
        item = sr_number if hasattr(sr_number, 'license_id') else LicenseImportItemsModel.objects.select_related('license').filter(pk=sr_number_id).first()
        if item is None or item_data.get('cif_fc') is None:
            return
        persisted = persisted_row(boe, item_id, sr_number_id, transaction_type)
        if persisted is not None:
            transaction_type = persisted.transaction_type
        addback = persisted_debit_addback(boe, item_id, sr_number_id, transaction_type)
        assert_individual_cif_ceiling(item, item_data['cif_fc'], addback, transaction_type)

    @transaction.atomic
    def update(self, instance, validated_data):
        """Update BOE with nested item details"""
        # Serialise concurrent edits of the same BOE for the whole save.
        locked = BillOfEntryModel.objects.select_for_update().filter(pk=instance.pk).first()
        if 'invoice_no' in validated_data and locked is not None:
            from apps.bill_of_entry.services.boe_service import assert_boe_not_hidden_for_invoice_change
            assert_boe_not_hidden_for_invoice_change(locked, validated_data['invoice_no'])
        planning_target_item = validated_data.pop("planning_target_item", serializers.empty)
        item_details_data = validated_data.pop('item_details', None)
        allotment_data = validated_data.pop('allotment', None)

        # Update BOE fields
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if planning_target_item is not serializers.empty:
            # Was popped and never stored: the status flipped to MAPPED_EXPLICIT while the chosen target was discarded.
            instance.planning_target_item = planning_target_item
        instance.save()

        if planning_target_item is not serializers.empty:
            instance.planning_mapping_status = "MAPPED_EXPLICIT" if planning_target_item else "UNMAPPED_AMBIGUOUS"
            instance.planning_mapping_source = "USER_SELECTED" if planning_target_item else ""
            instance.save(update_fields=["planning_mapping_status", "planning_mapping_source", "modified_on"])

        # Update many-to-many allotment field only if explicitly provided with values
        if allotment_data is not None and len(allotment_data) > 0:
            # Get old allotments before updating
            old_allotment_ids = set(instance.allotment.values_list('id', flat=True))

            # Set new allotments
            instance.allotment.set(allotment_data)

            # Get new allotment IDs
            new_allotment_ids = set([a.id for a in allotment_data])

            # Mark new allotments as having BOE
            for allotment in allotment_data:
                if allotment.id not in old_allotment_ids:
                    allotment.is_boe = True
                    allotment.save()

            # Find removed allotments
            removed_allotment_ids = old_allotment_ids - new_allotment_ids
            if removed_allotment_ids:
                from apps.allotment.models import AllotmentModel
                for allotment_id in removed_allotment_ids:
                    allotment = AllotmentModel.objects.get(id=allotment_id)
                    # Check if this allotment is used in other BOEs (excluding current instance)
                    if not allotment.bill_of_entry.exclude(id=instance.id).exists():
                        allotment.is_boe = False
                        allotment.save()

        # Update nested item details if provided
        if item_details_data is not None:
            # Lock every touched licence once, in pk order (same order as create()), so concurrent edits cannot deadlock.
            # Rows omitted from the payload are deleted at the end and their post_delete signals lock/UPDATE THEIR
            # licence and items too, so the lock set is the payload's items plus this BOE's existing rows' items.
            lock_licences_then_sources(
                {(d['sr_number'].pk if hasattr(d.get('sr_number'), 'pk') else d.get('sr_number')) for d in item_details_data}
                | set(RowDetails.objects.filter(bill_of_entry=instance).values_list('sr_number_id', flat=True))
            )
            # Track IDs of items that should exist after update
            updated_item_ids = []

            for item_data in item_details_data:
                # Get sr_number - handle both object and ID
                sr_number = item_data.get('sr_number')
                if isinstance(sr_number, dict):
                    sr_number_id = sr_number.get('id')
                elif hasattr(sr_number, 'id'):
                    sr_number_id = sr_number.id
                else:
                    sr_number_id = sr_number

                if not sr_number_id:
                    continue

                # Get transaction_type (default to 'D' for DFIA)
                transaction_type = item_data.get('transaction_type', DEBIT)

                # Check if item has an id - if yes, update it; if no, use update_or_create
                item_id = item_data.get('id')

                self._recheck_ceiling_under_lock(instance, sr_number, sr_number_id, transaction_type, item_id, item_data)

                # Prepare clean data
                # Nested payloads can include BOE-level planning metadata from
                # an annotated/read representation.  It belongs to the header,
                # not RowDetails; passing it to update_or_create raises a
                # FieldError when a row is created by `sr_number`.
                item_data_clean = {k: v for k, v in item_data.items()
                                  if k not in [
                                      'id', 'sr_number', 'license_number',
                                      'item_description', 'hs_code',
                                      'planning_mapping_status',
                                      'planning_mapping_source',
                                  ]}

                if item_id:
                    # Update existing item
                    try:
                        item_instance = RowDetails.objects.get(id=item_id, bill_of_entry=instance)
                        # Skip frozen rows — they come from ledger and cannot be edited
                        if item_instance.is_frozen:
                            updated_item_ids.append(item_id)
                            continue
                        # Update all fields
                        for key, value in item_data_clean.items():
                            setattr(item_instance, key, value)
                        # Update sr_number separately
                        item_instance.sr_number_id = sr_number_id
                        item_instance.save()
                        updated_item_ids.append(item_id)
                    except RowDetails.DoesNotExist:
                        # If item doesn't exist, use update_or_create to avoid duplicates
                        item_data_clean['sr_number_id'] = sr_number_id
                        item_instance, created = RowDetails.objects.update_or_create(
                            bill_of_entry=instance,
                            sr_number_id=sr_number_id,
                            transaction_type=transaction_type,
                            defaults=item_data_clean
                        )
                        updated_item_ids.append(item_instance.id)
                else:
                    # No ID provided - use update_or_create to handle duplicates
                    # Check if existing row is frozen before overwriting
                    existing = RowDetails.objects.filter(
                        bill_of_entry=instance,
                        sr_number_id=sr_number_id,
                        transaction_type=transaction_type,
                    ).first()
                    if existing and existing.is_frozen:
                        updated_item_ids.append(existing.id)
                        continue
                    item_data_clean['sr_number_id'] = sr_number_id
                    item_instance, created = RowDetails.objects.update_or_create(
                        bill_of_entry=instance,
                        sr_number_id=sr_number_id,
                        transaction_type=transaction_type,
                        defaults=item_data_clean
                    )
                    updated_item_ids.append(item_instance.id)

            # Delete items that were not in the update list
            RowDetails.objects.filter(
                bill_of_entry=instance
            ).exclude(
                id__in=updated_item_ids
            ).delete()

            # Clear cached properties to force recalculation
            if hasattr(instance, 'item_details_cached'):
                delattr(instance, 'item_details_cached')
            if hasattr(instance, 'get_licenses'):
                delattr(instance, 'get_licenses')

        if planning_target_item is not serializers.empty:
            assert_boe_target_legitimate(instance, planning_target_item)  # raises inside the atomic -> whole save rolls back

        return instance
