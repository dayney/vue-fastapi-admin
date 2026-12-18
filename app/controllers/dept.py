from collections import defaultdict, deque
from typing import Any, Optional

from fastapi.exceptions import HTTPException
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import CRUDBase
from app.models.admin import Dept, DeptClosure, User
from app.schemas.depts import DeptCreate, DeptUpdate


class DeptController(CRUDBase[Dept, DeptCreate, DeptUpdate]):
    """组织部门与闭包关系控制器（基于 SQLAlchemy 2.0 AsyncSession）。"""

    def __init__(self) -> None:
        super().__init__(model=Dept)

    async def get_dept_tree(self, session: AsyncSession, name: Optional[str] = None) -> list[dict[str, Any]]:
        """查询未软删除的部门列表并按层级组装树结构。"""
        stmt = select(self.model).where(self.model.deleted_at.is_(None))
        if name:
            stmt = stmt.where(self.model.name.contains(name))
        stmt = stmt.order_by(self.model.sort, self.model.id)
        all_depts = list((await session.scalars(stmt)).all())

        children_map: dict[int, list[Dept]] = defaultdict(list)
        dept_ids = {dept.id for dept in all_depts}
        for dept in all_depts:
            children_map[dept.parent_id].append(dept)

        def build_node(dept: Dept) -> dict[str, Any]:
            return {
                "id": dept.id,
                "name": dept.name,
                "desc": dept.desc,
                "sort": dept.sort,
                "parent_id": dept.parent_id,
                "leader_user_id": dept.leader_user_id,
                "phone": dept.phone,
                "email": dept.email,
                "status": dept.status,
                "children": [build_node(child) for child in children_map.get(dept.id, [])],
            }

        if name:
            # 按名称检索时，若命中子部门但其父部门未命中，将其作为检索结果根展示
            roots = [dept for dept in all_depts if dept.parent_id == 0 or dept.parent_id not in dept_ids]
        else:
            roots = children_map.get(0, [])
        return [build_node(dept) for dept in roots]

    async def update_dept_closure(self, session: AsyncSession, obj: Dept) -> None:
        """为指定部门写入全部祖先闭包及自身 level=0 闭包记录。"""
        parent_closures = list(
            (await session.scalars(select(DeptClosure).where(DeptClosure.descendant == obj.parent_id))).all()
        )
        closure_objs = [
            DeptClosure(ancestor=item.ancestor, descendant=obj.id, level=item.level + 1) for item in parent_closures
        ]
        closure_objs.append(DeptClosure(ancestor=obj.id, descendant=obj.id, level=0))
        session.add_all(closure_objs)
        await session.flush()

    async def create_dept(self, session: AsyncSession, obj_in: DeptCreate) -> Dept:
        """创建部门并同步建立闭包关系。"""
        if obj_in.parent_id != 0:
            parent_dept = await session.scalar(
                select(Dept).where(Dept.id == obj_in.parent_id, Dept.deleted_at.is_(None))
            )
            if parent_dept is None:
                raise HTTPException(status_code=400, detail="父部门不存在")
        new_obj = await self.create(session, obj_in=obj_in)
        await self.update_dept_closure(session, new_obj)
        return new_obj

    async def update_dept(self, session: AsyncSession, obj_in: DeptUpdate, *, is_superuser: bool) -> Dept:
        """更新部门信息，并在 parent_id 变更时校验超级管理员权限、拓扑合法性及重建子树闭包。"""
        dept_obj = await self.get(session, id=obj_in.id)

        old_parent_id = dept_obj.parent_id
        new_parent_id = (
            obj_in.parent_id
            if "parent_id" in obj_in.model_fields_set and obj_in.parent_id is not None
            else old_parent_id
        )

        parent_changed = new_parent_id != old_parent_id
        if parent_changed:
            if not is_superuser:
                raise HTTPException(status_code=403, detail="仅超级管理员允许修改父级部门")
            if new_parent_id == obj_in.id:
                raise HTTPException(status_code=400, detail="不能将自身设为父部门")
            if new_parent_id != 0:
                parent_dept = await session.scalar(
                    select(Dept).where(Dept.id == new_parent_id, Dept.deleted_at.is_(None))
                )
                if parent_dept is None:
                    raise HTTPException(status_code=400, detail="父部门不存在")
                is_descendant = await session.scalar(
                    select(DeptClosure.id).where(
                        DeptClosure.ancestor == dept_obj.id,
                        DeptClosure.descendant == new_parent_id,
                    )
                )
                if is_descendant is not None:
                    raise HTTPException(status_code=400, detail="不能将当前部门的后代设为父部门")

        update_data = obj_in.update_dict()
        await super().update(session, dept_obj.id, update_data)

        if parent_changed:
            # 按 Dept.parent_id 收集当前部门及全部后代（广度优先保证父先于子）
            active_depts = list((await session.scalars(select(Dept).where(Dept.deleted_at.is_(None)))).all())
            children_map: dict[int, list[Dept]] = defaultdict(list)
            for item in active_depts:
                children_map[item.parent_id].append(item)

            subtree_depts: list[Dept] = []
            queue: deque[Dept] = deque([dept_obj])
            visited_ids: set[int] = set()
            while queue:
                current = queue.popleft()
                if current.id in visited_ids:
                    continue
                visited_ids.add(current.id)
                subtree_depts.append(current)
                for child in children_map.get(current.id, []):
                    queue.append(child)

            subtree_ids = [item.id for item in subtree_depts]
            await session.execute(
                delete(DeptClosure).where(
                    or_(DeptClosure.descendant.in_(subtree_ids), DeptClosure.ancestor.in_(subtree_ids))
                )
            )
            await session.flush()

            for item in subtree_depts:
                await self.update_dept_closure(session, item)

        return dept_obj

    async def delete_dept(self, session: AsyncSession, dept_id: int) -> None:
        """校验无子部门与在职成员后软删除部门并清理闭包关系。"""
        child_count = await session.scalar(
            select(func.count()).select_from(Dept).where(Dept.parent_id == dept_id, Dept.deleted_at.is_(None))
        )
        if child_count:
            raise HTTPException(status_code=400, detail="存在子部门，无法删除")

        user_count = await session.scalar(
            select(func.count()).select_from(User).where(User.dept_id == dept_id, User.deleted_at.is_(None))
        )
        if user_count:
            raise HTTPException(status_code=400, detail="该部门下仍存在用户，无法删除")

        await self.remove(session, id=dept_id)
        await session.execute(
            delete(DeptClosure).where(or_(DeptClosure.descendant == dept_id, DeptClosure.ancestor == dept_id))
        )
        await session.flush()


dept_controller = DeptController()
