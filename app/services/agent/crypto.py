from cryptography.fernet import Fernet, InvalidToken

from app.settings.config import settings


def _get_fernet() -> Fernet:
    """获取基于 AI_ENCRYPTION_KEY 的 Fernet 实例；缺失或非法时 Fail-Fast 抛出 RuntimeError。"""
    raw_key = settings.AI_ENCRYPTION_KEY.strip()
    if not raw_key:
        raise RuntimeError("未配置有效的 AI_ENCRYPTION_KEY，拒绝加解密模型密钥")
    try:
        return Fernet(raw_key.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise RuntimeError("AI_ENCRYPTION_KEY 格式非法，必须为 32 字节 URL-safe Base64 Fernet 密钥") from exc


def encrypt_api_key(plain: str) -> str:
    """加密上游 LLM API Key。"""
    cleaned = plain.strip()
    if not cleaned:
        raise ValueError("待加密的 api_key 不能为空")
    fernet = _get_fernet()
    return fernet.encrypt(cleaned.encode("utf-8")).decode("utf-8")


def decrypt_api_key(cipher: str) -> str:
    """解密上游 LLM API Key。"""
    cleaned = cipher.strip()
    if not cleaned:
        raise ValueError("待解密的 api_key_encrypted 不能为空")
    fernet = _get_fernet()
    try:
        return fernet.decrypt(cleaned.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise RuntimeError("模型密钥解密失败，请检查 AI_ENCRYPTION_KEY 是否发生变更") from exc


def mask_api_key(plain: str) -> str:
    """生成前端安全展示的 API Key 脱敏掩码。"""
    cleaned = plain.strip()
    if not cleaned:
        return ""
    if len(cleaned) <= 8:
        return "****"
    return f"{cleaned[:4]}****{cleaned[-4:]}"
