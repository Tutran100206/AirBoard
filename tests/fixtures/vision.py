"""Articulated, generated hand landmarks shared by tests and the benchmark."""

from airboard.domain.vision import Hand, Landmark, Pose


def hand(pose: Pose = Pose.INDEX, ratio: float = 1.0) -> Hand:
    """Independent articulated skeleton: straight or hooked finger chains."""
    points = [Landmark(0.5, 0.85, 0.0)] * 21
    points[1:5] = [Landmark(x, y, 0) for x, y in [(0.3, 0.7), (0.25, 0.6), (0.2, 0.5), (0.15, 0.4)]]
    extended = {
        Pose.INDEX: (True, False, False, False),
        Pose.PINCH: (True, False, False, False),
        Pose.TWO: (True, True, False, False),
        Pose.PALM: (True, True, True, True),
        Pose.FIST: (False, False, False, False),
    }[pose]
    for mcp, x, straight in zip((5, 9, 13, 17), (0.35, 0.45, 0.55, 0.65), extended, strict=True):
        coords = (
            [(x, 0.6), (x, 0.45), (x, 0.3), (x, 0.15)]
            if straight
            else [(x, 0.6), (x, 0.45), (x + 0.03, 0.6), (x + 0.02, 0.72)]
        )
        points[mcp : mcp + 4] = [Landmark(a, b, 0) for a, b in coords]
    if pose == Pose.PINCH:
        points[4] = Landmark(points[8].x + 0.3 * ratio, points[8].y, 0)
    return Hand(tuple(points), "Right", 0.95)
