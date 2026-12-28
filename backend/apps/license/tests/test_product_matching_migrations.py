"""The product mapping migrations retain other tables through a schema round trip."""
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

NEW_TABLES = {"license_itempivotsnapshot",  # 0088
              "license_productmatchdecision", "license_productmatchingjob", "license_producttextembedding", "license_productmatchsuggestion",
              # 0060 product intelligence registry
              "license_productalias", "license_productinteldataset", "license_productintelmodel", "license_productintelauditevent",
              "license_productmatchselection", "license_mappingchange",
              # 0064 import description mappings
              "license_importdescriptionmapping", "license_importdescriptionmapping_items", "license_importdescriptionmappingversion",
              "license_importitemdescriptionmapping",
              # 0065 BOE / allotment source name mappings
              "license_sourcenamemapping", "license_sourcenamemappingversion", "license_sourcenamemappingrecord",
              # 0066 licence import item name overrides
              "license_importitemnameoverride",
              # 0067 global Description + HSN approvals
              "license_importitemmappingapproval", "license_importitemmappingapprovalversion",
              # 0068 additional approved names and 0070 operational confirmation history
              "license_importitemmappingapprovalitem", "license_productidentificationconfirmation",
              # 0073 norm-specific exact approvals
              "license_normimportapproval",
              # Later allocation and planning tables are also removed when
              # this round-trip returns the licence app to migration 0057.
              "license_allocationdetail", "license_allocationdetailboeutilisation",
              "license_allocationpriceband", "license_allocationrun", "license_allocationtarget",
              "license_importitemgroup", "license_importitemgroupmember",
              "license_licenceallocationconfiguration", "license_planninggroup",
              "license_planninggroupconfirmation", "license_planninggroupitem",
              "license_planninggroupversion",
              # Global planning jobs and the incentive scrip ledger depend on later licence migrations.
              "license_globalplanningjob", "license_globalplanningjobitem",
              "incentives_scripledgerentry"}
SOURCE_TABLE = "license_licenseimportitemsmodel"
SOURCE_FIELDS = {"mapping_reapproval_required", "mapping_source_revision", "legacy_mapping_version_id", "confirmed_norm_parent_id"}


class ProductMatchingMigrationRoundTripTests(TransactionTestCase):
    def _tables(self):
        return set(connection.introspection.table_names())

    def _source_columns(self):
        with connection.cursor() as cursor:
            return {field.name for field in connection.introspection.get_table_description(cursor, SOURCE_TABLE)}

    def _migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([("license", target)])

    def _migrate_all_forward(self):
        # Apps that depend on later licence migrations are unapplied by the rollback too.
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_backwards_and_forwards_round_trip(self):
        latest, = MigrationExecutor(connection).loader.graph.leaf_nodes("license")
        before = self._tables()
        columns_before = self._source_columns()
        assert NEW_TABLES <= before
        assert SOURCE_FIELDS <= columns_before
        try:
            self._migrate("0057_licensebalance_balance_cif_signed")
            after_back = self._tables()
            assert not (NEW_TABLES & after_back)
            assert after_back == before - NEW_TABLES
            assert self._source_columns() == columns_before - SOURCE_FIELDS
            self._migrate_all_forward()
            assert self._tables() == before
            assert self._source_columns() == columns_before
            self._migrate_all_forward()  # idempotent re-run
            assert self._tables() == before
        finally:
            self._migrate_all_forward()
