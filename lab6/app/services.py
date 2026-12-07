"""Бизнес-операции с заказами (без strawberry)."""
from sqlalchemy import select

from app import events
from app.db import Dish, Order, OrderItem, OrderStatus, Restaurant, Session

S = OrderStatus


class NotFound(Exception):
    pass


class TransitionNotAllowed(Exception):
    pass


class OrderValidationError(Exception):
    pass


# событие -> (из каких состояний, в какое)  — таблица 3
TRANSITIONS = {
    "accept": ({S.CREATED}, S.ACCEPTED),
    "mark_ready": ({S.ACCEPTED}, S.READY),
    "mark_delivered": ({S.READY}, S.DELIVERED),
    "cancel": ({S.CREATED, S.ACCEPTED}, S.CANCELLED),
}


async def create_order(restaurant_id: int, customer_name: str, delivery_address: str,
                       items: list[tuple[int, int]]) -> Order:
    """items – список пар (dish_id, quantity)."""
    if not customer_name.strip() or not delivery_address.strip():
        raise OrderValidationError("Не указаны имя клиента или адрес доставки")
    if not 1 <= len(items) <= 10:
        raise OrderValidationError("В заказе должно быть от 1 до 10 позиций")
    dish_ids = [dish_id for dish_id, _ in items]
    if len(set(dish_ids)) != len(dish_ids):
        raise OrderValidationError("Блюдо может входить в заказ только одной позицией")
    for _, quantity in items:
        if not 1 <= quantity <= 20:
            raise OrderValidationError("Количество порций должно быть от 1 до 20")

    async with Session.begin() as s:
        if await s.get(Restaurant, restaurant_id) is None:
            raise NotFound(f"Ресторан {restaurant_id} не найден")
        dishes = {d.id: d for d in await s.scalars(select(Dish).where(Dish.id.in_(dish_ids)))}
        for dish_id in dish_ids:
            if dish_id not in dishes:
                raise NotFound(f"Блюдо {dish_id} не найдено")
            if dishes[dish_id].restaurant_id != restaurant_id:
                raise OrderValidationError(f"Блюдо {dish_id} не принадлежит ресторану {restaurant_id}")

        order = Order(restaurant_id=restaurant_id, customer_name=customer_name,
                      delivery_address=delivery_address, status=S.CREATED,
                      total=sum(dishes[d].price * q for d, q in items))
        s.add(order)
        await s.flush()  # получить order.id
        s.add_all(OrderItem(order_id=order.id, dish_id=d, quantity=q, price=dishes[d].price)
                  for d, q in items)
    return order


async def _transition(order_id: int, event: str, reason: str | None = None) -> Order:
    allowed_from, new_status = TRANSITIONS[event]
    async with Session.begin() as s:
        order = await s.get(Order, order_id, with_for_update=True)
        if order is None:
            raise NotFound(f"Заказ {order_id} не найден")
        if order.status not in allowed_from:
            raise TransitionNotAllowed(
                f"Событие {event} недопустимо в состоянии {order.status.value}")
        order.status = new_status
        if reason is not None:
            order.cancel_reason = reason
    # после фиксации транзакции
    events.publish(events.OrderStatusChanged(order.id, new_status))
    return order


async def accept(order_id: int) -> Order:
    return await _transition(order_id, "accept")


async def mark_ready(order_id: int) -> Order:
    return await _transition(order_id, "mark_ready")


async def mark_delivered(order_id: int) -> Order:
    return await _transition(order_id, "mark_delivered")


async def cancel(order_id: int, reason: str) -> Order:
    if not 3 <= len(reason.strip()) <= 200:
        raise OrderValidationError("Причина отмены должна быть длиной от 3 до 200 символов")
    return await _transition(order_id, "cancel", reason.strip())
