"""Exercise the Phase 2/3 boundary with in-memory synthetic vision input."""

from dataclasses import replace

from airboard.application.drawing import DrawingSession
from airboard.application.vision import Frame, VisionPipeline
from airboard.domain.canvas import CanvasDocument, InkStyle
from airboard.domain.commands import CommandManager
from airboard.domain.geometry import Point
from airboard.domain.gesture_state import Action
from airboard.domain.vision import Landmark, Pose, VisionSettings
from tests.fixtures.vision import hand


def test_observed_loss_commits_once_and_reacquisition_cannot_bridge_strokes() -> None:
    vision = VisionPipeline(VisionSettings(), mirror=False)
    drawing = DrawingSession(CommandManager(CanvasDocument.blank(200, 100)))
    ink = InkStyle((8, 50, 72, 255), 6)
    epoch: int | None = None
    retired: int | None = None
    samples = [Pose.INDEX] * 6 + [Pose.PINCH] * 5 + [None]
    samples += [Pose.PINCH] * 12 + [Pose.INDEX] * 6 + [Pose.PINCH] * 5 + [None]
    actions: list[Action] = []
    for frame_id, pose in enumerate(samples):
        frame = Frame(frame_id, frame_id * 33_333_333, 8, 8, bytes(192))
        hands = () if pose is None else (hand(pose, 0.2),)
        if hands and frame_id >= 24:
            shifted = tuple(Landmark(p.x + 0.2, p.y, p.z) for p in hands[0].landmarks)
            hands = (replace(hands[0], landmarks=shifted),)
        _, event = vision.process(frame, hands)
        actions.append(event.action)
        if event.action in (Action.BEGIN, Action.UPDATE):
            assert event.point is not None
            mapped = Point(event.point.x * 200, event.point.y * 100)
            if event.action == Action.BEGIN:
                epoch = drawing.begin_pen(mapped, ink)
                if retired is not None:
                    assert not drawing.update(retired, Point(199, 99))
            else:
                assert epoch is not None and drawing.update(epoch, mapped)
        elif event.action == Action.END:
            assert epoch is not None and drawing.finish(epoch)
            retired, epoch = epoch, None
        if 11 <= frame_id < 24:
            assert len(drawing.document.page.strokes) == 1 and drawing.preview.ink is None

    assert actions.count(Action.BEGIN) == actions.count(Action.END) == 2
    first, second = drawing.document.page.strokes
    assert first.id != second.id and first.style == second.style == ink
    assert max(p.x for p in first.points) < min(p.x for p in second.points)
    assert drawing.undo() and drawing.document.page.strokes == (first,)
    assert drawing.redo() and drawing.document.page.strokes == (first, second)
