"""Image/traffic-bound release checks; no approval or identity is manufactured."""
import json
import subprocess
import time

from scripts import firebase_deploy as deploy

GCLOUD = r"C:\Users\oswtv\AppData\Local\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd"


class GcloudClient(deploy.Client):
    """Use the owner's existing gcloud login; never print or persist credentials."""
    def access_token(self):
        if self.token and time.time() < self.token_expires_at - 120:
            return self.token
        result = subprocess.run([GCLOUD, "auth", "print-access-token", "--account=oswprogram10@gmail.com"],
                                capture_output=True, text=True, timeout=45)
        if result.returncode or not result.stdout.strip():
            raise RuntimeError("Google Cloud login unavailable")
        self.token, self.token_expires_at = result.stdout.strip(), time.time() + 3000
        return self.token


SERVICE_PATH = f"/v2/projects/{deploy.PROJECT}/locations/{deploy.REGION}/services/{deploy.SERVICE}"


def checked_runtime(client, image, active=False):
    service = client.request("run.googleapis.com", SERVICE_PATH)
    traffic = [row for row in service.get("trafficStatuses", []) if row.get("percent", 0)]
    if service.get("reconciling") or len(traffic) != 1 or traffic[0].get("percent") != 100:
        raise RuntimeError("Verification requires a settled single 100% revision")
    name = traffic[0].get("revision", "")
    if name.startswith(deploy.SERVICE + "-") and "/" not in name:
        name = SERVICE_PATH.removeprefix("/v2/") + "/revisions/" + name
    if not name.startswith(SERVICE_PATH.removeprefix("/v2/") + "/revisions/"):
        raise RuntimeError("Resolved traffic revision is missing")
    revision = client.request("run.googleapis.com", "/v2/" + name)
    container = revision["containers"][0]
    env = {row["name"]: row.get("value") for row in container.get("env", [])}
    if (container.get("image") != image or "@sha256:" not in image
            or env.get("THINKGROW_TEACHER_SIGNUP_MODE") != "school_approval"
            or env.get("THINKGROW_SERVICE_STATE") != ("active" if active else "maintenance")
            or env.get("THINKGROW_PRODUCTION_VERIFIED") != ("1" if active else "0")):
        raise RuntimeError("Image, signup mode or maintenance state differs from verification target")
    return name


def route(client, revision):
    if not revision.startswith(f"projects/{deploy.PROJECT}/locations/{deploy.REGION}/services/{deploy.SERVICE}/revisions/"):
        raise RuntimeError("Traffic target is outside the teacher service")
    op = client.request("run.googleapis.com", SERVICE_PATH + "?updateMask=traffic", "PATCH", {
        "traffic": [{"type": "TRAFFIC_TARGET_ALLOCATION_TYPE_REVISION", "revision": revision.rsplit("/", 1)[-1], "percent": 100}]})
    try:
        client.wait("run.googleapis.com", op["name"], "v2")
    except deploy.CloudError:
        # A failed latest revision can make a traffic-only rollback operation
        # report that failure even after traffic has returned to a healthy one.
        service=client.request("run.googleapis.com",SERVICE_PATH)
        rows=[row for row in service.get('trafficStatuses',[]) if row.get('percent',0)]
        target=client.request('run.googleapis.com','/v2/'+revision)
        healthy=any(row.get('type')=='Ready' and row.get('state')=='CONDITION_SUCCEEDED' for row in target.get('conditions',[]))
        if (service.get('reconciling') or len(rows)!=1 or rows[0].get('percent')!=100 or
                rows[0].get('revision') not in {revision,revision.rsplit('/',1)[-1]} or not healthy):
            raise


def mark_prechecks(image, revision):
    state = deploy.load_state()
    if state.get("image") != image:
        raise RuntimeError("Local build changed during verification")
    state.update(verified_image=image, hosting_verified_image=image,
                 live_onboarding_verified=True, live_hosting_verified=True,
                 live_active_verified=False, live_session_api_revocation_verified=False,
                 school_signup_verified_revision=revision, school_signup_cleanup_pending=True)
    deploy.save_state(state)


def activate(client, image):
    # The existing deployment guard still checks Auth revocation and both image proofs.
    deploy.deploy(client, activate=True)
    service = client.request("run.googleapis.com", SERVICE_PATH)
    # A zero-traffic revision may be Ready but retired; latestReadyRevision can
    # still name the old maintenance revision. Validate the newly created one.
    target = service.get("latestCreatedRevision", "")
    prefix = SERVICE_PATH.removeprefix("/v2/") + "/revisions/"
    if not target.startswith(prefix):
        raise RuntimeError("New activation revision is missing")
    revision = client.request("run.googleapis.com", "/v2/" + target)
    container = revision["containers"][0]
    env = {row["name"]: row.get("value") for row in container.get("env", [])}
    if (container.get("image") != image or env.get("THINKGROW_TEACHER_SIGNUP_MODE") != "school_approval"
            or env.get("THINKGROW_SERVICE_STATE") != "active" or env.get("THINKGROW_PRODUCTION_VERIFIED") != "1"):
        raise RuntimeError("Created revision does not match the verified activation")
    route(client, target)
    verified = checked_runtime(client, image, active=True)
    if verified != target:
        raise RuntimeError("Active traffic differs from created revision")
    state = deploy.load_state()
    state.update(ready_revision=target)
    deploy.save_state(state)
    return verified


def finish(image, revision, active):
    state = deploy.load_state()
    if state.get("image") != image:
        raise RuntimeError("Build changed before verified cleanup")
    state.update(verified_image=image, hosting_verified_image=image,
                 live_onboarding_verified=True, live_hosting_verified=True,
                 school_signup_cleanup_pending=False, school_signup_verified_revision=revision,
                 live_active_verified=active, live_session_api_revocation_verified=active,
                 production_ready=active)
    if active:
        state.update(live_active_verified=True, live_session_api_revocation_verified=True,
                     service_state="active", production_ready=True)
    deploy.save_state(state)


def invalidate():
    state = deploy.load_state()
    for key in ("live_onboarding_verified", "live_hosting_verified", "live_active_verified",
                "live_session_api_revocation_verified", "production_ready"):
        state[key] = False
    deploy.save_state(state)
