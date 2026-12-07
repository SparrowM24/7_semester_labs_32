"""Таблицы и функции чтения данных (без strawberry)."""
import enum
import os
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/delivery")

engine = create_async_engine(DATABASE_URL, echo=True)
Session = async_sessionmaker(engine, expire_on_commit=False)


class OrderStatus(enum.Enum):
    CREATED = "CREATED"
    ACCEPTED = "ACCEPTED"
    READY = "READY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class Base(DeclarativeBase):
    pass


class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str] = mapped_column(String(300))


class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"))
    name: Mapped[str] = mapped_column(String(200))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"))
    customer_name: Mapped[str] = mapped_column(String(200))
    delivery_address: Mapped[str] = mapped_column(String(300))
    status: Mapped[OrderStatus] = mapped_column(default=OrderStatus.CREATED)
    cancel_reason: Mapped[str | None] = mapped_column(String(200))
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class OrderItem(Base):
    __tablename__ = "order_items"
    # составной ключ: одно блюдо входит в заказ только одной позицией
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))


async def create_tables() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


# --- чтение по одному идентификатору ---

async def get_restaurant(id: int) -> Restaurant | None:
    async with Session() as s:
        return await s.get(Restaurant, id)


async def get_dish(id: int) -> Dish | None:
    async with Session() as s:
        return await s.get(Dish, id)


async def get_order(id: int) -> Order | None:
    async with Session() as s:
        return await s.get(Order, id)


async def get_items(order_id: int) -> list[OrderItem]:
    async with Session() as s:
        return list(await s.scalars(select(OrderItem).where(OrderItem.order_id == order_id)))


async def list_dishes(restaurant_id: int) -> list[Dish]:
    async with Session() as s:
        return list(await s.scalars(
            select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)))


async def list_restaurants() -> list[Restaurant]:
    async with Session() as s:
        return list(await s.scalars(select(Restaurant).order_by(Restaurant.id)))


async def list_orders(status: OrderStatus | None = None) -> list[Order]:
    query = select(Order).order_by(Order.created_at.desc())
    if status is not None:
        query = query.where(Order.status == status)
    async with Session() as s:
        return list(await s.scalars(query))


# --- чтение по списку идентификаторов (один SQL-запрос) ---

async def get_restaurants(ids: list[int]) -> dict[int, Restaurant]:
    async with Session() as s:
        rows = await s.scalars(select(Restaurant).where(Restaurant.id.in_(ids)))
        return {r.id: r for r in rows}


async def get_dishes(ids: list[int]) -> dict[int, Dish]:
    async with Session() as s:
        rows = await s.scalars(select(Dish).where(Dish.id.in_(ids)))
        return {d.id: d for d in rows}


async def get_items_by_orders(order_ids: list[int]) -> dict[int, list[OrderItem]]:
    result: dict[int, list[OrderItem]] = {i: [] for i in order_ids}
    async with Session() as s:
        for item in await s.scalars(select(OrderItem).where(OrderItem.order_id.in_(order_ids))):
            result[item.order_id].append(item)
    return result
