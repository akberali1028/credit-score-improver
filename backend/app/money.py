def inr(amount: int | float) -> str:
    """Indian digit grouping: 132800 -> '₹1,32,800'."""
    sign, n = ("-" if amount < 0 else ""), str(round(abs(amount)))
    head, tail = n[:-3], n[-3:]
    groups = []
    while len(head) > 2:
        head, groups = head[:-2], [head[-2:], *groups]
    return f"₹{sign}" + ",".join(([head] if head else []) + groups + [tail])
