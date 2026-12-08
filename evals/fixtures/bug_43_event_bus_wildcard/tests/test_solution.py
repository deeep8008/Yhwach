from src.solution import EventBus


def test_event_bus_wildcards():
    seen: list[str] = []
    bus = EventBus()
    h1 = lambda t, p: seen.append(f"exact:{t}")
    h2 = lambda t, p: seen.append(f"star:{t}")
    h3 = lambda t, p: seen.append(f"hash:{t}")
    bus.subscribe("orders.created", h1)
    bus.subscribe("orders.*", h2)
    bus.subscribe("orders.#", h3)

    assert bus.publish("orders.created", {}) == 3
    seen.clear()
    assert bus.publish("orders.eu.shipped", {}) == 1
    assert seen == ["hash:orders.eu.shipped"]

    bus.unsubscribe("orders.#", h3)
    assert bus.publish("orders.eu.shipped", {}) == 0
