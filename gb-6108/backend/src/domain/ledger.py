"""整笔启闭会话的凭证对账与级联隔离。

页副本的选择沿用 :mod:`src.domain.recovery`（页号、代次、校验和与已知持久线），
本模块只负责在页处置之上做整笔裁决：

1. 凭证确认落盘，且会话涉及的每个日志页都能复原，才整笔采用新内容；
2. 共用日志页按启闭顺序处理，依赖缺页操作的后续会话一并隔离，无关会话照常恢复；
3. 晚到的落盘凭证在本批复演中视为已落盘，原批次证据保持不变。
"""

from dataclasses import dataclass

from .fault import EVENTS, fault_images
from .recovery import choose_copy

# 凭证落盘状态
VOUCHER_PRESENT = "已落盘"
VOUCHER_MISSING = "未到"
VOUCHER_LATE = "晚到（复演补入）"

# 整笔裁决
SESSION_RECOVERED = "整笔恢复"
SESSION_ISOLATED = "整笔隔离"

# 页面是否随会话采用
PAGE_ADOPTED = "采用"
PAGE_HELD = "不采用（整笔隔离）"


@dataclass(frozen=True)
class PageOutcome:
    session_id: str
    key: str
    generation: int
    event: str
    durable: int
    target: object
    shadow: object | None
    written: int | None
    decision: object
    blocked: bool
    block_reason: str | None


@dataclass(frozen=True)
class SessionOutcome:
    session_id: str
    order: int
    voucher: str
    pages: tuple[PageOutcome, ...]
    conclusion: str
    reason: str | None

    @property
    def recovered(self):
        return self.conclusion == SESSION_RECOVERED

    @property
    def touched_keys(self):
        return [outcome.key for outcome in self.pages]

    @property
    def adopted_text(self):
        if not self.recovered:
            return None
        return "；".join(
            f"{outcome.key}={outcome.decision.image.data.decode()}" for outcome in self.pages
        )


def _page_outcomes(session_id, entries, prefix_bytes):
    outcomes = []
    for entry in entries:
        durable, target, shadow, written = fault_images(entry, prefix_bytes)
        decision = choose_copy(entry["page"], durable, target, shadow)
        blocked = decision.label == "隔离"
        reason = decision.note if blocked else None
        outcomes.append(PageOutcome(
            session_id=session_id, key=entry["page"], generation=entry["generation"],
            event=entry["event"], durable=durable, target=target, shadow=shadow,
            written=written, decision=decision, blocked=blocked, block_reason=reason,
        ))
    return outcomes


def reconcile(sessions, present_vouchers, late_vouchers, prefix_bytes):
    """按启闭顺序对账，返回每个会话的整笔裁决。

    ``sessions`` 为已校验的会话列表，每个会话含 ``session`` 与 ``entries``；
    ``present_vouchers`` 是首批已确认落盘的凭证；
    ``late_vouchers`` 是本批复演才补到的落盘凭证；
    两者都未列出的会话视为凭证未到，直接隔离。
    """
    present_vouchers = set(present_vouchers)
    late_vouchers = set(late_vouchers)
    # key -> 最近一次触碰该页的会话，用于共用日志页的级联隔离。
    last_owner = {}
    conclusions = {}
    results = []
    for order, session in enumerate(sessions, start=1):
        session_id = session["session"]
        outcomes = _page_outcomes(session_id, session["entries"], prefix_bytes)
        if session_id in late_vouchers:
            voucher = VOUCHER_LATE
        elif session_id in present_vouchers:
            voucher = VOUCHER_PRESENT
        else:
            voucher = VOUCHER_MISSING

        reasons = []
        for outcome in outcomes:
            if outcome.blocked:
                reasons.append(f"{outcome.key} 无法复原：{outcome.block_reason}")

        # 共用页按启闭顺序：上游会话在该页被隔离，依赖同一页的本会话一并隔离。
        upstream = []
        for outcome in outcomes:
            owner = last_owner.get(outcome.key)
            if owner is not None and owner != session_id and owner not in upstream:
                upstream.append(owner)
        for owner in upstream:
            if conclusions.get(owner) == SESSION_ISOLATED:
                reasons.append(f"共用日志页的上游会话 {owner} 已隔离，依赖操作一并隔离")

        # 凭证未到不能确认整笔落盘；晚到凭证在本批复演已补到，等同落盘，仅保留来源标记。
        if voucher == VOUCHER_MISSING:
            reasons.append("落盘凭证未到，不能确认整笔落盘")

        conclusion = SESSION_RECOVERED if not reasons else SESSION_ISOLATED
        conclusions[session_id] = conclusion
        results.append(SessionOutcome(
            session_id=session_id, order=order, voucher=voucher, pages=tuple(outcomes),
            conclusion=conclusion, reason="；".join(reasons) if reasons else None,
        ))
        for outcome in outcomes:
            last_owner[outcome.key] = session_id
    return results


def page_rows(session_outcomes):
    rows = []
    recovered_ids = {item.session_id for item in session_outcomes if item.recovered}
    for outcome in session_outcomes:
        session_recovered = outcome.session_id in recovered_ids
        for page in outcome.pages:
            rows.append({
                "启闭号": page.session_id,
                "页号": page.key,
                "掉电阶段": EVENTS[page.event],
                "持久代": page.durable,
                "目标代": page.target.generation,
                "目标校验": "通过" if page.target.valid(page.key) else "损坏",
                "双写代": page.shadow.generation if page.shadow else None,
                "双写校验": (
                    ("通过" if page.shadow.valid(page.key) else "损坏")
                    if page.shadow else "无副本"
                ),
                "前缀写入字节": page.written,
                "页处置": page.decision.label,
                "处置说明": page.decision.note,
                "是否采用": PAGE_ADOPTED if session_recovered else PAGE_HELD,
                "读取文本": page.decision.image.data.decode() if page.decision.image else None,
            })
    return rows


def ledger_rows(session_outcomes):
    rows = []
    for outcome in session_outcomes:
        blocked = sum(1 for page in outcome.pages if page.blocked)
        rows.append({
            "启闭号": outcome.session_id,
            "启闭顺序": outcome.order,
            "凭证状态": outcome.voucher,
            "涉及页": "、".join(outcome.touched_keys),
            "可复原页": len(outcome.pages) - blocked,
            "受阻页": blocked,
            "结论": outcome.conclusion,
            "卡点说明": outcome.reason,
            "采用文本": outcome.adopted_text,
        })
    return rows
