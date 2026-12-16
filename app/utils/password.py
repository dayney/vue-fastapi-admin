from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

# 统一使用 Argon2 算法进行密码哈希与校验
password_hash = PasswordHash((Argon2Hasher(),))


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """校验明文密码与 Argon2 哈希密文是否匹配。"""
    return password_hash.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """生成指定明文密码的 Argon2 哈希密文。"""
    return password_hash.hash(password)
