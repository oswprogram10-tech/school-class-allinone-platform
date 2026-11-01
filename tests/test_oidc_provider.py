import unittest

from cloud.identity import IdentityError, IdentityService
from cloud.oidc_provider import _claims_for


class OidcProviderSyntheticTests(unittest.TestCase):
    def setUp(self):
        self.teacher = {
            "id": "synthetic-teacher", "name": "합성 교사", "role": "teacher",
            "membership_status": "active", "school_id": "synthetic-school",
        }

    def test_active_teacher_is_mapped_to_b22_only_without_extra_claims(self):
        claims = _claims_for(self.teacher, "b22")
        self.assertEqual(claims, {
            "sub": "synthetic-teacher", "name": "합성 교사", "role": "teacher",
            "school_id": "synthetic-school",
        })
        with self.assertRaises(IdentityError) as denied:
            _claims_for(self.teacher, "b21")
        self.assertEqual(denied.exception.code, "OIDC_ROLE_NOT_ALLOWED")

    def test_role_boundaries_are_enforced(self):
        admin = {"id": "synthetic-admin", "name": "합성 관리자", "role": "school_admin", "school_id": "synthetic-school"}
        student = {"id": "synthetic-student", "name": "합성 학생", "role": "student", "school_id": "synthetic-school"}
        self.assertEqual(_claims_for(admin, "b21")["role"], "school_admin")
        self.assertEqual(_claims_for(student, "b22")["role"], "student")
        for profile, app in ((admin, "b22"), (student, "b21")):
            with self.assertRaises(IdentityError) as denied:
                _claims_for(profile, app)
            self.assertEqual(denied.exception.code, "OIDC_ROLE_NOT_ALLOWED")

    def test_teacher_needs_active_school_membership(self):
        inactive = {**self.teacher, "membership_status": "pending"}
        missing_school = {key: value for key, value in self.teacher.items() if key != "school_id"}
        for profile in (inactive, missing_school):
            with self.assertRaises(IdentityError):
                _claims_for(profile, "b22")

    def test_cloud_cookie_is_lax_and_emulator_cookie_stays_strict(self):
        cloud_cookie = IdentityService.cookie_header("synthetic-session", secure=True)
        local_cookie = IdentityService.cookie_header("synthetic-session", secure=False)
        self.assertIn("; Path=/; HttpOnly; SameSite=Lax; Secure", cloud_cookie)
        self.assertIn("; Path=/; HttpOnly; SameSite=Strict", local_cookie)
        self.assertNotIn("Secure", local_cookie)


if __name__ == "__main__":
    unittest.main()
