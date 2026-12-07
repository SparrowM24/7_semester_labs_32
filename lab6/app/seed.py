"""Заполнение базы: python -m app.seed"""
import asyncio
import random
from decimal import Decimal

from app import db, services

STATUSES = list(db.OrderStatus)  # по 20 заказов в каждом из 5 состояний


async def main() -> None:
    await db.create_tables()
    if await db.list_restaurants():
        print("База уже заполнена")
        return
    random.seed(6)
    async with db.Session.begin() as s:
        for r in range(1, 6):
            restaurant = db.Restaurant(name=f"Ресторан {r}", address=f"ул. Ленина, {r * 10}")
            s.add(restaurant)
            await s.flush()
            for d in range(1, 11):
                s.add(db.Dish(restaurant_id=restaurant.id, name=f"Блюдо {d} ресторана {r}",
                              price=Decimal(random.randrange(150, 1500, 10))))

    for i in range(100):
        restaurant_id = i % 5 + 1
        dishes = await db.list_dishes(restaurant_id)
        items = [(d.id, random.randint(1, 3)) for d in random.sample(dishes, random.randint(1, 3))]
        order = await services.create_order(restaurant_id, f"Клиент {i + 1}",
                                            f"ул. Мира, {i + 1}", items)
        status = STATUSES[i % 5]
        if status is db.OrderStatus.CANCELLED:
            if i % 2:  # часть заказов отменяем после принятия
                await services.accept(order.id)
            await services.cancel(order.id, "Клиент передумал")
            continue
        steps = [services.accept, services.mark_ready, services.mark_delivered]
        for step in steps[:STATUSES.index(status)]:
            await step(order.id)
    print("Создано: 5 ресторанов, 50 блюд, 100 заказов")


if __name__ == "__main__":
    asyncio.run(main())
