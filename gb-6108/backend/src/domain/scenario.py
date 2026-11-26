import re

from .fault import EVENTS, fault_images  # 向后兼容：历史调用方从 scenario 取这两个名字
from .fixtures import FIXTURES
from .recovery import choose_copy
from . import ledger


CONFIG = {
    "title": "闸北水工·启闭日志双写巡检",
    "team": "闸北水工 9 人闸控值守与数据库巡检组",
    "description": "在值守交班前识别撕裂、旧代或双损日志页，按落盘凭证整笔对账，生成可修复与隔离清单。",
    "direction": "双写缓冲、凭证对账与启闭事务整笔恢复",
    "mechanism": "字节级部分写入与页号、代次、内容校验；凭证确认落盘且相关页都能复原才整笔采用，共用页按启闭顺序级联隔离。",
    "modules": ["启闭值守", "故障页清单", "双写复核", "修复隔离单"],
    "unit": "掉电巡检单",
    "max_parameter": 128,
    "parameter_label": "撕裂写入前缀（字节，1–128）",
    "default_parameter": 6,
    "facts": ["整笔恢复", "整笔隔离", "凭证对账"],
    "palette": 8,
    "fixture": "GT-N1-1125 / 北一闸（整笔对账）",
}

KEY_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,32}")
SESSION_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,40}")
TEXT_LIMIT = 120
MAX_PAGES = 80
MAX_SESSIONS = 40


def _check_page_entry(page):
    if not isinstance(page, dict):
        raise ValueError("日志页需为对象")
    key = page.get("page")
    if not isinstance(key, str) or not re.fullmatch(KEY_PATTERN, key):
        raise ValueError("日志页号须仅含 1 至 32 位 ASCII 字母、数字、连字符或下划线")
    if type(page.get("generation")) is not int or not 1 <= page["generation"] <= 1_000_000:
        raise ValueError("generation 需为 1 至 1000000 的整数")
    event = page.get("event")
    if not isinstance(event, str) or event not in EVENTS:
        raise ValueError("不支持该断电阶段")
    for name in ("before", "after"):
        value = page.get(name)
        if not isinstance(value, str) or not 1 <= len(value) <= TEXT_LIMIT:
            raise ValueError("前后日志内容须各有 1 至 120 字符")
        try:
            value.encode()
        except UnicodeEncodeError:
            raise ValueError("前后日志需为有效 UTF-8") from None


def _check_legacy_pages(pages):
    if not isinstance(pages, list) or not 1 <= len(pages) <= MAX_PAGES:
        raise ValueError(f"pages 需有 1 至 {MAX_PAGES} 个日志页")
    seen = set()
    for page in pages:
        _check_page_entry(page)
        if page["page"] in seen:
            raise ValueError("日志页号须唯一")
        seen.add(page["page"])


def _check_sessions(payload):
    sessions = payload.get("sessions")
    if not isinstance(sessions, list) or not 1 <= len(sessions) <= MAX_SESSIONS:
        raise ValueError(f"sessions 需有 1 至 {MAX_SESSIONS} 个启闭会话")
    session_ids = set()
    page_count = 0
    # 同一日志页在多个会话间复用时，代次必须沿启闭顺序单调递增。
    generation_by_key = {}
    for session in sessions:
        if not isinstance(session, dict):
            raise ValueError("启闭会话需为对象")
        session_id = session.get("session")
        if not isinstance(session_id, str) or not re.fullmatch(SESSION_PATTERN, session_id):
            raise ValueError("启闭号须仅含 1 至 40 位 ASCII 字母、数字、连字符或下划线")
        if session_id in session_ids:
            raise ValueError(f"启闭号 {session_id} 重复")
        session_ids.add(session_id)
        entries = session.get("entries")
        if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_PAGES:
            raise ValueError("每个启闭会话须含 1 至 80 个日志页条目")
        local_keys = set()
        for entry in entries:
            _check_page_entry(entry)
            key = entry["page"]
            if key in local_keys:
                raise ValueError(f"会话 {session_id} 内页号 {key} 重复")
            local_keys.add(key)
            if key in generation_by_key and entry["generation"] <= generation_by_key[key]:
                raise ValueError(f"共用日志页 {key} 的代次须沿启闭顺序递增")
            generation_by_key[key] = entry["generation"]
            page_count += 1
        if page_count > MAX_PAGES:
            raise ValueError(f"一次巡检的日志页条目不能超过 {MAX_PAGES} 个")

    vouchers = payload.get("vouchers", [])
    if not isinstance(vouchers, list) or not all(isinstance(v, str) for v in vouchers):
        raise ValueError("vouchers 需为启闭号字符串数组")
    unknown = set(vouchers) - session_ids
    if unknown:
        raise ValueError(f"凭证指向未知启闭号：{sorted(unknown)}")
    if len(vouchers) != len(set(vouchers)):
        raise ValueError("落盘凭证不可重复登记")

    late = payload.get("late_vouchers", [])
    if not isinstance(late, list) or not all(isinstance(v, str) for v in late):
        raise ValueError("late_vouchers 需为启闭号字符串数组")
    unknown_late = set(late) - session_ids
    if unknown_late:
        raise ValueError(f"晚到凭证指向未知启闭号：{sorted(unknown_late)}")
    overlap = set(vouchers) & set(late)
    if overlap:
        raise ValueError(f"启闭号 {sorted(overlap)} 已在首批落盘，不能再作为晚到凭证")


