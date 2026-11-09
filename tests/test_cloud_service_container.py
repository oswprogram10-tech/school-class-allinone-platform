"""Cloud service composition stays lazy, process-scoped, and injectable."""
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import MagicMock, patch

from cloud.service_container import CloudServices


class CloudServiceContainerTests(TestCase):
    def test_injected_identity_and_inquiry_services_are_preserved(self):
        identity = object()
        inquiry = object()
        services = CloudServices(object(), identity_service=identity, inquiry_service=inquiry)

        self.assertIs(services.identity(), identity)
        self.assertIs(services.inquiry(), inquiry)

    def test_lazy_identity_is_created_once_under_concurrent_requests(self):
        settings = object()
        identity = object()
        services = CloudServices(settings)
        with patch("cloud.identity.IdentityService", return_value=identity) as constructor:
            with ThreadPoolExecutor(max_workers=12) as executor:
                values = list(executor.map(lambda _: services.identity(), range(36)))

        self.assertTrue(all(value is identity for value in values))
        constructor.assert_called_once_with(settings)

    def test_retention_cleanup_recovery_runs_on_each_service_access(self):
        identity = object()
        assessment = object()
        materials = MagicMock()
        services = CloudServices(object(), identity_service=identity)
        with patch("cloud.assessment_data.AssessmentDataService", return_value=assessment) as assessment_constructor:
            with patch("cloud.evaluation_materials.EvaluationMaterialsService", return_value=materials) as materials_constructor:
                first = services.evaluation_materials()
                second = services.evaluation_materials()

        self.assertIs(first, second)
        assessment_constructor.assert_called_once_with(identity, notification_provider=services.notifications)
        materials_constructor.assert_called_once_with(identity, assessment)
        self.assertEqual(materials.recover_pending_retention_deletions.call_count, 2)
