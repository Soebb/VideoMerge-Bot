import inspect
import unittest

from pyromod import Client
from pyromod.exceptions import ListenerTimeout
from pyrogram import filters


class PyroTGForkPyromodCompatibilityTests(unittest.TestCase):
    def test_pyromod_client_exposes_listen(self):
        self.assertTrue(callable(getattr(Client, "listen", None)))

    def test_listen_uses_keyword_chat_id(self):
        parameters = inspect.signature(Client.listen).parameters
        self.assertIn("chat_id", parameters)
        self.assertIn("timeout", parameters)

    def test_pyromod_timeout_exception_is_available(self):
        self.assertTrue(issubclass(ListenerTimeout, Exception))

    def test_pyrogram_namespace_is_available_for_filters(self):
        self.assertTrue(callable(filters.command))


if __name__ == "__main__":
    unittest.main()
