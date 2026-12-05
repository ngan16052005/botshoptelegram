from __future__ import annotations

from sqlalchemy import desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.i18n import normalize_lang
from app.models import PointTransaction, User, WalletTransaction, utcnow


class InsufficientBalanceError(Exception):
    def __init__(self, required: int, available: int) -> None:
        self.required = required
        self.available = available
        super().__init__(f"Số dư không đủ (cần {required:,}đ, hiện có {available:,}đ)")


class InsufficientPointsError(Exception):
    def __init__(self, required: int, available: int) -> None:
        self.required = required
        self.available = available
        super().__init__(f"Không đủ điểm thưởng (cần {required:,} điểm, hiện có {available:,} điểm)")


async def get_or_create_user(
    session: AsyncSession,
    tg_id: int,
    username: str | None = None,
    full_name: str = "",
    referrer_tg_id: int | None = None,
    language_code: str | None = None,
) -> tuple[User, bool]:
    stmt = select(User).where(User.tg_id == tg_id)
    user = (await session.execute(stmt)).scalar_one_or_none()
    now = utcnow()
    if user is not None:
        changed = False
        clean_username = username.lstrip("@") if username else None
        if user.username != clean_username:
            user.username = clean_username
            changed = True
        if full_name and user.full_name != full_name:
            user.full_name = full_name[:160]
            changed = True
        user.last_active_at = now
        if changed:
            await session.flush()
        return user, False

    referrer_db_id: int | None = None
    if referrer_tg_id and referrer_tg_id != tg_id:
        ref_user = (
            await session.execute(select(User).where(User.tg_id == referrer_tg_id))
        ).scalar_one_or_none()
        if ref_user is not None:
            referrer_db_id = ref_user.id

    user = User(
        tg_id=tg_id,
        username=username.lstrip("@") if username else None,
        full_name=(full_name or f"User {tg_id}")[:160],
        referrer_id=referrer_db_id,
        language=normalize_lang(language_code, default="vi"),
        created_at=now,
        last_active_at=now,
    )
    session.add(user)
    await session.flush()
    return user, True


async def set_user_language(session: AsyncSession, user_id: int, lang: str) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise ValueError("User not found")
    user.language = normalize_lang(lang, default="vi")
    await session.flush()
    return user


async def get_user_by_id(session: AsyncSession, user_id: int) -> User | None:
    return await session.get(User, user_id)


async def get_user_by_tg_id(session: AsyncSession, tg_id: int) -> User | None:
    return (await session.execute(select(User).where(User.tg_id == tg_id))).scalar_one_or_none()


async def find_user_by_query(session: AsyncSession, query: str) -> User | None:
    q = query.strip()
    if not q:
        return None
    if q.startswith("@"):
        q_user = q[1:]
        return (
            await session.execute(select(User).where(func.lower(User.username) == q_user.lower()))
        ).scalar_one_or_none()
    if q.isdigit():
        num = int(q)
        user = (
            await session.execute(
                select(User).where(or_(User.tg_id == num, User.id == num))
            )
        ).scalars().first()
        if user:
            return user
    return (
        await session.execute(select(User).where(func.lower(User.username) == q.lower()))
    ).scalar_one_or_none()


async def list_users(
    session: AsyncSession,
    search: str = "",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[User], int]:
    stmt = select(User)
    count_stmt = select(func.count(User.id))
    q = search.strip()
    if q:
        q_clean = q.lstrip("@")
        conds = [
            func.lower(User.username).contains(q_clean.lower()),
            func.lower(User.full_name).contains(q.lower()),
        ]
        if q_clean.isdigit():
            num = int(q_clean)
            conds.append(User.tg_id == num)
            conds.append(User.id == num)
        where_clause = or_(*conds)
        stmt = stmt.where(where_clause)
        count_stmt = count_stmt.where(where_clause)

    total = int((await session.execute(count_stmt)).scalar() or 0)
    rows = (
        await session.execute(stmt.order_by(desc(User.created_at)).limit(limit).offset(offset))
    ).scalars().all()
    return list(rows), total


async def adjust_wallet_balance(
    session: AsyncSession,
    user_id: int,
    delta: int,
    tx_type: str,
    description: str,
    reference_code: str | None = None,
    allow_negative: bool = False,
    track_deposit: bool = False,
    track_spent: bool = False,
    track_commission: bool = False,
) -> tuple[User, WalletTransaction]:
    """Atomically credit or debit a user's wallet and append an audit ledger row."""
    if delta == 0:
        raise ValueError("Số tiền điều chỉnh phải khác 0")

    user = await session.get(User, user_id)
    if user is None:
        raise ValueError("Không tìm thấy người dùng")

    if delta < 0 and not allow_negative:
        need = abs(delta)
        values: dict[str, object] = {"balance": User.balance - need}
        if track_spent:
            values["total_spent"] = User.total_spent + need
        res = await session.execute(
            update(User)
            .where(User.id == user_id, User.balance >= need)
            .values(**values)
        )
        if res.rowcount != 1:
            await session.refresh(user)
            raise InsufficientBalanceError(required=need, available=user.balance)
    else:
        values = {"balance": User.balance + delta}
        if track_deposit and delta > 0:
            values["total_deposited"] = User.total_deposited + delta
        if track_spent and delta < 0:
            values["total_spent"] = User.total_spent + abs(delta)
        if track_commission and delta > 0:
            values["total_commission"] = User.total_commission + delta
        await session.execute(update(User).where(User.id == user_id).values(**values))

    await session.refresh(user)
    balance_after = int(user.balance)
    balance_before = balance_after - delta

    tx = WalletTransaction(
        user_id=user_id,
        tx_type=tx_type,
        amount=delta,
        balance_before=balance_before,
        balance_after=balance_after,
        reference_code=reference_code,
        description=description[:300],
        created_at=utcnow(),
    )
    session.add(tx)
    await session.flush()
    return user, tx


