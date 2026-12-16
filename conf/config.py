import os
import secrets

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_or_create_secret_key():
    env_key = os.environ.get("TREX_WEB_SECRET_KEY", "").strip()
    if env_key:
        return env_key

    key_file = os.path.join(BASE_DIR, "dbs", ".secret_key")
    os.makedirs(os.path.dirname(key_file), exist_ok=True)
    if os.path.exists(key_file):
        try:
            with open(key_file, "r", encoding="utf-8") as f:
                saved = f.read().strip()
                if saved:
                    return saved
        except OSError:
            pass

    generated = secrets.token_hex(32)
    try:
        with open(key_file, "w", encoding="utf-8") as f:
            f.write(generated)
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    return generated


HOST = os.environ.get("TREX_WEB_HOST", "127.0.0.1")
PORT = int(os.environ.get("TREX_WEB_PORT", "5050"))
USERNAME = os.environ.get("TREX_WEB_USERNAME", "root")
PASSWORD = os.environ.get("TREX_WEB_PASSWORD", "")
TEMP_DIR = os.environ.get("TREX_WEB_TEMP_DIR", "/home/tmp")
TREX_HOME = os.environ.get("TREX_HOME", "").strip()
KEYS = _load_or_create_secret_key()

PCAP_PATH = os.environ.get("TREX_WEB_PCAP_PATH") or os.path.join(BASE_DIR, "pcap_path")
TREX_CFG_DIR = os.path.join(BASE_DIR, "trex_cfg")
REPLY_CONFIG = os.path.join(TREX_CFG_DIR, "reply.py")

try:
    from conf.config_local import *  # noqa: F401,F403
except ImportError:
    pass
