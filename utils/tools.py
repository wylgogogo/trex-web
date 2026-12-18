import hashlib
import sys


def hash_password(password):
    """密码哈希"""
    return hashlib.sha256(password.encode()).hexdigest()


if __name__ == '__main__':
    sample_password = sys.argv[1] if len(sys.argv) > 1 else "CHANGE_ME"
    print(hash_password(sample_password))