def normalize(payload):
    if not isinstance(payload, dict):
        raise ValueError("输入需为对象")
    if "sessions" in payload:
        _check_sessions(payload)
        return payload
    _check_legacy_pages(payload.get("pages"))
    return payload


def validate(payload):
    normalize(payload)


def run_legacy(pages, parameter):
    rows = []
    counts = {"已修复": 0, "隔离页": 0, "原页通过": 0}
    metrics_by_decision = {"从双写区修复": "已修复", "隔离": "隔离页", "保留数据页": "原页通过"}
    for page in pages:
        key = page["page"]
        durable, target, shadow, written = fault_images(page, parameter)
        decision = choose_copy(key, durable, target, shadow)
        counts[metrics_by_decision[decision.label]] += 1
        rows.append({
            "页号": key, "掉电阶段": EVENTS[page["event"]], "持久代": durable,
            "目标代": target.generation, "目标校验": "通过" if target.valid(key) else "损坏",
            "双写代": shadow.generation if shadow else None,
            "双写校验": ("通过" if shadow.valid(key) else "损坏") if shadow else "无副本",
            "前缀写入字节": written, "结论": decision.label, "说明": decision.note,
            "读取文本": decision.image.data.decode() if decision.image else None,
        })
    return {
        "summary": f"核查 {len(pages)} 页，修复 {counts['已修复']} 页，隔离 {counts['隔离页']} 页。",
        "metrics": counts,
        "rows": rows,
    }


def run_sessions(payload, parameter):
    sessions = payload["sessions"]
    present = set(payload.get("vouchers", []))
    late = set(payload.get("late_vouchers", []))

    outcomes = ledger.reconcile(sessions, present, late, parameter)

    recovered = sum(1 for item in outcomes if item.recovered)
    isolated = len(outcomes) - recovered
    page_rows = ledger.page_rows(outcomes)
    adopted_pages = sum(1 for row in page_rows if row["是否采用"] == ledger.PAGE_ADOPTED)
    held_pages = len(page_rows) - adopted_pages
    late_count = len(late)
    metrics = {
        "整笔恢复": recovered,
        "整笔隔离": isolated,
        "采用页": adopted_pages,
        "隔离页": held_pages,
        "凭证未到": sum(1 for item in outcomes if item.voucher == ledger.VOUCHER_MISSING),
        "晚到凭证": late_count,
    }
    summary = (
        f"对账 {len(outcomes)} 笔启闭会话，整笔恢复 {recovered} 笔，整笔隔离 {isolated} 笔；"
        f"采用 {adopted_pages} 页、隔离 {held_pages} 页。"
    )
    if late_count:
        summary += f"本批复演补入晚到凭证 {late_count} 张。"
    return {
        "summary": summary,
        "metrics": metrics,
        "rows": page_rows,
        "session_rows": ledger.ledger_rows(outcomes),
        "replay_note": (
            f"晚到凭证 {sorted(late)} 已在本批复演补入并参与对账；首批已签核证据保持原样。"
            if late else None
        ),
    }


def run(payload, parameter, db=None):
    payload = normalize(payload)
    if "sessions" in payload:
        return run_sessions(payload, parameter)
    return run_legacy(payload["pages"], parameter)
