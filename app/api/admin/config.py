from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional
from pydantic import BaseModel
from app.database import get_db
from app.models import AdminUser, SystemConfig
from app.utils import get_current_admin
from app.utils.permissions import has_permission

router = APIRouter(prefix="/config", tags=["系统配置"])


class ConfigUpdate(BaseModel):
    value: str
    description: Optional[str] = None


DEFAULT_CONFIGS = [
    {"key": "points_initial", "value": "100", "description": "注册初始积分"},
    {"key": "points_daily_signin", "value": "10", "description": "每日签到积分"},
    {"key": "points_read_chapter", "value": "5", "description": "阅读章节消耗积分"},
    {"key": "vip_trial_days", "value": "3", "description": "体验卡天数"},
    {"key": "vip_monthly_days", "value": "30", "description": "月卡天数"},
    {"key": "vip_quarterly_days", "value": "90", "description": "季卡天数"},
    {"key": "vip_yearly_days", "value": "365", "description": "年卡天数"},
]


@router.get("")
def list_configs(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    configs = db.query(SystemConfig).all()
    config_dict = {c.key: c for c in configs}
    
    result = []
    for default in DEFAULT_CONFIGS:
        c = config_dict.get(default["key"])
        result.append({
            "key": default["key"],
            "value": c.value if c else default["value"],
            "description": c.description if c and c.description else default["description"],
            "updated_at": c.updated_at if c else None
        })
    
    for c in configs:
        if c.key not in [d["key"] for d in DEFAULT_CONFIGS]:
            result.append({
                "key": c.key,
                "value": c.value,
                "description": c.description,
                "updated_at": c.updated_at
            })
    
    return result


@router.put("/{key}")
def update_config(
    key: str,
    data: ConfigUpdate,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "config:manage", db):
        raise HTTPException(status_code=403, detail="无权限管理系统配置")
    
    config = db.query(SystemConfig).filter(SystemConfig.key == key).first()
    
    if config:
        config.value = data.value
        if data.description is not None:
            config.description = data.description
    else:
        config = SystemConfig(
            key=key,
            value=data.value,
            description=data.description
        )
        db.add(config)
    
    db.commit()
    
    return {"message": "配置更新成功"}


@router.post("/init")
def init_configs(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    if not has_permission(admin, "config:manage", db):
        raise HTTPException(status_code=403, detail="无权限管理系统配置")
    
    for default in DEFAULT_CONFIGS:
        existing = db.query(SystemConfig).filter(
            SystemConfig.key == default["key"]
        ).first()
        
        if not existing:
            config = SystemConfig(
                key=default["key"],
                value=default["value"],
                description=default["description"]
            )
            db.add(config)
    
    db.commit()
    
    return {"message": "初始化配置成功"}
