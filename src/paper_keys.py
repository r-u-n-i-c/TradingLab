"""Manage only the TradingLab Alpaca paper credential pair in macOS Keychain."""
import argparse
import getpass
import json
import os
import sys
import warnings

SERVICE = "TradingLab.Alpaca.Paper"
ACCOUNT = "paper-api"
KEY = "ALPACA_PAPER_KEY_ID"
SECRET = "ALPACA_PAPER_SECRET_KEY"


class CredentialError(Exception):
    pass


def validate(key, secret):
    for value in (key, secret):
        if (not isinstance(value, str) or not value or value.startswith("YOUR_")
                or not value.isascii() or not value.isprintable() or " " in value):
            raise CredentialError("Invalid paper credentials. Check both values.")
    return key, secret


def keychain(action, *args):
    if sys.platform != "darwin":
        raise CredentialError(f"Outside macOS, set both {KEY} and {SECRET}.")
    try:
        from keyring.backends.macOS import Keyring
    except ImportError:
        raise CredentialError("Install requirements.txt in the project environment.") from None
    try:
        store = Keyring()
        store.keychain = None  # Use the default macOS Keychain only.
        return getattr(store, action)(SERVICE, ACCOUNT, *args)
    except Exception:
        raise CredentialError("Keychain access failed. Check macOS Keychain permissions.") from None


def saved_pair():
    raw = keychain("get_password")
    if raw is None:
        raise CredentialError("No saved paper keys. Run .venv/bin/python -m src.paper_keys setup")
    try:
        pair = json.loads(raw)
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError
        return validate(*pair)
    except (ValueError, TypeError, CredentialError):
        raise CredentialError("Invalid Keychain item. Run .venv/bin/python -m src.paper_keys setup again.") from None


def load_pair():
    if KEY in os.environ or SECRET in os.environ:
        if not os.getenv(KEY) or not os.getenv(SECRET):
            raise CredentialError(f"Set both {KEY} and {SECRET}, or unset both for Keychain.")
        return validate(os.environ[KEY], os.environ[SECRET])
    return saved_pair()


def setup():
    if not sys.stdin.isatty():
        raise CredentialError("Run setup in the interactive VS Code terminal.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        pair = validate(getpass.getpass("Paper key ID (hidden): "),
                        getpass.getpass("Paper secret (hidden): "))
    keychain("set_password", json.dumps(pair))
    if saved_pair() != pair:
        raise CredentialError("Keychain verification failed. Run setup again.")
    print("Paper keys saved and read back. Alpaca authentication has not been checked.")
    if KEY in os.environ or SECRET in os.environ:
        print(f"To use Keychain in this terminal, run: unset {KEY} {SECRET}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("setup", "check", "remove"))
    action = parser.parse_args().action
    try:
        if action == "setup":
            setup()
        elif action == "check":
            saved_pair()
            print("Saved paper credentials are readable. No network request made.")
        else:
            keychain("delete_password")
            print("TradingLab paper credentials removed from Keychain.")
    except CredentialError as exc:
        parser.exit(1, f"STOP | {exc}\n")
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        parser.exit(1, "Stopped. Hidden credential entry was canceled or unavailable.\n")


if __name__ == "__main__":
    main()
