from typing import Any

from pydantic import BaseModel, Field, model_validator


class SiteConfigItemIn(BaseModel):
    """单条站点配置更新项。"""

    config_key: str = Field(..., min_length=1, max_length=100, description="站点配置键名")
    value: Any = Field(..., description="配置值")


class SiteConfigBatchUpdate(BaseModel):
    """批量保存站点配置请求契约（支持 items 列表、configs 映射或扁平键值字典）。"""

    items: list[SiteConfigItemIn] = Field(..., min_length=1, description="待保存的站点配置项列表")

    @model_validator(mode="before")
    @classmethod
    def _normalize_payload(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        if "items" in data:
            return data
        if "configs" in data and isinstance(data["configs"], dict):
            return {"items": [{"config_key": k, "value": v} for k, v in data["configs"].items()]}
        if data:
            return {"items": [{"config_key": k, "value": v} for k, v in data.items()]}
        return data
