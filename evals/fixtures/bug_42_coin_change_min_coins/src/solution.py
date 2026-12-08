def min_coins(coins: list[int], amount: int) -> int:
    count = 0
    for c in sorted(coins, reverse=True):
        take, amount = divmod(amount, c)
        count += take
    return count if amount == 0 else -1
