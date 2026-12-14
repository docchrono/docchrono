import {button, element as el} from "./editor.js"

export function words(value) {
  return value.toLowerCase().replaceAll("_", " ").replace(/^./, c => c.toUpperCase())
}

export function when(claim) {
  return claim.temporal.map(t => {
    if (!t.resolved) return t.original_text + " · unresolved"
    if (t.precision === "MONTH") return t.start.slice(0, 7)
    if (t.precision === "YEAR") return t.start.slice(0, 4)
    return t.end && t.end !== t.start ? t.start + " to " + t.end : t.start
  }).join(" / ") || "Undated"
}

export function participants(data, claim) {
  return claim.participants.map(p => ({
    role: p.role, value: p.literal || data.mentions[p.mention_id]?.text || data.entitiesById.get(p.entity_id)?.name || "Unresolved",
    entity: data.entitiesById.get(p.entity_id)
  }))
}

export function taskName(data, item) {
  if (item.kind === "entity_merge_candidate") {
    const [first, second] = item.target_ids.map(id => data.mentions[id]?.text)
    return first === second ? "Compare identities · " + first : "Compare " + first + " and " + second
  }
  if (item.kind === "mention_candidate") return "Check mention · " + data.mentions[item.target_ids[0]].text
  return words(item.kind)
}

export function taskSources(data, item) {
  return item.evidence_span_ids.map(id => {
    const span = data.spans[id]
    return data.docs.get(span.document_id).files[0] + " (" + span.raw_start + ")"
  }).join(" and ")
}

function facts(entries) {
  const list = el("dl")
  for (const [label, value] of entries) {
    if (value != null && value !== "") list.append(el("dt", label), el("dd", value))
  }
  return list
}

function passage(data, text, span, documentId) {
  const doc = data.docs.get(documentId)
  const block = el("div", null, "source")
  block.append(el("h3", doc.files.join(" · ")))
  if (doc.files.length > 1) block.append(el("small", "Identical copies of one document"))
  if (data.sanitized) {
    block.append(el("p", "Full text omitted. Open the original case to select evidence.", "hint"))
    return block
  }
  const paper = el("pre", null, "paper")
  paper.tabIndex = 0
  paper.setAttribute("aria-label", "Source text of " + doc.files[0])
  if (span) {
    const chars = Array.from(text)
    const hit = el("mark", chars.slice(span.raw_start, span.raw_end).join(""))
    paper.append(chars.slice(0, span.raw_start).join(""), hit, chars.slice(span.raw_end).join(""))
    requestAnimationFrame(() => {
      if (paper.isConnected) paper.scrollTop = hit.offsetTop - 44
    })
    const location = [
      "Characters " + span.raw_start + "–" + span.raw_end,
      span.page && "Page " + span.page, span.field, span.paragraph != null && "Paragraph " + (span.paragraph + 1)
    ].filter(Boolean).join(" · ")
    block.append(el("small", location))
  } else {
    paper.textContent = text
  }
  block.append(paper)
  const link = data.decisions.find(d => d.active && d.action === "LINK_SOURCES" && d.target_ids[0] === doc.id)
  if (link) block.append(el("p", words(link.details.relation) + " · " + data.docs.get(link.details.earlier).files.join(", "), "hint"))
  return block
}

function currentSelection(block, span) {
  const paper = block.querySelector("pre")
  const selection = window.getSelection()
  if (!selection.rangeCount || selection.isCollapsed || !paper) return span
  const range = selection.getRangeAt(0)
  if (!paper.contains(range.startContainer) || !paper.contains(range.endContainer)) return span
  const before = document.createRange()
  before.selectNodeContents(paper)
  before.setEnd(range.startContainer, range.startOffset)
  const start = Array.from(before.toString()).length
  return {raw_start: start, raw_end: start + Array.from(range.toString()).length}
}

