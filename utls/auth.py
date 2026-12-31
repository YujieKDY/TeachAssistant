from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from datetime import datetime, timedelta, timezone

from utls.config import Config


def create_access_token(data: dict, expires_minutes: int = 60) -> str:
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes)
    return jwt.encode(payload, Config.jwt_secret_key, algorithm=Config.jwt_algorithm)

# 鉴权
bearer_scheme = HTTPBearer()   # FastAPI 安全方案：自动从请求头解析 "Authorization: Bearer <token>"

async def get_current_user(
    # Depends(bearer_scheme)：FastAPI 自动取出 Bearer Token；没带或格式错会直接 401
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> dict:
    """
    FastAPI 依赖：验证 JWT Token，返回当前用户信息。
    返回 {"user_id": str, "role": str}；Token 无效则抛 401。
    """
    # 预先准备好「401 凭证无效」异常，多处复用
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无效的认证凭证",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        # 用密钥和算法解码 Token；若签名不对/过期，会抛 JWTError
        payload = jwt.decode(
            credentials.credentials,
            Config.jwt_secret_key,
            algorithms=[Config.jwt_algorithm],
        )
        user_id: str = payload.get("sub")
        role: str = payload.get("role", "student")
        tenant_id: str = payload.get("tenant_id", Config.default_tenant_id)

        if not user_id:                         # Token 里没有用户ID，视为无效
            raise credentials_exception

    except JWTError:                            # 解码失败（签名错/过期等）
        raise credentials_exception

    return {"user_id": user_id, "role": role}
