def largest_rectangle_area(heights: list[int]) -> int:
    best = max(heights, default=0)
    for i in range(len(heights) - 1):
        best = max(best, 2 * min(heights[i], heights[i + 1]))
    return best
