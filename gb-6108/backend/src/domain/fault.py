"""断电阶段与故障页成像。

事件名与 :class:`~src.domain.image.Image` 的撕裂/损坏操作集中在此，
供逐页巡检（scenario）与整笔对账（ledger）共用。
"""

from .image import Image

EVENTS = {
    "complete": "写入完成",
    "torn": "目标页撕裂",
    "both": "双份损坏",
    "before_shadow": "双写前断电",
    "before_target": "目标写入前断电",
    "stale": "双写区只剩旧代",
    "disagree": "同代副本冲突",
}


def fault_images(page, prefix_bytes):
    """按故障阶段造出目标页与双写页，并给出可信持久代。

    返回 ``(durable_generation, target_image, shadow_image|None, written_bytes|None)``。
    """
    key, generation, event = page["page"], page["generation"], page["event"]
    prior = Image.seal(key, generation - 1, page["before"])
    intended = Image.seal(key, generation, page["after"])
    # Tear must leave at least the final byte unwritten for a multi-byte page.
    written = min(prefix_bytes, len(intended.data) - 1)
    broken = intended.torn(prior, written)
    match event:
        case "complete":
            return generation, intended, intended, None
        case "torn":
            return generation, broken, intended, written
        case "both":
            return generation, broken.damaged(), intended.damaged(), written
        case "before_shadow":
            return generation - 1, prior, None, None
        case "before_target":
            return generation, prior, intended, None
        case "stale":
            return generation, broken.damaged(), prior, written
        case "disagree":
            divergent = Image.seal(key, generation, page["after"] + " / 对侧登记")
            return generation, intended, divergent, None
