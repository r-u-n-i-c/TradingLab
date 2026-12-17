import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from src import paper_keys as keys
from src.alpaca_paper import AlpacaPaperBroker, PaperError
from src.paper_order import SupervisedBroker


class CredentialTests(unittest.TestCase):
    def setUp(self):
        for mock in (patch.dict(os.environ, {}, clear=True), patch("src.paper_keys.keychain")):
            self.store = mock.start()
            self.addCleanup(mock.stop)

    def test_setup_reads_back_without_printing(self):
        self.store.side_effect = [None, '["example-id", "example-secret"]']
        output = io.StringIO()
        with patch("sys.stdin.isatty", return_value=True), patch(
            "getpass.getpass", side_effect=["example-id", "example-secret"]
        ), redirect_stdout(output):
            keys.setup()
        self.assertNotIn("example-", output.getvalue())
        self.assertEqual(self.store.call_count, 2)

    def test_no_terminal_no_write(self):
        with patch("sys.stdin.isatty", return_value=False), self.assertRaises(keys.CredentialError):
            keys.setup()
        self.store.assert_not_called()

    def test_invalid_or_missing_item(self):
        for value in [None, "secret-text", '["id"]', '["id", ""]']:
            self.store.return_value = value
            with self.assertRaises(PaperError) as result:
                AlpacaPaperBroker()
            self.assertNotIn("secret-text", str(result.exception))

    def test_environment_precedence_and_no_mixing(self):
        os.environ[keys.KEY] = "test-id"
        with self.assertRaises(keys.CredentialError):
            keys.load_pair()
        os.environ[keys.SECRET] = "test-secret"
        self.assertEqual(keys.load_pair(), ("test-id", "test-secret"))
        self.store.assert_not_called()

    def test_both_adapters_use_saved_pair_in_paper_mode(self):
        self.store.return_value = '["example-id", "example-secret"]'
        with patch("src.alpaca_paper.TradingClient") as client:
            for broker in (AlpacaPaperBroker, SupervisedBroker):
                broker().close()
                client.assert_called_with(api_key="example-id", secret_key="example-secret",
                                          paper=True, raw_data=True)

    def test_remove_uses_only_the_dedicated_item(self):
        with patch("sys.argv", ["paper_keys.py", "remove"]), redirect_stdout(io.StringIO()):
            keys.main()
        self.store.assert_called_once_with("delete_password")

    def test_readback_mismatch(self):
        self.store.side_effect = [None, '["other", "other"]']
        with patch("sys.stdin.isatty", return_value=True), patch(
            "getpass.getpass", side_effect=["example-id", "example-secret"]
        ), self.assertRaises(keys.CredentialError):
            keys.setup()
