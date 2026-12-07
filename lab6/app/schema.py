"""Схема и обработчики GraphQL."""
import logging
from datetime import datetime
from decimal import Decimal
from typing import AsyncGenerator

import strawberry
from graphql import GraphQLError
from strawberry.dataloader import DataLoader
from strawberry.types import Info

from app import db, events, services

log = logging.getLogger(__name__)

OrderStatus = strawberry.enum(db.OrderStatus)


# ---------- типы (таблица 4) ----------

@strawberry.type
class Restaurant:
    id: strawberry.ID
    name: str
    address: str

    @strawberry.field
    async def dishes(self) -> list["Dish"]:
        return [to_dish(d) for d in await db.list_dishes(int(self.id))]


@strawberry.type
class Dish:
    id: strawberry.ID
    name: str
    price: Decimal
    restaurant_id: strawberry.Private[int]

    @strawberry.field
    async def restaurant(self, info: Info) -> Restaurant:
        return to_restaurant(await info.context["restaurants"].load(self.restaurant_id))


@strawberry.type
class OrderItem:
    quantity: int
    price: Decimal
    dish_id: strawberry.Private[int]

    @strawberry.field
    def amount(self) -> Decimal:
        return self.price * self.quantity

    @strawberry.field
    async def dish(self, info: Info) -> Dish:
        return to_dish(await info.context["dishes"].load(self.dish_id))


@strawberry.type
class Order:
    id: strawberry.ID
    status: OrderStatus
    total: Decimal
    created_at: datetime
    customer_name: str
    delivery_address: str
    cancel_reason: str | None
    restaurant_id: strawberry.Private[int]

    @strawberry.field
    async def restaurant(self, info: Info) -> Restaurant:
        return to_restaurant(await info.context["restaurants"].load(self.restaurant_id))

    @strawberry.field
    async def items(self, info: Info) -> list[OrderItem]:
        rows = await info.context["items"].load(int(self.id))
        return [OrderItem(quantity=r.quantity, price=r.price, dish_id=r.dish_id) for r in rows]


def to_restaurant(r: db.Restaurant) -> Restaurant:
    return Restaurant(id=strawberry.ID(str(r.id)), name=r.name, address=r.address)


def to_dish(d: db.Dish) -> Dish:
    return Dish(id=strawberry.ID(str(d.id)), name=d.name, price=d.price, restaurant_id=d.restaurant_id)


def to_order(o: db.Order) -> Order:
    return Order(id=strawberry.ID(str(o.id)), status=o.status, total=o.total,
                 created_at=o.created_at, customer_name=o.customer_name,
                 delivery_address=o.delivery_address, cancel_reason=o.cancel_reason,
                 restaurant_id=o.restaurant_id)


# ---------- загрузчики (создаются на каждый запрос) ----------

async def load_restaurants(ids: list[int]) -> list[db.Restaurant | None]:
    found = await db.get_restaurants(ids)
    return [found.get(i) for i in ids]


async def load_dishes(ids: list[int]) -> list[db.Dish | None]:
    found = await db.get_dishes(ids)
    return [found.get(i) for i in ids]


async def load_items(order_ids: list[int]) -> list[list[db.OrderItem]]:
    found = await db.get_items_by_orders(order_ids)
    return [found.get(i, []) for i in order_ids]


async def get_context() -> dict:
    return {
        "restaurants": DataLoader(load_fn=load_restaurants),
        "dishes": DataLoader(load_fn=load_dishes),
        "items": DataLoader(load_fn=load_items),
    }


# ---------- ошибки (таблица 5) ----------

ERROR_CODES = {
    services.NotFound: "NOT_FOUND",
    services.TransitionNotAllowed: "TRANSITION_NOT_ALLOWED",
    services.OrderValidationError: "VALIDATION_ERROR",
}


async def call(operation):
    try:
        return await operation
    except tuple(ERROR_CODES) as exc:
        raise GraphQLError(str(exc), extensions={"code": ERROR_CODES[type(exc)]})
    except Exception:
        log.exception("Ошибка при выполнении операции")
        raise GraphQLError("Internal error", extensions={"code": "INTERNAL_ERROR"})


# ---------- запросы и мутации ----------

@strawberry.input
class CreateOrderItemInput:
    dish_id: strawberry.ID
    quantity: int


@strawberry.input
class CreateOrderInput:
    restaurant_id: strawberry.ID
    customer_name: str
    delivery_address: str
    items: list[CreateOrderItemInput]


@strawberry.type
class Query:
    @strawberry.field
    async def order(self, id: strawberry.ID) -> Order | None:
        row = await db.get_order(int(id))
        return to_order(row) if row else None

    @strawberry.field
    async def orders(self, status: OrderStatus | None = None) -> list[Order]:
        return [to_order(o) for o in await db.list_orders(status)]

    @strawberry.field
    async def restaurants(self) -> list[Restaurant]:
        return [to_restaurant(r) for r in await db.list_restaurants()]


@strawberry.type
class Mutation:
    @strawberry.mutation
    async def create_order(self, input: CreateOrderInput) -> Order | None:
        items = [(int(i.dish_id), i.quantity) for i in input.items]
        return to_order(await call(services.create_order(
            int(input.restaurant_id), input.customer_name, input.delivery_address, items)))

    @strawberry.mutation
    async def accept_order(self, id: strawberry.ID) -> Order | None:
        return to_order(await call(services.accept(int(id))))

    @strawberry.mutation
    async def mark_order_ready(self, id: strawberry.ID) -> Order | None:
        return to_order(await call(services.mark_ready(int(id))))

    @strawberry.mutation
    async def mark_order_delivered(self, id: strawberry.ID) -> Order | None:
        return to_order(await call(services.mark_delivered(int(id))))

    @strawberry.mutation
    async def cancel_order(self, id: strawberry.ID, reason: str) -> Order | None:
        return to_order(await call(services.cancel(int(id), reason)))


# ---------- подписка ----------

FINAL_STATES = {db.OrderStatus.DELIVERED, db.OrderStatus.CANCELLED}


@strawberry.type
class Subscription:
    @strawberry.subscription
    async def order_status_changed(self, order_id: strawberry.ID) -> AsyncGenerator[Order, None]:
        oid = int(order_id)
        queue = events.subscribe(oid)  # регистрируемся до чтения, чтобы не потерять событие
        try:
            row = await db.get_order(oid)
            if row is None:
                raise GraphQLError(f"Заказ {oid} не найден", extensions={"code": "NOT_FOUND"})
            yield to_order(row)  # текущее состояние
            status = row.status
            while status not in FINAL_STATES:
                event = await queue.get()
                status = event.status
                order = to_order(await db.get_order(oid))
                order.status = status  # состояние из события, а не из БД
                yield order
        finally:
            events.unsubscribe(oid, queue)


schema = strawberry.Schema(query=Query, mutation=Mutation, subscription=Subscription)
