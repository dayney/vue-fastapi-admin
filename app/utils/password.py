import secrets
import string

from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

# 统一使用 Argon2 算法进行密码哈希与校验
password_hash = PasswordHash((Argon2Hasher(),))

_UPPER = string.ascii_uppercase
_LOWER = string.ascii_lowercase
_DIGITS = string.digits
_SYMBOLS = "!@#$%^&*_-+="
_ALL_CHARS = _UPPER + _LOWER + _DIGITS + _SYMBOLS


def generate_random_password(length: int = 12) -> str:
    """生成指定长度的随机强密码（保证包含大写字母、小写字母、数字与特殊符号）。"""
    if length < 8:
        raise ValueError("随机密码长度不能少于 8 位")
    chars = [
        secrets.choice(_UPPER),
        secrets.choice(_LOWER),
        secrets.choice(_DIGITS),
        secrets.choice(_SYMBOLS),
        *(secrets.choice(_ALL_CHARS) for _ in range(length - 4)),
    ]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """校验明文密码与 Argon2 哈希密文是否匹配。"""
    return password_hash.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """生成指定明文密码的 Argon2 哈希密文。"""
    return password_hash.hash(password)
