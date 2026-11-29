"""Replaceable geometric classification and conservative single-hand continuity."""

from __future__ import annotations

from math import acos, degrees, hypot

from airboard.domain.vision import Candidate, Hand, Point, Pose, VisionSettings


def distance(a: Point, b: Point) -> float:
    """Euclidean distance in the caller's coordinate space."""
    return hypot(a.x - b.x, a.y - b.y)


def angle(a: Point, b: Point, c: Point) -> float:
    denominator = distance(a, b) * distance(c, b)
    if denominator < 1e-9:
        raise ValueError("Degenerate finger geometry.")
    cosine = ((a.x - b.x) * (c.x - b.x) + (a.y - b.y) * (c.y - b.y)) / denominator
    return degrees(acos(max(-1.0, min(1.0, cosine))))


class GeometryClassifier:
    """Resolve fist/pinch/palm conflicts using pixel-corrected joint geometry."""

    def __init__(self, settings: VisionSettings) -> None:
        self._settings = settings

    def classify(self, hand: Hand, width: int, height: int) -> Candidate:
        """Reject degenerate/ambiguous shapes without inventing a confidence score."""
        points = tuple(Point(p.x * width, p.y * height) for p in hand.landmarks)
        palm = distance(points[5], points[17])
        if palm < max(width, height) * 0.01:
            return Candidate(Pose.UNKNOWN, 1.0)
        ratio = distance(points[4], points[8]) / palm
        extended, folded = [], []
        try:
            for mcp in (5, 9, 13, 17):
                pip = angle(points[mcp], points[mcp + 1], points[mcp + 2])
                dip = angle(points[mcp + 1], points[mcp + 2], points[mcp + 3])
                reach = distance(points[mcp + 3], points[0]) / max(
                    distance(points[mcp + 1], points[0]), 1e-9
                )
                extended.append(min(pip, dip) >= self._settings.extended_angle and reach > 1.1)
                folded.append(pip <= self._settings.folded_angle and reach < 1.0)
        except ValueError:
            return Candidate(Pose.UNKNOWN, ratio)
        if all(folded):
            pose = Pose.FIST
        elif ratio < self._settings.pinch_leave and not folded[0] and not all(extended[1:]):
            pose = Pose.PINCH
        elif ratio >= self._settings.pinch_leave and all(extended):
            pose = Pose.PALM
        elif ratio >= self._settings.pinch_leave and all(extended[:2]) and all(folded[2:]):
            pose = Pose.TWO
        elif ratio >= self._settings.pinch_leave and extended[0] and all(folded[1:]):
            pose = Pose.INDEX
        else:
            pose = Pose.UNKNOWN
        return Candidate(pose, ratio)


class HandSelector:
    """Lock by wrist proximity and label consistency; ambiguity fails closed."""

    def __init__(self, settings: VisionSettings) -> None:
        self._settings = settings
        self._previous: Hand | None = None
        self._label: str | None = None

    def reset(self) -> None:
        """Invalidate continuity on loss, time discontinuity or frame resize."""
        self._previous = None
        self._label = None

    def select(self, hands: tuple[Hand, ...], width: int = 1, height: int = 1) -> Hand | None:
        """Select at most one hand; never switch identity within the same call."""
        previous = self._previous
        self._previous = None
        if not hands or len(hands) > 2:
            return None
        if previous is None:
            eligible = [
                h
                for h in hands
                if h.score >= self._settings.handedness_score
                and self._settings.preferred_hand in ("auto", h.handedness)
            ]
            if len(eligible) != 1:
                return None
            selected = eligible[0]
            self._label = selected.handedness
        else:
            scale = max(width, height)

            def wrist_distance(h: Hand) -> float:
                return hypot(
                    (h.landmarks[0].x - previous.landmarks[0].x) * width / scale,
                    (h.landmarks[0].y - previous.landmarks[0].y) * height / scale,
                )

            ranked = sorted(hands, key=wrist_distance)
            selected = ranked[0]
            if wrist_distance(selected) > self._settings.wrist_jump:
                return None
            if (
                len(ranked) == 2
                and wrist_distance(ranked[1]) - wrist_distance(selected)
                < self._settings.identity_margin
            ):
                return None
            if (
                selected.score >= self._settings.handedness_score
                and selected.handedness != self._label
            ):
                return None
        self._previous = selected
        return selected
