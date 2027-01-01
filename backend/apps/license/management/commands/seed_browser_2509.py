"""Seed the deterministic browser-gate licence scenario.

This command is deliberately restricted to a database whose configured name
begins with ``test_``.  It is invoked by the managed E2E harness, never by a
deployment or a developer's shared database.
"""
from __future__ import annotations

import os
from io import BytesIO
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel
from apps.core.models import (
    CompanyModel,
    HeadSIONNormsModel,
    ItemNameModel,
    NotificationNumber,
    PortModel,
    PurchaseStatus,
    SchemeCode,
    SionNormClassModel,
)
from apps.license.models import (
    LicenseDetailsModel,
    LicenseBalance,
    LicenseExportItemModel,
    LicenseImportItemsModel,
    LicenseItemPlan,
    LicensePurchase,
    LicenseReplanRequest,
    SionPlanningAction,
    SionPlanningProfile,
    SionPlanningRule,
)
from apps.trade.models import LicenseTrade, LicenseTradeLine


LICENSE_ID = 2509
LICENSE_NUMBER = "3411008090"
ALLOTMENT_INVOICE = "E2E-ALLOTMENT-2509"
AVAILABLE_CIF = Decimal("2066.75")
UNIT_PRICE = Decimal("8.821")
MAX_QUANTITY = Decimal("234.000")
MAX_CIF = Decimal("2064.12")
QUEUE_ITEM_NAME = "E2E QUEUE MATERIAL 2509"
QUEUE_INVOICE = "E2E-QUEUE-2509"
QUEUE_LICENSE_START = 2510
QUEUE_LICENSE_COUNT = 26  # one more than the 25-row candidate page, so the refill is observable
QUEUE_POSITION_QUANTITY = Decimal("100.000")
QUEUE_POSITION_CIF = Decimal("1000.00")
# Balance-bearing licence for report screens (item pivot / item report): it carries the
# E2 purchase status the report filters default to and has no plan, so it never joins
# the allocation queue above.
REPORT_LICENSE_ID = 2600  # clear of the queue ids (2510..2535)
REPORT_LICENSE_NUMBER = "3411009990"
REPORT_ITEM_NAME = "E2E REPORT MATERIAL 2509"
REPORT_CIF = Decimal("1000.00")
REPORT_QUANTITY = Decimal("500.000")
BOE_NUMBER = "E2E-BOE-2509"
PURCHASE_INVOICE = "E2E-PURCHASE-2509"
SALE_INVOICE = "E2E-SALE-2509"


def _get_or_report_conflict(model, lookup: dict, defaults: dict, label: str):
    """Create deterministic reference data without rewriting a conflicting seed."""
    value, created = model.objects.get_or_create(**lookup, defaults=defaults)
    if not created:
        conflicts = {
            field: expected
            for field, expected in defaults.items()
            if getattr(value, field) != expected
        }
        if conflicts:
            rendered = ", ".join(f"{field}={expected!r}" for field, expected in conflicts.items())
            raise CommandError(f"Conflicting {label} for {lookup!r}: expected {rendered}.")
    return value


