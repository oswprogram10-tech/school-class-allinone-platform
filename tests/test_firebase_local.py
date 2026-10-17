import socket
import unittest
from unittest.mock import patch

from scripts.firebase_local import require_local_loopback, require_ports_available


class FirebaseLocalPortPreflightTests(unittest.TestCase):
    def test_available_port_passes(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        require_ports_available((port,))

    def test_occupied_port_fails_without_terminating_its_owner(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            port = listener.getsockname()[1]

            with self.assertRaisesRegex(RuntimeError, str(port)) as raised:
                require_ports_available((port,))

            self.assertIn("No process or Firebase locator file was changed", str(raised.exception))
            self.assertNotEqual(listener.fileno(), -1)

    def test_empty_port_list_is_a_no_op(self):
        require_ports_available(())

    def test_loopback_denial_reports_an_actionable_error(self):
        with patch("scripts.firebase_local.socket.socket", side_effect=OSError("EACCES")):
            with self.assertRaisesRegex(RuntimeError, "localhost connections"):
                require_local_loopback()


if __name__ == "__main__":
    unittest.main()
