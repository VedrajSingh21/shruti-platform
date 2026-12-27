"""Regression check for the disposable browser harness's port guard."""
import os
import socket
import unittest

from smoke_workspace import check_port


@unittest.skipUnless(os.name == "posix", "POSIX TCP reusable bind semantics")
class SmokePortGuardTest(unittest.TestCase):
    def test_refuse_active_listener_but_allow_closed_reusable_port(self):
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            listener.settimeout(2)
            address = listener.getsockname()
            with self.assertRaises(SystemExit):
                check_port(address[1])
            connection, _ = listener.accept()
            connection.close()
            # Create a real server-close TIME_WAIT before releasing the listener.
            with socket.create_connection(address, timeout=2) as client:
                connection, _ = listener.accept()
                connection.close()
                self.assertEqual(client.recv(1), b"")
        check_port(address[1])


if __name__ == "__main__":
    unittest.main()