class Command(BaseCommand):
    help = "Seed the isolated canonical browser scenario for licence 2509."

    def _drain_replans(self, license_id: int) -> None:
        """Apply seed-time source mutations after the graph transaction commits."""
        from apps.license.tasks import replan_license_task
        active = (
            LicenseReplanRequest.STATUS_PENDING,
            LicenseReplanRequest.STATUS_QUEUED,
            LicenseReplanRequest.STATUS_RETRY_PENDING,
        )
        for _ in range(8):
            request = LicenseReplanRequest.objects.filter(
                license_id=license_id, status__in=active,
            ).order_by("pk").first()
            if request is None:
                return
            result = replan_license_task.run(request.pk)
            if result.get("status") not in {
                LicenseReplanRequest.STATUS_SUCCEEDED,
                LicenseReplanRequest.STATUS_SUPERSEDED,
            }:
                raise CommandError(f"Seed replan {request.pk} did not complete: {result}")
        raise CommandError(f"Seed replans for licence {license_id} did not settle.")

    def _require_disposable_database(self) -> None:
        db_name = str(connection.settings_dict.get("NAME") or "")
        if not db_name.startswith("test_"):
            raise CommandError(
                "seed_browser_2509 only runs against a disposable database named test_*. "
                f"Refusing configured database {db_name!r}."
            )

    @transaction.atomic
    def handle(self, *args, **options):
        self._require_disposable_database()
        existing_at_id = LicenseDetailsModel.objects.filter(pk=LICENSE_ID).first()
        existing_by_number = LicenseDetailsModel.objects.filter(license_number=LICENSE_NUMBER).first()
        if existing_at_id and existing_at_id.license_number != LICENSE_NUMBER:
            raise CommandError(f"Licence id {LICENSE_ID} is occupied by {existing_at_id.license_number!r}.")
        if existing_by_number and existing_by_number.pk != LICENSE_ID:
            raise CommandError(
                f"Licence {LICENSE_NUMBER} exists with id {existing_by_number.pk}; expected {LICENSE_ID}."
            )

        username = os.environ.get("LM_USERNAME", "hardik")
        password = os.environ.get("LM_PASSWORD", "admin@123")
        user_model = get_user_model()
        user, _ = user_model.objects.get_or_create(username=username, defaults={"email": "e2e-browser@example.invalid"})
        user.is_active = True
        user.is_staff = True
        user.is_superuser = True
        user.set_password(password)
        user.save()

        # Role groups are normally created out-of-band (migrate_auth); the disposable DB has none, so role-based
        # browser specs need them or the user API silently assigns no roles.
        from django.contrib.auth.models import Group
        from apps.accounts.views.user_management import ROLE_CODES
        for role in ROLE_CODES:
            Group.objects.get_or_create(name=role)

        company = _get_or_report_conflict(
            CompanyModel, {"iec": "2509000000"}, {"name": "E2E Browser Exporter"}, "company",
        )
        counterparty = _get_or_report_conflict(
            CompanyModel, {"iec": "2509000001"}, {"name": "E2E Browser Counterparty"}, "counterparty",
        )
        head, _ = HeadSIONNormsModel.objects.get_or_create(name="E2E Browser SION")
        sion = _get_or_report_conflict(
            SionNormClassModel,
            {"norm_class": "E2E2509"},
            {"head_norm": head, "description": "Managed browser gate", "is_active": True},
            "SION",
        )
        item_name = _get_or_report_conflict(
            ItemNameModel,
            {"name": "E2E ALUMINIUM FOIL 2509"},
            {"sion_norm_class": sion, "display_order": 1},
            "canonical item",
        )
        item_name.norms.add(sion)
        queue_item_name = _get_or_report_conflict(
            ItemNameModel,
            {"name": QUEUE_ITEM_NAME},
            {"sion_norm_class": sion, "display_order": 2},
            "queue item",
        )
        queue_item_name.norms.add(sion)

        scheme = _get_or_report_conflict(
            SchemeCode, {"code": "E2E2509"}, {"label": "E2E Browser Scheme"}, "scheme code",
        )
        notification = _get_or_report_conflict(
            NotificationNumber, {"code": "2509"}, {"label": "E2E Browser Notification"}, "notification",
        )
        port = _get_or_report_conflict(
            PortModel, {"code": "E2E"}, {"name": "E2E Browser Port"}, "port",
        )
        purchase_status = _get_or_report_conflict(
            PurchaseStatus,
            {"code": "E2"},
            {"label": "E2E Browser Purchase Status", "is_active": True, "display_order": 1},
            "purchase status",
        )

        license_obj, created = LicenseDetailsModel.objects.get_or_create(
            pk=LICENSE_ID,
            defaults={
                "license_number": LICENSE_NUMBER,
                "license_date": date.today() - timedelta(days=30),
                "license_expiry_date": date.today() + timedelta(days=365),
                "exporter": company,
                "scheme_code": scheme,
                "notification_number": notification,
                "port": port,
            },
        )
        if not created:
            license_obj.license_date = date.today() - timedelta(days=30)
            license_obj.license_expiry_date = date.today() + timedelta(days=365)
            license_obj.exporter = company
            license_obj.scheme_code = scheme
            license_obj.notification_number = notification
            license_obj.port = port
            license_obj.save(update_fields=[
                "license_date", "license_expiry_date", "exporter", "scheme_code",
                "notification_number", "port",
            ])
        # The allocation screen preselects the (only) active purchase status, so every
        # candidate licence must carry it or it never appears.
        if license_obj.purchase_status_id != purchase_status.pk:
            license_obj.purchase_status = purchase_status
            license_obj.save(update_fields=["purchase_status"])

        profile, _ = SionPlanningProfile.objects.get_or_create(
            stable_key="E2E2509:PROFILE",
            defaults={
                "sion": sion,
                "strategy_type": "ACTION_PIPELINE",
                "config": {"allocation": {"mode": "SEQUENTIAL_WATERFALL"}},
                "version": 1,
                "is_active": False,
            },
        )
        if profile.sion_id != sion.pk:
            raise CommandError("Conflicting planning profile E2E2509:PROFILE belongs to another SION.")
        rule, _ = SionPlanningRule.objects.get_or_create(
            stable_key="E2E2509:RULE:001",
            defaults={
                "sion": sion,
                "name": "E2E ALUMINIUM FOIL 2509",
                "execution_output": "E2E ALUMINIUM FOIL 2509",
                "import_item": item_name,
                "expression": {"field": "description", "operator": "CONTAINS", "value": "ALUMINIUM FOIL"},
                "max_unit_price": UNIT_PRICE,
                "unit": "kg",
                "priority": 1,
                "is_active": True,
                "strategy": "STANDARD",
            },
        )
        if rule.sion_id != sion.pk or rule.import_item_id != item_name.pk:
            raise CommandError("Conflicting planning rule E2E2509:RULE:001 has different canonical references.")
        queue_rule, _ = SionPlanningRule.objects.get_or_create(
            stable_key="E2E2509:RULE:QUEUE",
            defaults={
                "sion": sion,
                "name": QUEUE_ITEM_NAME,
                "execution_output": QUEUE_ITEM_NAME,
                "import_item": queue_item_name,
                "expression": {"field": "description", "operator": "CONTAINS", "value": "E2E QUEUE"},
                "max_unit_price": Decimal("10.000"),
                "unit": "kg",
                "priority": 2,
                "is_active": True,
                "strategy": "STANDARD",
            },
        )
        if queue_rule.sion_id != sion.pk or queue_rule.import_item_id != queue_item_name.pk:
            raise CommandError("Conflicting planning rule E2E2509:RULE:QUEUE has different canonical references.")
        action, _ = SionPlanningAction.objects.get_or_create(
            profile=profile,
            stable_key="E2E2509:ACTION:001",
            defaults={
                "action_type": "ALLOCATE",
                "priority": 1,
                "config": {"mode": "SEQUENTIAL_WATERFALL"},
                "version": 1,
                "is_active": True,
            },
        )
        if action.action_type != "ALLOCATE" or action.priority != 1:
            raise CommandError("Conflicting planning action E2E2509:ACTION:001.")
        if not profile.is_active:
            profile.is_active = True
            profile.save(update_fields=["is_active"])

        LicenseExportItemModel.objects.update_or_create(
            license=license_obj,
            description="E2E browser credit",
            defaults={"item": item_name, "norm_class": sion, "net_quantity": Decimal("500.00"), "cif_fc": AVAILABLE_CIF},
        )
        import_item, _ = LicenseImportItemsModel.objects.update_or_create(
            license=license_obj,
            serial_number=1,
            defaults={
                "description": "E2E ALUMINIUM FOIL 2509",
                "quantity": Decimal("500.000"),
                "available_quantity": Decimal("500.000"),
                "cif_fc": AVAILABLE_CIF,
            },
        )
        import_item.items.set([item_name])
        LicenseBalance.objects.update_or_create(
            license=license_obj,
            defaults={"balance_cif": MAX_CIF},
        )
        LicenseItemPlan.objects.filter(import_item=import_item).delete()
        LicenseItemPlan.objects.create(
            import_item=import_item,
            license=license_obj,
            item_name=item_name,
            planning_rule=rule,
            planning_rule_version=rule.version,
            planning_rule_priority=rule.priority,
            planned_quantity=MAX_QUANTITY,
            planned_cif_fc=MAX_CIF,
            # This field is only a two-decimal historical snapshot; the
            # canonical Max price remains on the allotment below.
            unit_price=Decimal("8.82"),
            remaining_quantity=MAX_QUANTITY,
            remaining_cif_fc=MAX_CIF,
            allocation_provenance={"source": "managed_browser_seed", "canonical_unit_price": str(UNIT_PRICE)},
        )
        allotment, _ = AllotmentModel.objects.update_or_create(
            invoice=ALLOTMENT_INVOICE,
            defaults={
                "company": company,
                "item_name": item_name.name,
                "planning_target_item": item_name,
                "planning_mapping_status": "MAPPED",
                "planning_mapping_source": "managed_browser_seed",
                "required_quantity": Decimal("234.299"),
                "unit_value_per_unit": UNIT_PRICE,
                "exchange_rate": Decimal("1.000000"),
                "is_allotted": False,
            },
        )
        # The browser gate deliberately performs mutations.  Reset only its
        # own deterministic parent rows so rerunning the supported command
        # yields exactly the same authoritative fixture state.
        AllotmentItems.objects.filter(allotment=allotment).delete()

        queue_allotment, _ = AllotmentModel.objects.update_or_create(
            invoice=QUEUE_INVOICE,
            defaults={
                "company": company,
                "item_name": QUEUE_ITEM_NAME,
                "planning_target_item": queue_item_name,
                "planning_mapping_status": "MAPPED",
                "planning_mapping_source": "managed_browser_seed",
                "required_quantity": Decimal("1000.000"),
                "unit_value_per_unit": Decimal("10.000"),
                "exchange_rate": Decimal("1.000000"),
                "is_allotted": False,
            },
        )
        AllotmentItems.objects.filter(allotment=queue_allotment).delete()

        # Populate the other operational lists through their supported domain
        # models.  These are intentionally modest headers: browser checks need
        # genuine persisted records without fabricating financial calculations.
        boe, _ = BillOfEntryModel.objects.update_or_create(
            bill_of_entry_number=BOE_NUMBER,
            bill_of_entry_date=date.today(),
            defaults={
                "company": company,
                "port": port,
                "exchange_rate": Decimal("1.0000"),
                "product_name": item_name.name,
                "invoice_no": "E2E-BOE-INVOICE-2509",
                "invoice_date": date.today(),
                "planning_target_item": item_name,
                "planning_mapping_status": "MAPPED",
                "planning_mapping_source": "managed_browser_seed",
            },
        )
        boe.allotment.set([allotment])
        LicensePurchase.objects.update_or_create(
            license=license_obj,
            invoice_number=PURCHASE_INVOICE,
            defaults={
                "purchasing_entity": company,
                "supplier": counterparty,
                "invoice_date": date.today(),
                "mode": LicensePurchase.MODE_AMOUNT,
                "amount_source": LicensePurchase.SRC_CIF_INR,
                "cif_inr": Decimal("89283.10"),
                "markup_pct": Decimal("100.000000"),
                "amount_inr": Decimal("89283.10"),
            },
        )
        purchase_trade, _ = LicenseTrade.objects.update_or_create(
            direction=LicenseTrade.DIR_PURCHASE,
            from_company=counterparty,
            invoice_number=PURCHASE_INVOICE,
            defaults={
                "to_company": company,
                "invoice_date": date.today(),
                "license_type": LicenseTrade.LICENSE_TYPE_DFIA,
                "subtotal_amount": Decimal("89283.10"),
                "total_amount": Decimal("89283.10"),
                "remarks": "Managed browser purchase fixture",
            },
        )
        purchase_trade.boes.set([boe])
        # The ledger package needs the physical purchase document.  Written under MEDIA_ROOT,
        # which the e2e harness points at a throwaway directory.
        if not purchase_trade.purchase_invoice_copy:
            from pypdf import PdfWriter
            buffer = BytesIO()
            writer = PdfWriter()
            writer.add_blank_page(width=595, height=842)
            writer.write(buffer)
            purchase_trade.purchase_invoice_copy.save("e2e-browser-2509-purchase.pdf", ContentFile(buffer.getvalue()), save=True)
        purchase_line, created = LicenseTradeLine.objects.get_or_create(
            trade=purchase_trade, sr_number=import_item,
            defaults={
                "description": import_item.description,
                "mode": LicenseTradeLine.MODE_QTY,
                "qty_kg": Decimal("1.0000"),
                "rate_inr_per_kg": Decimal("89283.10"),
                "cif_inr": Decimal("89283.10"),
            },
        )
        if not created and purchase_line.amount_inr == 0:
            purchase_line.amount_inr = Decimal("89283.10")
            purchase_line.save(update_fields=["amount_inr"])
        # A licence with a purchase trade is a purchased licence: its opening balance is 0 and
        # the Financial balance is the purchase line's CIF credit.  Without cif_fc the balance
        # engine reports 0 and the licence drops out of every allocation candidate list.
        if purchase_line.cif_fc != AVAILABLE_CIF:
            LicenseTradeLine.objects.filter(pk=purchase_line.pk).update(cif_fc=AVAILABLE_CIF)
        license_obj.save()  # re-run the balance signal now that the purchase credit exists
        self.stdout.write(f"  → Purchase trade {purchase_trade.id} (type={purchase_trade.license_type}) with line {purchase_line.id}, amount={purchase_line.amount_inr}")

        # Verify trade was created correctly
        assert purchase_trade.license_type == "DFIA", f"Purchase trade has wrong type: {purchase_trade.license_type}"

        sale_trade, _ = LicenseTrade.objects.update_or_create(
            direction=LicenseTrade.DIR_SALE,
            to_company=counterparty,
            invoice_number=SALE_INVOICE,
            defaults={
                "from_company": company,
                "invoice_date": date.today(),
                "license_type": LicenseTrade.LICENSE_TYPE_DFIA,
                "subtotal_amount": Decimal("80359.10"),
                "total_amount": Decimal("80359.10"),
                "remarks": "Managed browser sale fixture",
            },
        )
        sale_trade.boes.set([boe])
        # An unclassified sale blocks package generation; "no qualifying final-party sale" is a
        # valid explicit classification and needs no sale document.
        if sale_trade.final_party_status != LicenseTrade.FINAL_PARTY_NOT_APPLICABLE:
            sale_trade.final_party_status = LicenseTrade.FINAL_PARTY_NOT_APPLICABLE
            sale_trade.save(update_fields=["final_party_status"])
        sale_line, created = LicenseTradeLine.objects.get_or_create(
            trade=sale_trade, sr_number=import_item,
            defaults={
                "description": import_item.description,
                "mode": LicenseTradeLine.MODE_QTY,
                "qty_kg": Decimal("1.0000"),
                "rate_inr_per_kg": Decimal("80359.10"),
                "cif_inr": Decimal("80359.10"),
            },
        )
        if not created and sale_line.amount_inr == 0:
            sale_line.amount_inr = Decimal("80359.10")
            sale_line.save(update_fields=["amount_inr"])
        self.stdout.write(f"  → Sale trade {sale_trade.id} with line {sale_line.id}, amount={sale_line.amount_inr}")

        # Twenty-six independently eligible positions make the browser test prove
        # the real server-backed 25-row queue and its 26th-item refill.
        for offset in range(QUEUE_LICENSE_COUNT):
            queue_license_id = QUEUE_LICENSE_START + offset
            queue_license_number = f"3411009{offset + 1:03d}"
            queue_license, _ = LicenseDetailsModel.objects.get_or_create(
                pk=queue_license_id,
                defaults={
                    "license_number": queue_license_number,
                    "license_date": date.today() - timedelta(days=30),
                    "license_expiry_date": date.today() + timedelta(days=365),
                    "exporter": company,
                    "scheme_code": scheme,
                    "notification_number": notification,
                    "port": port,
                },
            )
            if queue_license.license_number != queue_license_number:
                raise CommandError(f"Queue licence id {queue_license_id} is occupied by another licence.")
            queue_license.license_date = date.today() - timedelta(days=30)
            queue_license.license_expiry_date = date.today() + timedelta(days=365)
            queue_license.exporter = company
            queue_license.scheme_code = scheme
            queue_license.notification_number = notification
            queue_license.port = port
            queue_license.purchase_status = purchase_status
            queue_license.save(update_fields=[
                "license_date", "license_expiry_date", "exporter", "scheme_code",
                "notification_number", "port", "purchase_status",
            ])
            LicenseExportItemModel.objects.update_or_create(
                license=queue_license,
                description=f"{QUEUE_ITEM_NAME} credit {offset + 1}",
                defaults={
                    "item": queue_item_name,
                    "norm_class": sion,
                    "net_quantity": QUEUE_POSITION_QUANTITY,
                    "cif_fc": QUEUE_POSITION_CIF,
                },
            )
            queue_import, _ = LicenseImportItemsModel.objects.update_or_create(
                license=queue_license,
                serial_number=1,
                defaults={
                    "description": QUEUE_ITEM_NAME,
                    "quantity": QUEUE_POSITION_QUANTITY,
                    "available_quantity": QUEUE_POSITION_QUANTITY,
                    "cif_fc": QUEUE_POSITION_CIF,
                },
            )
            queue_import.items.set([queue_item_name])
            LicenseBalance.objects.update_or_create(
                license=queue_license,
                defaults={"balance_cif": QUEUE_POSITION_CIF},
            )
            LicenseItemPlan.objects.filter(import_item=queue_import).delete()
            LicenseItemPlan.objects.create(
                import_item=queue_import,
                license=queue_license,
                item_name=queue_item_name,
                planning_rule=queue_rule,
                planning_rule_version=queue_rule.version,
                planning_rule_priority=queue_rule.priority,
                planned_quantity=QUEUE_POSITION_QUANTITY,
                planned_cif_fc=QUEUE_POSITION_CIF,
                unit_price=Decimal("10.000"),
                remaining_quantity=QUEUE_POSITION_QUANTITY,
                remaining_cif_fc=QUEUE_POSITION_CIF,
                allocation_provenance={"source": "managed_browser_seed"},
            )
        report_item_name = _get_or_report_conflict(
            ItemNameModel,
            {"name": REPORT_ITEM_NAME},
            {"sion_norm_class": sion, "display_order": 3},
            "report item",
        )
        report_item_name.norms.add(sion)
        report_license, _ = LicenseDetailsModel.objects.get_or_create(
            pk=REPORT_LICENSE_ID,
            defaults={"license_number": REPORT_LICENSE_NUMBER, "exporter": company, "port": port,
                      "license_date": date.today() - timedelta(days=30),
                      "license_expiry_date": date.today() + timedelta(days=365)},
        )
        if report_license.license_number != REPORT_LICENSE_NUMBER:
            raise CommandError(f"Report licence id {REPORT_LICENSE_ID} is occupied by another licence.")
        report_license.license_date = date.today() - timedelta(days=30)
        report_license.license_expiry_date = date.today() + timedelta(days=365)
        report_license.exporter = company
        report_license.scheme_code = scheme
        report_license.notification_number = notification
        report_license.port = port
        report_license.purchase_status = purchase_status
        report_license.save(update_fields=[
            "license_date", "license_expiry_date", "exporter", "scheme_code",
            "notification_number", "port", "purchase_status",
        ])
        LicenseExportItemModel.objects.update_or_create(
            license=report_license,
            description="E2E report credit",
            defaults={"item": report_item_name, "norm_class": sion, "net_quantity": REPORT_QUANTITY, "cif_fc": REPORT_CIF},
        )
        report_import, _ = LicenseImportItemsModel.objects.update_or_create(
            license=report_license,
            serial_number=1,
            defaults={
                "description": REPORT_ITEM_NAME,
                "quantity": REPORT_QUANTITY,
                "available_quantity": REPORT_QUANTITY,
                "cif_fc": REPORT_CIF,
            },
        )
        report_import.items.set([report_item_name])
        LicenseBalance.objects.update_or_create(license=report_license, defaults={"balance_cif": REPORT_CIF})
        # Source writes can register post-commit callbacks.  Drain durable
        # work only after those callbacks have completed, using the real worker
        # so source/applied generations and the completed audit agree.
        transaction.on_commit(lambda license_id=license_obj.pk: self._drain_replans(license_id))

        # Verify the license can be found by the ledger query
        trades = LicenseTrade.objects.filter(license_type="DFIA")
        license_ids = trades.values_list("lines__sr_number__license_id", flat=True).distinct()
        if license_obj.pk in license_ids:
            self.stdout.write(self.style.SUCCESS("✓ License found in ledger query"))
        else:
            self.stdout.write(self.style.WARNING(f"✗ License {license_obj.pk} NOT found in ledger query"))
            self.stdout.write(f"  Found license IDs: {list(license_ids)}")
            self.stdout.write(f"  Total DFIA trades: {trades.count()}")
            for trade in trades:
                self.stdout.write(f"    Trade {trade.id}: {trade.direction} {trade.invoice_number}, lines={trade.lines.count()}")

        self.stdout.write(self.style.SUCCESS(
            f"Seeded licence {LICENSE_NUMBER} (id={license_obj.pk}), allotment={allotment.pk}, "
            f"queue_allotment={queue_allotment.pk}, queue_licences={QUEUE_LICENSE_COUNT}, "
            f"max={MAX_QUANTITY}/{MAX_CIF}."
        ))
