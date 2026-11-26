import { api } from "../api/workbench.js";
import { errorText, field } from "../components/common/fields.js";
import { empty, pageHeading, section } from "../components/common/panel.js";
import { resultTable, table } from "../components/common/table.js";
import { submit } from "../hooks/submit.js";
import { el } from "../utils/dom.js";
import { cell, download, time } from "../utils/format.js";

const SESSION_RECOVERED = "整笔恢复";
const PAGE_HELD = "不采用（整笔隔离）";

function badge(text, tone) {
  return el("span", {class: `badge badge-${tone}`, "data-tone": tone}, text);
}

function reviewForm(id, saved) {
  const form = el("form", {id: "review-form"},
    field("复核意见", el("textarea", {name: "note", required: true, minlength: 3, maxlength: 500, rows: 3})),
    errorText(), el("button", {type: "submit"}, "签署复核"));
  submit(form, async values => saved(await api.submitReview(id, {note: values.get("note")})));
  return form;
}

function signature(review) {
  return el("div", {"data-testid": "reviewed", class: "signature"},
    el("strong", {}, `已签署 · ${review.actor}`), el("p", {}, review.note), el("time", {}, time(review.created_at)));
}

function sessionLedger(sessionRows) {
  const headings = ["启闭号", "启闭顺序", "凭证状态", "涉及页", "可复原页", "受阻页", "结论", "卡点说明", "采用文本"];
  const rows = sessionRows.map(row => [
    el("strong", {}, row["启闭号"]),
    row["启闭顺序"],
    badge(row["凭证状态"], row["凭证状态"].startsWith("晚到") ? "late" :
      row["凭证状态"] === "未到" ? "blocked" : "ok"),
    row["涉及页"],
    row["可复原页"],
    badge(cell(row["受阻页"]), row["受阻页"] ? "blocked" : "ok"),
    badge(row["结论"], row["结论"] === SESSION_RECOVERED ? "ok" : "blocked"),
    row["卡点说明"] ? el("p", {class: "block-reason"}, row["卡点说明"]) : "—",
    row["采用文本"] ? el("code", {}, row["采用文本"]) : "—",
  ]);
  return table(headings, rows, "修复隔离单·启闭会话对账");
}

function pageLedger(rows) {
  const headings = [...new Set(rows.flatMap(Object.keys))];
  const records = rows.map(row => headings.map(key => {
    if (key === "结论" || key === "页处置") {
      const blocked = row[key] === "隔离";
      return badge(row[key], blocked ? "blocked" : "ok");
    }
    if (key === "是否采用") {
      const held = row[key] === PAGE_HELD;
      return badge(row[key], held ? "blocked" : "ok");
    }
    return cell(row[key]);
  }));
  return table(headings, records, "修复隔离单·页面采用明细");
}

function resultBody(run) {
  const result = run.result;
  if (!result.session_rows) {
    return section("业务结果明细", result.rows.length ? resultTable(result.rows) : empty("此批次无明细。"));
  }
  return [
    result.replay_note ? el("div", {class: "replay-note", "data-testid": "replay-note"},
      el("strong", {}, "复演提示"), el("p", {}, result.replay_note)) : null,
    section("修复隔离单·每笔启闭恢复或卡点", sessionLedger(result.session_rows)),
    section("页面采用明细（整笔隔离时可复原页也不采用）", pageLedger(result.rows)),
  ];
}

export async function evidencePage(config, user, route) {
  const runs = (await api.runs()).filter(item => item.status === "done");
  const run = route.id ? await api.run(route.id) : runs[0];
  if (!run?.result) return el("div", {class: "page"},
    pageHeading(config.modules[3], null), empty("成功执行一个批次后可以查看、签核和下载证据。"),
    el("a", {href: "#runs"}, config.modules[2]));

  const review = await api.review(run.id);
  const issue = errorText();
  const button = el("button", {type: "button", onclick: async () => {
    button.disabled = true;
    issue.textContent = "";
    try {
      await download(await api.export(run.id), `evidence-${run.id}.json`);
    } catch (error) {
      issue.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  }}, "导出证据");
  const signing = el("div", {});
  signing.append(review ? signature(review) : user.role === "reviewer" ?
    reviewForm(run.id, data => signing.replaceChildren(signature(data))) : empty("待复核员签署。"));
  const options = el("select", {"aria-label": "选择已完成的批次", onchange: event => {
    location.hash = `evidence/${event.target.value}`;
  }}, runs.map(item => el("option", {value: item.id, selected: item.id === run.id}, `#${item.id} ${item.case_title}`)));
  return el("div", {class: "page evidence"},
    pageHeading(config.modules[3], run.case_title, button),
    issue, options,
    el("section", {class: "feature evidence-summary"}, el("div", {}, el("h2", {}, "批次判定"), el("p", {}, run.result.summary)),
      el("details", {}, el("summary", {}, "证据摘要"), el("code", {}, run.digest))),
    el("dl", {class: "metrics"}, Object.entries(run.result.metrics).map(([label, value]) =>
      el("div", {}, el("dt", {}, label), el("dd", {}, cell(value))))),
    resultBody(run),
    section("复核签署", signing));
}
