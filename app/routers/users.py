from typing import Annotated

from fastapi import APIRouter, Path

from app.api.deps import AdminDep, UserServiceDep
from app.api.responses import CONFLICT, FORBIDDEN, NOT_FOUND, UNAUTHORIZED, UNPROCESSABLE
from app.schemas.user import RoleUpdate, UserRead

router = APIRouter(prefix="/users", tags=["Users"])


@router.patch(
    "/{user_id}/role",
    response_model=UserRead,
    summary="Змінити роль користувача",
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT, **UNPROCESSABLE},
)
async def change_user_role(
    user_id: Annotated[int, Path(gt=0, description="ID користувача")],
    data: RoleUpdate,
    admin: AdminDep,
    service: UserServiceDep,
):
    """Лише `admin`. Так студент стає викладачем. Змінити власну роль не можна (409).
    Роль читається з БД на кожен запит, тому зміна діє негайно, без повторного входу."""
    return await service.change_role(admin, user_id, data.role)
