"""Check the effective listener configuration without opening a shared port."""
import socket
import unittest
from unittest.mock import patch

from 서버.start_server import ClassroomHTTPHandler, ClassroomHTTPServer


class HTTPListenerTests(unittest.TestCase):
    def test_listener_receives_os_recommended_burst_backlog_before_accepting(self):
        with patch('socket.socket') as factory:
            listener = ClassroomHTTPServer(('127.0.0.1', 0), ClassroomHTTPHandler,
                                           bind_and_activate=False)
            try:
                factory.return_value.listen.assert_not_called()
                listener.server_activate()
                factory.return_value.listen.assert_called_once()
                backlog = factory.return_value.listen.call_args.args[0]
                self.assertGreaterEqual(backlog, socket.SOMAXCONN)
                self.assertGreaterEqual(backlog, 512)
            finally:
                listener.server_close()
