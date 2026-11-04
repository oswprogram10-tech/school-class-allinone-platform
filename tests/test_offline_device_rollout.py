import io
import base64
import hashlib
import json
import tarfile
import unittest
from unittest.mock import Mock
from scripts.offline_device_rollout import existing_receipt, archive_source, source_environment, rollout_environment, main_fingerprint, reuse_issuer, checked_update_anchor, RUNTIME

class RolloutBoundaryTests(unittest.TestCase):
    def test_reviewed_main_update_requires_exact_pinned_revision(self):
        service=self.main();state={'main_config_sha256':'previously-verified-deployment'}
        revision='projects/schoolclassscorecheck/locations/us-central1/services/think-grow-api/revisions/think-grow-api-synthetic'
        service['trafficStatuses']=[{'revision':revision,'percent':100}]
        with self.assertRaises(RuntimeError):checked_update_anchor(state,service)
        with self.assertRaises(RuntimeError):checked_update_anchor(state,service,'wrong-revision')
        self.assertEqual(checked_update_anchor(state,service,revision),main_fingerprint(service))
    def test_update_preserves_dedicated_config_when_main_latest_template_is_maintenance(self):
        dedicated=self.main();dedicated['labels']={'managed-by':'thinkgrow-offline-device'}
        client=Mock();client.request.return_value=dedicated
        main=self.main();main['template']['containers'][0]['env'][0]['value']='maintenance'
        self.assertEqual(rollout_environment(client,main,True),source_environment(dedicated))
        dedicated['labels']={}
        with self.assertRaises(RuntimeError):rollout_environment(client,main,True)
    def test_update_reuses_only_verified_active_public_issuer_metadata(self):
        raw=bytes([42])*32
        policy={"credential_signing_key_ids":["test-issuer"],"credential_keys":{"test-issuer":base64.b64encode(raw).decode()}}
        state={"credential_key_id":"test-issuer","verified":True,"secret_version":"1"}
        metadata=reuse_issuer(policy,state)
        self.assertEqual(metadata["fingerprint"],hashlib.sha256(raw).hexdigest())
        for changed in ({**state,"verified":False},{**state,"secret_version":None},{**state,"credential_key_id":"foreign"}):
            with self.assertRaises(RuntimeError):reuse_issuer(policy,changed)
    def main(self):
        return {"template":{"serviceAccount":RUNTIME,"containers":[{"env":[
            {"name":"THINKGROW_SERVICE_STATE","value":"active"},
            {"name":"THINKGROW_PRODUCTION_VERIFIED","value":"1"},
            {"name":"THINKGROW_PUBLIC_ORIGIN","value":"https://school.example"},
            {"name":"THINKGROW_SECRET_MASTER_KEY","valueSource":{"secretKeyRef":{"secret":"synthetic-master","version":"1"}}},
            {"name":"OTHER_PRIVATE_KEY","value":"must-not-copy"}]}]},"traffic":[],"latestReadyRevision":"synthetic"}
    def test_source_archive_is_deterministic_and_has_no_site_or_keys(self):
        first,count=archive_source();second,_=archive_source();self.assertEqual(first,second)
        with tarfile.open(fileobj=io.BytesIO(first),mode="r:gz") as tar:
            names=tar.getnames();self.assertEqual(len(names),count)
            self.assertIn("cloud/offline_api_server.py",names)
            self.assertIn("cloud/Dockerfile.offline",names)
            for name in names:
                self.assertTrue(name==".dockerignore" or name in {"cloud/Dockerfile.offline","cloud/requirements-offline.txt"} or (name.startswith("cloud/") and name.count("/")==1 and name.endswith(".py")))
    def test_environment_uses_only_allowlist_and_secret_reference(self):
        before=self.main();env=source_environment(before)
        self.assertNotIn("OTHER_PRIVATE_KEY",{e["name"] for e in env})
        self.assertNotIn("THINKGROW_SERVICE_STATE",{e["name"] for e in env})
        self.assertTrue(next(e for e in env if e["name"]=="THINKGROW_SECRET_MASTER_KEY")["valueSource"])
        self.assertEqual(before,self.main())
    def test_plaintext_master_and_unverified_source_are_rejected(self):
        before=self.main();before["template"]["containers"][0]["env"][3]={"name":"THINKGROW_SECRET_MASTER_KEY","value":"never-copy"}
        with self.assertRaises(RuntimeError):source_environment(before)
        before=self.main();before["template"]["containers"][0]["env"][1]["value"]="0"
        with self.assertRaises(RuntimeError):source_environment(before)
    def test_main_fingerprint_detects_traffic_and_template_change(self):
        before=self.main();fingerprint=main_fingerprint(before)
        before["traffic"]=[{"percent":100,"revision":"changed"}]
        self.assertNotEqual(fingerprint,main_fingerprint(before))
    def test_update_carries_deployed_receipt_key_or_refuses_partial_config(self):
        service={'template':{'containers':[{'env':[]}]}}
        self.assertIsNone(existing_receipt(service))
        env=service['template']['containers'][0]['env']
        env.append({'name':'THINKGROW_OFFLINE_RECEIPT_KEY_ID','value':'offline-receipt-test'})
        with self.assertRaises(RuntimeError):existing_receipt(service)
        env.append({'name':'THINKGROW_OFFLINE_RECEIPT_KEY','valueSource':{'secretKeyRef':{'secret':'thinkgrow-offline-receipt-test','version':'3'}}})
        self.assertEqual(existing_receipt(service),('projects/schoolclassscorecheck/secrets/thinkgrow-offline-receipt-test','offline-receipt-test','3'))
        env[1]={'name':'THINKGROW_OFFLINE_RECEIPT_KEY','value':'plaintext'}
        with self.assertRaises(RuntimeError):existing_receipt(service)
if __name__=="__main__":unittest.main()
