import unittest
from unittest.mock import Mock
from scripts.live_school_signup_probe import OperatorRequests

class RefreshTests(unittest.TestCase):
    def test_expired_operator_token_is_refreshed_once_after_an_approval_wait(self):
        client=Mock();client.access_token.side_effect=['expired','fresh']
        session=Mock();ok=Mock(status_code=200)
        session.request.side_effect=[Mock(status_code=401),ok]
        self.assertIs(OperatorRequests(client,session).request('GET','https://firestore.googleapis.com/v1/test'),ok)
        self.assertEqual(session.request.call_args_list[0].kwargs['headers']['Authorization'],'Bearer expired')
        self.assertEqual(session.request.call_args_list[1].kwargs['headers']['Authorization'],'Bearer fresh')
        self.assertIsNone(client.token)
    def test_credentials_are_not_sent_to_an_unexpected_host_and_retries_are_bounded(self):
        client=Mock();client.access_token.return_value='test';session=Mock()
        operator=OperatorRequests(client,session)
        with self.assertRaises(RuntimeError):operator.request('GET','https://untrusted.invalid/')
        session.request.assert_not_called()
        session.request.return_value=Mock(status_code=401)
        self.assertEqual(operator.request('GET','https://firestore.googleapis.com/v1/test').status_code,401)
        self.assertEqual(session.request.call_count,2)

if __name__=='__main__':unittest.main()
