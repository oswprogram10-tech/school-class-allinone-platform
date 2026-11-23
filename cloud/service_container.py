"""Lazy composition root for Cloud Run application services.

HTTP routes depend on these providers instead of constructing data services
inside the request-handler factory. Instances remain process-scoped and lazy.
"""
import os
import threading


class CloudServices:
    """Create one lazily initialized instance of each cloud service."""

    def __init__(self, settings, identity_service=None, inquiry_service=None):
        self.settings = settings
        self._lock = threading.RLock()
        self._offline_devices = None
        self._offline_roles = None
        self._identity = identity_service
        self._account_setup = None
        self._teacher_tools = None
        self._learning = None
        self._backups = None
        self._engines = None
        self._classroom_data = None
        self._assessment_data = None
        self._curriculum_data = None
        self._evaluation_materials = None
        self._vote = None
        self._game = None
        self._inquiry = inquiry_service
        self._tasks_announcements = None
        self._notifications = None
        self._direct_migration = None
        self._classroom_toolkit = None
        self._classroom_diagnostics = None
        self._growth_timeline = None
        self._ai_authoring = None
        self._game_content = None
        self._network_diagnostics = None
        self._server_game = None
        self._server_game_state = None
        self._guardian_portal = None
        self._guardian_engagement = None
        self._attendance = None
        self._guardian_school_life = None
        self._school_admin = None
        self._school_admin_provisioning = None
        self._school_admin_teachers = None
        self._external_links = None
        self._class_materials = None
        self._game_content_shares = None

    def _get(self, attribute, factory):
        value = getattr(self, attribute)
        if value is None:
            with self._lock:
                value = getattr(self, attribute)
                if value is None:
                    value = factory()
                    setattr(self, attribute, value)
        return value

    def cover_drop(self, kind, share_id):
        """Erase a marketplace cover when its material is withdrawn (MKCOVER).

        The services that withdraw materials call this hook; they ignore any failure.
        """
        from .marketplace_covers import MarketplaceCovers
        MarketplaceCovers(self.identity().db, self.class_materials()).drop(kind, share_id)

    def identity(self):
        def create():
            from .identity import IdentityService
            return IdentityService(self.settings)
        return self._get("_identity", create)

    def offline_devices(self):
        def create():
            from .offline_devices import OfflineDeviceService
            return OfflineDeviceService(self.identity(), self.assessment_data, self.guardian_portal, self.account_setup)
        return self._get("_offline_devices", create)

    def offline_roles(self):
        def create():
            from .offline_roles import OfflineRoleService
            from .marketplace import MarketplaceService
            return OfflineRoleService(self.offline_devices(), self.guardian_engagement, self.game,
                    lambda: MarketplaceService(self.learning(), self.game(), self.server_game, class_materials_service=self.class_materials()))
        return self._get("_offline_roles", create)

    def account_setup(self):
        def create():
            from .account_setup import AccountSetupService
            return AccountSetupService(self.identity(), self.evaluation_materials)
        return self._get("_account_setup", create)

    def network_diagnostics(self):
        def create():
            from .network_diagnostics import NetworkDiagnosticsService
            return NetworkDiagnosticsService(self.identity())
        return self._get("_network_diagnostics", create)

    def teacher_tools(self):
        def create():
            from .teacher_tools import TeacherToolsService
            return TeacherToolsService(self.identity())
        return self._get("_teacher_tools", create)

    def learning(self):
        def create():
            from .learning_extensions import LearningExtensionsService
            service = LearningExtensionsService(
                self.identity(), self.assessment_data(), self.evaluation_materials(),
                self.curriculum_data(), self.classroom_data(), self.backups(),
                game_service_provider=lambda: self.game(),
                server_game_service_provider=lambda: self.server_game(),
                inquiry_service_provider=lambda: self.inquiry(),
            )
            service.cover_drop = self.cover_drop
            return service
        return self._get("_learning", create)

    def backups(self):
        def create():
            from .backup_service import BackupService
            return BackupService(self.identity(), self.evaluation_materials())
        return self._get("_backups", create)

    def engines(self):
        def create():
            from .engine_bridge import EngineBridge
            try:
                materials = self.evaluation_materials()
            except Exception:
                materials = None
            return EngineBridge(self.identity(), self.game(), materials)
        return self._get("_engines", create)

    def classroom_data(self):
        def create():
            from .classroom_data import ClassroomDataService
            return ClassroomDataService(self.identity())
        return self._get("_classroom_data", create)

    def assessment_data(self):
        def create():
            from .assessment_data import AssessmentDataService
            return AssessmentDataService(self.identity(), notification_provider=self.notifications)
        return self._get("_assessment_data", create)

    def curriculum_data(self):
        def create():
            from .curriculum_data import CurriculumDataService
            return CurriculumDataService(self.identity())
        return self._get("_curriculum_data", create)

    def evaluation_materials(self):
        def create():
            from .evaluation_materials import EvaluationMaterialsService
            return EvaluationMaterialsService(self.identity(), self.assessment_data())

        service = self._get("_evaluation_materials", create)
        # A previous process may have stopped after committing Firestore but
        # before deleting Storage blobs; retry before serving the API.
        service.recover_pending_retention_deletions()
        return service

    def vote(self):
        def create():
            from .vote_service import VoteService
            return VoteService(self.identity())
        return self._get("_vote", create)

    def game(self):
        def create():
            from .game_service import GameService
            service = GameService(self.identity())
            service.cover_drop = self.cover_drop
            return service
        return self._get("_game", create)

    def game_content(self):
        def create():
            from .game_content import GameContentService
            return GameContentService(self.identity(), self.assessment_data(), self.game())
        return self._get("_game_content", create)

    def inquiry(self):
        def create():
            from .inquiry_service import CloudInquiryService
            return CloudInquiryService(self.identity(), self.assessment_data())
        return self._get("_inquiry", create)

    def tasks_announcements(self):
        def create():
            from .tasks_announcements import TasksAnnouncementsService
            return TasksAnnouncementsService(self.identity(), self.classroom_data(),
                                             notification_provider=self.notifications)
        return self._get("_tasks_announcements", create)

    def notifications(self):
        def create():
            from .notifications import NotificationService
            return NotificationService(self.identity())
        return self._get("_notifications", create)

    def classroom_toolkit(self):
        def create():
            from .classroom_toolkit import ClassroomToolkitService
            return ClassroomToolkitService(self.identity(), self.classroom_data())
        return self._get("_classroom_toolkit", create)

    def classroom_diagnostics(self):
        def create():
            from .classroom_diagnostics import ClassroomDiagnosticsService
            return ClassroomDiagnosticsService(self.identity())
        return self._get("_classroom_diagnostics", create)

    def growth_timeline(self):
        def create():
            from .growth_timeline import GrowthTimelineService
            return GrowthTimelineService(self.identity(), self.assessment_data(), self.classroom_data())
        return self._get("_growth_timeline", create)

    def ai_authoring(self):
        def create():
            from .ai_authoring import AIAuthoringService
            return AIAuthoringService(
                self.identity(), self.curriculum_data(), self.assessment_data(), self.evaluation_materials()
            )
        return self._get("_ai_authoring", create)

    def server_game(self):
        def create():
            from .server_game_service import ServerGameService
            from .server_game_cloud import ServerGameCloudClient
            source_bucket = self.game().bucket
            build_bucket_name = os.environ.get("THINKGROW_SERVER_GAME_BUILD_BUCKET", "").strip()
            build_bucket = None
            if (source_bucket and build_bucket_name
                    and build_bucket_name != getattr(source_bucket, "name", "")):
                build_bucket = source_bucket.client.bucket(build_bucket_name)
            service = ServerGameService(self.identity().db, source_bucket, identity=self.identity(),
                                        build_bucket=build_bucket,
                                        cloud_client=ServerGameCloudClient.from_environment(self.settings.project_id))
            service.cover_drop = self.cover_drop
            return service
        return self._get("_server_game", create)

    def server_game_state(self):
        """State keeping for server games (GAME-V3). Same bucket as engine checkpoints."""
        def create():
            from .server_game_state import ServerGameStateService
            server_game = self.server_game()
            try:
                bucket = self.evaluation_materials().bucket
            except Exception:
                bucket = getattr(self.game(), "bucket", None)
            return ServerGameStateService(self.identity().db, bucket, identity=self.identity(),
                                          secret_provider=server_game._get_session_secret,
                                          enabled_provider=server_game._is_server_games_enabled)
        return self._get("_server_game_state", create)

    def game_content_shares(self):
        """Teacher-to-teacher game content sharing (GAME-S1). Same bucket as server game state."""
        def create():
            from .game_content_shares import GameContentShareService
            try:
                bucket = self.evaluation_materials().bucket
            except Exception:
                bucket = getattr(self.game(), "bucket", None)
            service = GameContentShareService(self.identity().db, bucket, identity=self.identity())
            service.cover_drop = self.cover_drop
            return service
        return self._get("_game_content_shares", create)

    def guardian_portal(self):
        def create():
            from .guardian_portal import GuardianPortalService
            return GuardianPortalService(self.identity(), self.evaluation_materials())
        return self._get("_guardian_portal", create)

    def guardian_engagement(self):
        def create():
            from .guardian_engagement import GuardianEngagementService
            return GuardianEngagementService(
                self.identity(), self.guardian_portal(),
                evaluation_materials_provider=self.evaluation_materials,
                notification_provider=self.notifications)
        return self._get("_guardian_engagement", create)

    def guardian_school_life(self):
        def create():
            from .guardian_school_life import GuardianSchoolLifeService
            return GuardianSchoolLifeService(self.identity(), self.guardian_engagement(), self.attendance())
        return self._get("_guardian_school_life", create)

    def attendance(self):
        def create():
            from .attendance import AttendanceService
            return AttendanceService(self.identity())
        return self._get("_attendance", create)

    def school_admin(self):
        def create():
            from .school_admin import SchoolAdminDashboardService
            return SchoolAdminDashboardService(self.identity())
        return self._get("_school_admin", create)

    def school_admin_teachers(self):
        def create():
            from .school_admin_teachers import SchoolAdminTeacherService
            return SchoolAdminTeacherService(self.identity())
        return self._get("_school_admin_teachers", create)

    def school_admin_provisioning(self):
        def create():
            from .school_admin import SchoolAdminProvisioningService
            return SchoolAdminProvisioningService(self.identity())
        return self._get("_school_admin_provisioning", create)

    def external_links(self):
        def create():
            from .external_links import ExternalLinkService
            return ExternalLinkService(self.identity())
        return self._get("_external_links", create)

    def direct_migration(self):
        def create():
            from .direct_migration import DirectMigrationService
            return DirectMigrationService(self.identity(), self.classroom_data(),
                                          self.assessment_data(), self.evaluation_materials())
        return self._get("_direct_migration", create)

    def class_materials(self):
        def create():
            from .class_materials import ClassMaterialsService
            source_bucket = getattr(self.game(), "bucket", None)
            service = ClassMaterialsService(self.identity().db, bucket=source_bucket, identity=self.identity())
            service.cover_drop = self.cover_drop
            return service
        return self._get("_class_materials", create)
