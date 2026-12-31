import asyncio
from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from utls.auth import create_access_token, get_current_user
from utls.config import Config
from utls.database.depends import get_db

class LoginRequest(BaseModel):
    """登录请求体。"""
    phone: str = Field(..., description="手机号")
    password: str = Field(..., description="密码")


class TokenResponse(BaseModel):
    """登录成功的响应体。"""
    access_token: str                 # JWT 令牌
    token_type:   str = "bearer"      # 令牌类型，固定 bearer
    expires_in:   int                 # 有效期（秒）
    role:         str                 # 用户角色
    user_id:      str                 # 用户ID


async def login(
    req: LoginRequest,                            # 请求体自动解析为 LoginRequest
    db: AsyncSession = Depends(get_db),           # 注入数据库会话
) -> TokenResponse:
    """登录接口：验证手机号密码，返回 JWT 令牌。"""
    # 查询用户
    query = text("SELECT user_id, password_hash, role FROM users WHERE phone = :phone")
    result = await db.execute(query, {"phone": req.phone})
    user = result.fetchone()

    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="手机号或密码错误")

    user_id, password_hash, role = user

    # 验证密码（这里假设使用明文比较，实际应使用哈希函数）
    if req.password != password_hash:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="手机号或密码错误")

    # 创建 JWT 令牌
    access_token_expires = 60 * 60  # 1小时
    access_token = create_access_token(
        data={"sub": str(user_id), "role": role},
        expires_minutes=access_token_expires // 60,
    )

    return TokenResponse(
        access_token=access_token,
        expires_in=access_token_expires,
        role=role,
        user_id=str(user_id),
    )