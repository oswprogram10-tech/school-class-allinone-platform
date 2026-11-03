import unittest
from unittest.mock import Mock
from scripts import firebase_deploy as deploy,school_signup_release as gate


class RollbackTests(unittest.TestCase):
    def test_failed_latest_revision_does_not_hide_verified_healthy_rollback(self):
        revision=gate.SERVICE_PATH.removeprefix('/v2/')+'/revisions/known-good'
        client=Mock();client.wait.side_effect=deploy.CloudError(9,'latest candidate failed')
        client.request.side_effect=[{'name':'rollback-operation'},
            {'trafficStatuses':[{'revision':'known-good','percent':100}]},
            {'conditions':[{'type':'Ready','state':'CONDITION_SUCCEEDED'}]}]
        gate.route(client,revision)

    def test_error_is_preserved_when_traffic_did_not_restore(self):
        revision=gate.SERVICE_PATH.removeprefix('/v2/')+'/revisions/known-good'
        client=Mock();client.wait.side_effect=deploy.CloudError(9,'candidate failed')
        client.request.side_effect=[{'name':'rollback-operation'},
            {'trafficStatuses':[{'revision':'wrong','percent':100}]},
            {'conditions':[{'type':'Ready','state':'CONDITION_SUCCEEDED'}]}]
        with self.assertRaises(deploy.CloudError):gate.route(client,revision)

if __name__=='__main__':unittest.main()
