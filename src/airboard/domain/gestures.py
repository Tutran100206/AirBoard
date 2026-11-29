"""Replaceable geometric classification and conservative single-hand continuity."""

from __future__ import annotations

from math import acos, degrees, dist, hypot

from airboard.domain.vision import Candidate, Hand, Landmark, Pose, VisionSettings

type _Joint = tuple[float, float, float]


def _image_joint(point: Landmark, width: int, height: int) -> _Joint:
    return point.x * width, point.y * height, point.z * width


def _angle(a: _Joint, b: _Joint, c: _Joint) -> float:
    denominator = dist(a, b) * dist(c, b)
    if denominator < 1e-9:
        raise ValueError("Degenerate finger geometry.")
    cosine = sum((x - y) * (z - y) for x, y, z in zip(a, b, c, strict=True)) / denominator
    return degrees(acos(max(-1.0, min(1.0, cosine))))


class GeometryClassifier:
    """Resolve fist/pinch/palm conflicts using three-dimensional joint geometry."""

    def __init__(self, settings: VisionSettings) -> None:
        self._settings = settings

    def classify(self, hand: Hand, width: int, height: int) -> Candidate:
        """Reject degenerate/ambiguous shapes without inventing a confidence score."""
        image = tuple(_image_joint(p, width, height) for p in hand.landmarks)
        if max(dist(image[5][:2], image[17][:2]), dist(image[0][:2], image[9][:2])) <= (
            max(width, height) * 0.01
        ):
            return Candidate(Pose.UNKNOWN, 1.0)
        palm = max(dist(image[5], image[17]), dist(image[0], image[9]))
        ratio = dist(image[4], image[8]) / palm
        points = (
            tuple((p.x, p.y, p.z) for p in hand.world_landmarks)
            if hand.world_landmarks is not None
            else image
        )
        extended, folded, open_fingers = [], [], []
        palm_angle = max(115, self._settings.extended_angle - 25)
        try:
            for mcp in (5, 9, 13, 17):
                pip = _angle(points[mcp], points[mcp + 1], points[mcp + 2])
                dip = _angle(points[mcp + 1], points[mcp + 2], points[mcp + 3])
                reach = dist(points[mcp + 3], points[0]) / max(
                    dist(points[mcp + 1], points[0]), 1e-9
                )
                extended.append(
                    pip >= self._settings.extended_angle
                    and dip >= self._settings.extended_angle - 15
                    and reach > 1.1
                )
                folded.append(
                    (pip <= self._settings.folded_angle and reach < 1.0)
                    or (pip <= self._settings.folded_angle + 15 and reach < 0.9)
                )
                open_fingers.append(
                    dip >= palm_angle
                    and (
                        (pip >= palm_angle and reach > 1.05)
                        or (pip >= self._settings.folded_angle and reach >= 1.35)
                    )
                )
        except ValueError:
            return Candidate(Pose.UNKNOWN, ratio)
        # Metric estimates can separate touching tips in oblique hands. Use image depth
        # for contact and require the curled index to reach beyond its knuckle.
        index_reaches = dist(image[8], image[0]) > 1.10 * dist(image[5], image[0])
        pinch = index_reaches and ratio < self._settings.pinch_leave
        if all(folded) and not pinch:
            pose = Pose.FIST
        elif pinch and (not extended[0] or not all(open_fingers[1:])):
            pose = Pose.PINCH
        elif ratio >= self._settings.pinch_leave and all(open_fingers):
            pose = Pose.PALM
        elif ratio >= self._settings.pinch_leave and all(extended[:2]) and all(folded[2:]):
            pose = Pose.TWO
        elif ratio >= self._settings.pinch_leave and extended[0] and all(folded[1:]):
            pose = Pose.INDEX
        else:
            pose = Pose.UNKNOWN
        return Candidate(pose, ratio)


class ThumbIndexClassifier:
    """Use thumb contact and index geometry for the whiteboard pointer."""

    def __init__(self, settings: VisionSettings) -> None:
        self._settings = settings

    def classify(self, hand: Hand, width: int, height: int) -> Candidate:
        """Normalize three-dimensional contact by the index finger's length."""
        wrist, thumb, knuckle, pip, dip, tip = (
            _image_joint(hand.landmarks[i], width, height) for i in (0, 4, 5, 6, 7, 8)
        )
        bones = (dist(knuckle, pip), dist(pip, dip), dist(dip, tip))
        projected_size = max(dist(wrist[:2], knuckle[:2]), dist(knuckle[:2], tip[:2]))
        if projected_size <= max(width, height) * 0.01:
            return Candidate(Pose.UNKNOWN, 1.0)
        reach = dist(tip, knuckle)
        if min(bones) <= 1e-6:
            # A usable tip can keep pointing, but a corrupted joint cannot qualify a tap.
            if reach >= 0.25 * projected_size:
                return Candidate(Pose.INDEX, 0.0)
            return Candidate(Pose.UNKNOWN, 1.0)
        length = sum(bones)
        ratio = dist(thumb, tip) / length
        # A foreshortened pointer stays usable. Curl only disqualifies a close-contact command.
        tucked = reach < 0.55 * length and dist(tip, wrist) <= 1.05 * dist(knuckle, wrist)
        pose = Pose.PINCH if ratio < self._settings.pinch_leave and not tucked else Pose.INDEX
        return Candidate(pose, ratio)


class HandSelector:
    """Lock by wrist proximity and label consistency; ambiguity fails closed."""

    def __init__(self, settings: VisionSettings, *, fast_motion: bool = False) -> None:
        self._settings = settings
        self._fast_motion = fast_motion
        self._previous: Hand | None = None
        self._label: str | None = None
        self._exclusive = False

    def reset(self) -> None:
        """Invalidate continuity on loss, time discontinuity or frame resize."""
        self._previous = None
        self._label = None
        self._exclusive = False

    @property
    def can_recover(self) -> bool:
        """A brief gap can only preserve an exclusive, confidently labeled wrist anchor."""
        previous = self._previous
        return (
            self._exclusive
            and previous is not None
            and previous.handedness == self._label
            and previous.score >= self._settings.handedness_score
        )

    def select(
        self,
        hands: tuple[Hand, ...],
        width: int = 1,
        height: int = 1,
        *,
        recovering: bool = False,
        retain_on_jump: bool = False,
    ) -> Hand | None:
        """Select at most one hand; never switch identity within the same call."""
        if recovering and (
            not self.can_recover
            or len(hands) != 1
            or hands[0].handedness != self._label
            or hands[0].score < self._settings.handedness_score
        ):
            self.reset()
            return None
        previous = self._previous
        exclusive, self._exclusive = self._exclusive, len(hands) == 1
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
            limit = self._settings.wrist_jump
            fast_match = (
                self._fast_motion
                and not recovering
                and exclusive
                and self._exclusive
                and previous.handedness == selected.handedness == self._label
                and min(previous.score, selected.score) >= self._settings.handedness_score
            )
            if fast_match:
                limit = max(limit, min(0.4, 1.5 * limit))
            if wrist_distance(selected) > limit:
                if fast_match and retain_on_jump:
                    # Reject the observation while keeping the last trusted recovery anchor.
                    self._previous = previous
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