async def set_user_ban(
    session: AsyncSession,
    user_id: int,
    is_banned: bool,
    reason: str | None = None,
) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise ValueError("Không tìm thấy người dùng")
    user.is_banned = is_banned
    user.ban_reason = (reason or "").strip()[:255] if is_banned else None
    await session.flush()
    return user


async def get_wallet_history(
    session: AsyncSession,
    user_id: int,
    limit: int = 20,
) -> list[WalletTransaction]:
    rows = (
        await session.execute(
            select(WalletTransaction)
            .where(WalletTransaction.user_id == user_id)
            .order_by(desc(WalletTransaction.id))
            .limit(limit)
        )
    ).scalars().all()
    return list(rows)


async def adjust_user_points(
    session: AsyncSession,
    user_id: int,
    delta: int,
    tx_type: str,
    description: str,
    reference_code: str | None = None,
    allow_negative: bool = False,
) -> tuple[User, PointTransaction]:
    """Atomically credit or debit a user's reward points and append a PointTransaction ledger row."""
    if delta == 0:
        raise ValueError("Số điểm điều chỉnh phải khác 0")

    user = await session.get(User, user_id)
    if user is None:
        raise ValueError("Không tìm thấy người dùng")

    if delta < 0 and not allow_negative:
        need = abs(delta)
        res = await session.execute(
            update(User)
            .where(User.id == user_id, User.points >= need)
            .values(points=User.points - need)
        )
        if res.rowcount != 1:
            await session.refresh(user)
            raise InsufficientPointsError(required=need, available=int(user.points))
    else:
        values: dict[str, object] = {"points": User.points + delta}
        if delta > 0:
            values["total_points_earned"] = User.total_points_earned + delta
        await session.execute(update(User).where(User.id == user_id).values(**values))

    await session.refresh(user)
    pts_after = int(user.points)
    pts_before = pts_after - delta

    ptx = PointTransaction(
        user_id=user_id,
        tx_type=tx_type,
        points=delta,
        points_before=pts_before,
        points_after=pts_after,
        reference_code=reference_code,
        description=description[:300],
        created_at=utcnow(),
    )
    session.add(ptx)
    await session.flush()
    return user, ptx


async def redeem_points_to_wallet(
    session: AsyncSession,
    user_id: int,
    points_to_redeem: int | None = None,
) -> tuple[User, int, int]:
    """Atomically converts reward points into wallet VND balance."""
    from app.services.settings_service import get_all_settings

    settings_map = await get_all_settings(session)
    min_pts = max(1, int(settings_map.get("min_redeem_points") or "10"))
    rate = max(1, int(settings_map.get("point_to_vnd_rate") or "1000"))

    user = await session.get(User, user_id)
    if user is None:
        raise ValueError("Không tìm thấy người dùng")

    pts = int(user.points) if points_to_redeem is None else int(points_to_redeem)
    if pts < min_pts:
        raise ValueError(f"Cần tối thiểu {min_pts:,} điểm để đổi sang Ví (hiện có {user.points:,} điểm)")
    if pts > int(user.points):
        raise InsufficientPointsError(required=pts, available=int(user.points))

    vnd_amount = pts * rate
    ref_code = f"PTS{int(utcnow().timestamp())}{user_id}"

    await adjust_user_points(
        session,
        user_id=user_id,
        delta=-pts,
        tx_type="redeem",
        description=f"Đổi {pts:,} điểm sang ví (+{vnd_amount:,}đ)",
        reference_code=ref_code,
        allow_negative=False,
    )
    user, _ = await adjust_wallet_balance(
        session,
        user_id=user_id,
        delta=vnd_amount,
        tx_type="point_redeem",
        description=f"Quy đổi {pts:,} điểm thưởng ({rate:,}đ/điểm)",
        reference_code=ref_code,
        allow_negative=True,
        track_commission=True,
    )
    return user, pts, vnd_amount


async def get_point_history(
    session: AsyncSession,
    user_id: int,
    limit: int = 15,
) -> list[PointTransaction]:
    rows = (
        await session.execute(
            select(PointTransaction)
            .where(PointTransaction.user_id == user_id)
            .order_by(desc(PointTransaction.id))
            .limit(limit)
        )
    ).scalars().all()
    return list(rows)


async def get_referral_stats(session: AsyncSession, user_id: int) -> dict[str, int]:
    invited_count = int(
        (
            await session.execute(
                select(func.count(User.id)).where(User.referrer_id == user_id)
            )
        ).scalar()
        or 0
    )
    user = await session.get(User, user_id)
    return {
        "invited_count": invited_count,
        "points": int(user.points if user else 0),
        "total_points_earned": int(user.total_points_earned if user else 0),
        "total_commission": int(user.total_commission if user else 0),
    }


async def get_top_referrers(session: AsyncSession, limit: int = 10) -> list[tuple[User, int]]:
    ref_counts = (
        select(User.referrer_id.label("uid"), func.count(User.id).label("cnt"))
        .where(User.referrer_id.is_not(None))
        .group_by(User.referrer_id)
        .subquery()
    )
    q = (
        select(User, func.coalesce(ref_counts.c.cnt, 0).label("cnt"))
        .outerjoin(ref_counts, User.id == ref_counts.c.uid)
        .where(
            or_(
                User.total_points_earned > 0,
                User.total_commission > 0,
                func.coalesce(ref_counts.c.cnt, 0) > 0,
            )
        )
        .order_by(desc(User.total_points_earned), desc("cnt"), desc(User.total_commission))
        .limit(limit)
    )
    rows = (await session.execute(q)).all()
    return [(row[0], int(row[1])) for row in rows]