export async function readRecord(root, data, row, api, open, jump) {
  const append = (...nodes) => root.append(...nodes)
  const actions = el("div", null, "actions review-actions")
  function action(label, change, primary = false) {
    const b = button(label, () => open(label, change), primary ? "primary" : "")
    actions.append(b)
    return b
  }
  function decide(id, status) {
    const previous = data.decisions.find(x => x.id === status.decision_id && x.active && ["ACCEPT", "REJECT"].includes(x.action))
    const subject = {target: id, supersedes: previous?.id}
    if (status.state !== "reviewed") action("Accept", {...subject, action: "accept"}, true)
    if (status.state !== "rejected") action("Reject", {...subject, action: "reject"})
  }
  function addClaim(doc, raw, block, span, claim) {
    if (data.sanitized) return
    const show = (label, editing) => open(label, {action: editing ? "correct" : "add",
      target: editing ? claim.id : "", selection: {doc, raw,
        span: currentSelection(block, editing ? span : null), claim: editing ? claim : null}})
    if (claim && claim.status.state !== "superseded") actions.append(button("Correct", () => show("Correct claim", true)))
    actions.append(button("+ Add claim", () => show("Add claim", false)))
  }
  async function text(id) {
    return (await api("documents/" + encodeURIComponent(id))).text
  }
  function showNotes(id) {
    const notes = data.decisions.filter(d => d.action === "NOTE" && d.active && d.target_ids[0] === id)
    for (const note of notes) append(el("h3", "Reviewer note"), el("p", note.details.text, "note"))
    action("Note", {action: "note", target: id})
  }

  if (row.claim) {
    const c = row.claim
    const status = c.status
    append(el("small", "Interpretation · " + words(status.state), "eyebrow"), el("h2", row.title))
    const flags = [words(c.polarity), words(c.modality), when(c)]
    append(el("p", flags.join(" · "), "meta"))
    const citations = el("div")
    append(citations)
    let block, raw, span
    for (const id of c.evidence_span_ids) {
      const s = data.spans[id]
      const source = await text(s.document_id)
      const section = passage(data, source, s, s.document_id)
      citations.append(section)
      if (!block) { block = section; raw = source; span = s }
    }
    if (status.state !== "superseded") decide(c.id, status)
    addClaim(span.document_id, raw, block, span, c)
    showNotes(c.id)
    append(actions, el("p", "Basis · " + status.basis + (status.reason ? " — " + status.reason : ""), "hint"))
    const related = el("details")
    const identity = row.pending.filter(item => item.kind === "entity_merge_candidate")
    if (identity.length) related.append(el("summary", "Compare identities (" + identity.length + ")"))
    for (const issue of row.pending) {
      if (issue.kind === "entity_merge_candidate") {
        related.append(button(taskSources(data, issue), () => jump("queue", issue.id), "link"))
      } else append(button(taskName(data, issue) + " →", () => jump("queue", issue.id), "link"))
    }
    if (identity.length) append(related)
    const detail = participants(data, c).map(p => [words(p.role), p.value + (p.entity && p.entity.name !== p.value ? " → " + p.entity.name : "")])
    append(facts(detail))
    for (const t of c.temporal) {
      append(facts([["Phrase", t.original_text], ["Precision", t.precision], ["Start", t.start],
        ["End", t.end], ["Time zone", t.timezone], ["Source offset", t.source_offset],
        ["Anchor", [t.anchor_source, t.anchor_text].filter(Boolean).join(" · ")],
        ["Anchor range", t.anchor_raw_span?.join("–")], ["Open question", t.unresolved_reason]]))
    }
    const refs = el("details")
    refs.append(el("summary", "Evidence and decision IDs"), facts([
      ["Claim", c.id], ["Event", data.eventOf.get(c.id)?.id], ["Evidence", c.evidence_span_ids.join(", ")],
      ["Time evidence", c.temporal.map(t => t.evidence_span_id).filter(Boolean).join(", ")],
      ["Decision", status.decision_id], ["Extractor", c.extractor_name + " " + c.extractor_version]
    ]))
    append(refs)
  } else if (row.source) {
    const source = row.source
    append(el("small", "Source file", "eyebrow"), el("h2", source.name),
      el("p", [words(source.interpretation), ...source.failures].join(" · ")))
    const id = source.document_id
    if (!id) return
    const raw = await text(id)
    const block = passage(data, raw, null, id)
    append(block)
    addClaim(id, raw, block)
    showNotes(id)
    if (data.docs.size > 1) {
      const old = data.decisions.find(d => d.action === "LINK_SOURCES" && d.active && d.target_ids[0] === id)
      action("Link source", {action: "link", target: id, supersedes: old?.id})
    }
    append(actions)
    for (const time of data.source_times) {
      const span = data.spans[time.evidence_span_id]
      if (span.document_id === id) {
        append(facts([[words(time.time_role) + " time", time.original_text],
          ["Precision", time.precision], ["Start", time.start], ["End", time.end],
          ["Uncertainty", time.unresolved_reason], ["Characters", span.raw_start + "–" + span.raw_end]]))
      }
    }
    for (const key of source.abstentions) {
      append(el("h3", "Ambiguous passage"), passage(data, raw, data.spans[key], id))
    }
    append(facts([["Document", id], ["Parser", data.docs.get(id).parser + " " + data.docs.get(id).version]]))
  } else if (row.item) {
    const item = row.item
    const target = item.target_ids[0]
    append(el("small", "Pending review", "eyebrow"), el("h2", row.title), el("p", item.reason))
    const pair = el("div", null, item.evidence_span_ids.length === 2 ? "pair" : "")
    append(pair)
    for (const key of item.evidence_span_ids) {
      const s = data.spans[key]
      pair.append(passage(data, await text(s.document_id), s, s.document_id))
    }
    if (item.kind === "entity_merge_candidate") {
      const ids = item.target_ids.map(k => data.entityOf.get(k)?.id)
      if (ids.every(Boolean)) action("Merge identities", {action: "merge", targets: ids})
      action("Keep separate", {action: "separate", target: item.id}, true)
    } else if (item.kind === "opposing_claims") {
      const old = data.decisions.find(d => d.action === "ASSESS_CONFLICT" && d.active && d.target_ids[0] === item.id)
      action("Assess accounts", {action: "assess", target: item.id, supersedes: old?.id}, true)
    } else if (item.kind === "revalidation") {
      const transfer = data.transfers.find(t => t.previous_decision_id === target)
      append(facts([["Previous action", transfer.action], ["Previous targets", transfer.previous_targets.join(", ")], ["Decision", target]]))
      action("Record revalidation", {action: "acknowledge", target}, true)
    } else if (item.kind === "stale_decision") {
      action("Withdraw decision", {action: "undo", target})
    } else if (data.mentions[target]) {
      decide(target, data.mentions[target].status)
    } else if (data.claimMap.has(target)) {
      decide(target, data.claimMap.get(target).status)
    }
    append(actions)
    for (const id of item.target_ids) {
      if (data.claimMap.has(id)) append(button(data.claimMap.get(id).title, () => jump("chronology", id), "link"))
    }
  } else if (row.decision) {
    const d = row.decision
    append(el("small", "Review history", "eyebrow"), el("h2", row.title),
      facts([["State", row.status], ["Actor", d.actor], ["Review time", d.recorded_at],
        ["Reason", d.reason], ...Object.entries(d.details).map(([k, v]) => [words(k), v]),
        ["Decision", d.id], ["Targets", d.target_ids.join(", ")], ["Supersedes", d.supersedes]]))
    if (d.active || d.stale) action("Undo decision", {action: "undo", target: d.id}, true)
    append(actions)
    for (const id of d.target_ids) {
      if (data.claimMap.has(id)) append(button("View claim", () => jump("chronology", id), "link"))
    }
  } else {
    append(el("h2", row.title), el("p", row.subtitle),
      facts(row.change.map(value => [row.title, typeof value === "string" ? value : JSON.stringify(value)])))
    for (const id of row.change) {
      if (data.claimMap.has(id)) append(button("View claim", () => jump("chronology", id), "link"))
    }
  }
}
