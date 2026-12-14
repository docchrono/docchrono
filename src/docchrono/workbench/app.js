import {button, edit, element as el, field} from "./editor.js"
import {participants, readRecord, taskName, taskSources, when, words} from "./reader.js"

const $ = id => document.getElementById(id)
const token = location.hash.slice(1)
const size = 25
let data, picked, page = 0, generation = 0, view = "chronology", actor = "", submit
let saving = false

async function response(path, body) {
  const options = {headers: {"X-DocChrono-Token": token}, cache: "no-store"}
  if (body) {
    options.headers["Content-Type"] = "application/json"
    options.method = "POST"
    options.body = JSON.stringify({...body, revision: data.revision})
  }
  const reply = await fetch("/api/" + path, options)
  if (!reply.ok) throw Error((await reply.json()).error || "The request failed.")
  return reply
}

async function api(path, body) {
  return (await response(path, body)).json()
}

function error(message, node = $("error")) {
  node.hidden = !message
  if (node === $("error")) {
    $("message").textContent = message || ""
    $("recover").hidden = !data
  } else node.textContent = message || ""
}

function update(snapshot) {
  data = snapshot
  data.docs = new Map(data.documents.map(d => [d.id, d]))
  data.entitiesById = new Map(data.entities.map(e => [e.id, e]))
  data.entityOf = new Map(data.entities.flatMap(e => e.members.map(id => [id, e])))
  data.eventOf = new Map(data.events.flatMap(e => e.claims.map(id => [id, e])))
  data.claimMap = new Map(data.claims.map(c => [c.id, c]))
  const issues = new Map()
  for (const item of data.pending) {
    for (const key of item.target_ids) {
      if (!issues.has(key)) issues.set(key, [])
      issues.get(key).push(item)
    }
  }
  data.rows = data.claims.map(c => {
    const names = c.evidence_span_ids.flatMap(key => data.docs.get(data.spans[key].document_id).files)
    const ids = [c.id, ...c.participants.map(p => p.mention_id)]
    const pending = [...new Set(ids.flatMap(id => issues.get(id) || []))]
    const scope = [c.polarity !== "AFFIRMED" && c.polarity, c.modality !== "ASSERTED" && c.modality].filter(Boolean)
    return {
      id: c.id, claim: c, title: c.title, status: c.status.state, pending, names,
      subtitle: [...scope, names[0], names.length > 1 && "+" + (names.length - 1) + (names.length === 2 ? " copy" : " copies")].filter(Boolean).join(" · "),
      date: when(c)
    }
  })
  $("filename").textContent = data.name
  $("saved").textContent = data.dirty ? "Unsaved changes" : data.saved ? "Saved · " + data.output : "Local session"
  $("save").textContent = data.saved ? "Save changes" : "Save copy"
  $("save").title = "Save to " + data.output
  $("export").disabled = $("save").disabled = false
  $("count").textContent = data.pending.length
  const complete = data.preview.processing === "complete"
  const missing = data.claims.filter(c => !c.temporal.some(t => t.resolved)).length
  $("metrics").replaceChildren(
    button((complete ? "Complete" : "Incomplete") + " · " + data.documents.length + " documents", () => jump("sources"), complete ? "good" : "attention"),
    button(missing + " without a date", () => {
      jump("chronology")
      $("filters").elements.attention.value = "date"
      more(true)
      show()
    }),
    button(data.pending.length + " pending reviews", () => jump("queue"), data.pending.length ? "attention" : "good")
  )
  const notices = [
    !complete && "Processing is incomplete. Check Sources for failures.",
    ...data.failures, data.sanitized && "This copy lacks full document text. Open the original for new evidence.",
    data.legacy && "Historical 1.0 snapshot. Previous interpretations retain their original meaning."
  ].filter(Boolean)
  $("notice").textContent = notices.join(" ")
  $("notice").hidden = !notices.length
  error("")
}

async function rows() {
  if (view === "chronology") {
    const f = $("filters").elements
    const search = f.term.value.trim().toLowerCase(), file = f.source.value.toLowerCase()
    const start = f.from.value, end = f.to.value
    return data.rows.filter(row => {
      const c = row.claim
      if (search && ![row.title, c.predicate, ...participants(data, c).flatMap(p => [p.value, p.entity?.name || ""])].some(s => s.toLowerCase().includes(search))) return false
      if (file && !row.names.some(n => n.toLowerCase().includes(file))) return false
      if (f.status.value && f.status.value !== row.status) return false
      if (f.attention.value === "pending" && !row.pending.length) return false
      if (f.attention.value === "date" && c.temporal.some(t => t.resolved)) return false
      if (f.attention.value === "conflict" && !row.pending.some(i => i.kind === "opposing_claims")) return false
      return !(start || end) || c.temporal.some(t => t.resolved && t.start &&
        (!start || (t.end || t.start).slice(0, 10) >= start) && (!end || t.start.slice(0, 10) <= end))
    })
  }
  if (view === "queue") return data.pending.map(i => ({
    id: i.id, item: i, title: taskName(data, i), subtitle: taskSources(data, i) || i.reason,
    status: i.kind === "revalidation" ? "revalidate" : "pending"
  }))
  if (view === "sources") return data.sources.map((s, i) => ({
    id: String(i), source: s, title: s.name, subtitle: s.failures.join(" · ") || s.document_id,
    status: s.interpretation
  }))
  if (view === "history") return data.decisions.slice().reverse().map(d => ({
    id: d.id, decision: d, title: words(d.action), subtitle: d.reason || d.details.text || d.id,
    status: d.active ? "active" : d.stale ? "revalidate" : d.historical ? "historical" : "inactive"
  }))
  const changes = await api("changes")
  return Object.entries(changes).filter(([key, value]) => key !== "changed" && (value === true || value.length))
    .map(([key, value]) => ({id: key, title: words(key), change: value === true ? ["Yes"] : value,
      subtitle: "Compared with the opening case or selected previous revision", status: String(value.length || 1)}))
}

function jump(next, id) {
  view = next
  page = 0
  picked = id
  $("filters").reset()
  more(false)
  show(true, Boolean(id))
}

function more(expanded) {
  $("more").setAttribute("aria-expanded", expanded)
  $("ranges").hidden = !expanded
}

async function show(focus = false, match = false) {
  if (!data) return
  const version = ++generation
  $("filters").hidden = view !== "chronology"
  for (const item of $("views").children) {
    if (item.dataset.view === view) item.setAttribute("aria-current", "page")
    else item.removeAttribute("aria-current")
  }
  try {
    const list = await rows()
    if (version !== generation) return
    const index = list.findIndex(row => row.id === picked)
    if (index >= 0 && match) page = Math.floor(index / size)
    page = Math.min(page, Math.max(0, Math.ceil(list.length / size) - 1))
    const current = list.slice(page * size, (page + 1) * size)
    const selected = current.find(row => row.id === picked) || current[0]
    picked = selected?.id
    $("pages").hidden = !list.length
    $("range").textContent = list.length ? (page * size + 1) + "–" + (page * size + current.length) + " of " + list.length : ""
    $("prev").disabled = page === 0
    $("next").disabled = (page + 1) * size >= list.length
    if (!selected) {
      const label = {history: "No review decisions yet.", changes: "No changes in this comparison.",
        queue: "The review queue is empty.", chronology: "No matching claims.", sources: "No files."}[view]
      $("records").replaceChildren(el("p", label, "empty"))
      $("reader").replaceChildren(el("h2", "Inspect the sources"), el("p", "A successful build can miss events. Select a source to add a claim."))
      if (view === "chronology") $("reader").append(button("Clear filters", () => jump("chronology")))
      $("reader").append(button("View sources", () => jump("sources")))
      if (focus) $("reader").focus()
      return
    }
    const table = el("table")
    const headers = table.createTHead().insertRow()
    const headings = view === "chronology" ? ["Claimed time", "Interpretation", "Review"] : [words(view), "Status"]
    headings.forEach(label => headers.append(el("th", label)))
    const body = table.createTBody()
    for (const row of current) {
      const tr = body.insertRow()
      if (row.date) tr.insertCell().append(el("span", row.date, "date"))
      const link = button(row.title, () => pick(row.id, true), "record")
      link.setAttribute("aria-pressed", row.id === picked)
      const cell = tr.insertCell()
      cell.append(link, el("small", row.subtitle))
      const badge = tr.insertCell()
      badge.append(el("span", words(row.status), "badge " + row.status))
      if (row.pending?.length) badge.append(el("small", row.pending.length + " pending"))
      if (row.id === picked) tr.className = "selected"
      tr.onclick = e => { if (!link.contains(e.target)) pick(row.id, true) }
      link.onkeydown = e => {
        if (!["ArrowDown", "ArrowUp"].includes(e.key)) return
        e.preventDefault()
        const other = list[list.indexOf(row) + (e.key === "ArrowDown" ? 1 : -1)]
        if (other) pick(other.id, false)
      }
    }
    $("records").replaceChildren(table)
    if (focus) $("records").querySelector(".selected button").focus({preventScroll: matchMedia("(max-width: 900px)").matches})
    const detail = el("div")
    $("reader").replaceChildren(el("p", "Loading source…", "hint"))
    await readRecord(detail, data, selected, api, openAction, jump)
    if (version !== generation) return
    const back = button("↑ Back to list", () => $("records").querySelector(".selected button").focus(), "back link")
    $("reader").replaceChildren(back, detail)
    if (focus && match && matchMedia("(max-width: 900px)").matches) {
      $("reader").focus()
      $("reader").scrollIntoView()
    }
  } catch (err) {
    if (generation === version) error(err.message)
  }
}

function pick(id, detail) {
  picked = id
  show(true, detail || !matchMedia("(max-width: 900px)").matches)
}

function openAction(label, change) {
  const {selection, ...command} = change
  const form = $("decision")
  form.reset()
  form.elements.actor.value = actor
  form.elements.reason.required = command.action === "acknowledge"
  $("reasonLabel").hidden = command.action === "note"
  $("actionTitle").textContent = label
  $("submit").textContent = command.action === "correct" ? "Apply correction" : label
  error("", $("actionError"))
  const inputs = $("inputs")
  inputs.replaceChildren()
  const tips = {
    accept: "This records that the interpretation represents the passage fairly.",
    reject: "The proposal stays in history. It will leave the included chronology.",
    undo: "Withdraw this decision. Check the queue for changes that depend on it.",
    acknowledge: "Explain what you checked. Record a new decision separately to approve the current interpretation.",
    note: "A note records your comments separately from the source.",
    merge: "Only join these identities when the evidence supports a match.",
    add: "Highlight a passage in the source field and describe what it says.",
    correct: "Adjust the reading below. The previous claim stays in history."
  }
  $("explain").textContent = tips[command.action] || "Review the cited material before recording this decision."
  let extra = () => ({})
  if (selection) {
    extra = edit(inputs, selection.doc, selection.raw, selection.span, selection.claim, data.mentions)
  } else if (command.action === "note") {
    const note = field(inputs, "Reviewer note")
    note.required = true
    extra = () => ({text: note.value})
  } else if (command.action === "link") {
    const choices = data.documents.filter(d => d.id !== command.target).map(d => [d.id, d.files.join(" · ")])
    const earlier = field(inputs, "Earlier document", choices[0][0], choices)
    const options = ["revision_of", "quoted_from", "forwarded_from", "independent"]
    const relation = field(inputs, "Relationship", options[0], options.map(k => [k, words(k)]))
    extra = () => ({text: relation.value, earlier: earlier.value})
  } else if (command.action === "assess") {
    const options = ["unresolved", "compatible", "potentially_conflicting", "different_events"]
    const assessment = field(inputs, "Assessment", options[0], options.map(k => [k, words(k)]))
    extra = () => ({text: assessment.value})
  }
  submit = () => ({...command, ...extra(), actor: form.elements.actor.value.trim() || null,
    reason: form.elements.reason.value.trim() || null})
  $("review").showModal()
}

$("decision").onsubmit = async event => {
  event.preventDefault()
  if (saving) return
  saving = true
  $("submit").disabled = true
  try {
    const cmd = submit()
    const result = await api("decisions", cmd)
    actor = cmd.actor || ""
    $("review").close()
    update(result)
    if (cmd.action === "add" || cmd.action === "correct") {
      const added = data.claims.find(c => c.status.state === "reviewed" && c.status.decision_id === data.decisions.at(-1).id)
      jump("chronology", added?.id)
    } else await show(true, true)
  } catch (err) {
    error(err.message, $("actionError"))
  } finally {
    saving = false
    $("submit").disabled = false
  }
}

async function download(name) {
  const path = name === "case.json" ? name : "export." + name + ($("quotes").checked ? "?quotes=1" : "")
  try {
    const link = el("a")
    link.href = URL.createObjectURL(await (await response(path)).blob())
    link.download = name === "case.json" ? "reviewed-case.json" : "chronology." + name
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 30000)
  } catch (err) {
    error(err.message, $("disclosure").open ? $("disclosure").querySelector(".warning") : $("error"))
  }
}

$("save").onclick = async () => {
  if (saving) return
  saving = true
  $("save").disabled = true
  try { update(await api("save", {})) }
  catch (err) { error(err.message) }
  finally { saving = false; $("save").disabled = false }
}
$("export").onclick = () => {
  $("quotes").checked = false
  $("quotes").onchange()
  $("fields").replaceChildren(el("p", data.preview.fields.join(", ")),
    el("p", "Omitted by default · " + data.preview.omits.join(", ")))
  $("disclosure").showModal()
}
$("quotes").onchange = () => {
  $("quoteState").textContent = $("quotes").checked ? "Selected passages will be included." : "Quotation fields will be empty. Descriptions may retain source wording."
}
for (const id of ["csv", "html"]) $(id).onclick = () => download(id)
document.querySelector(".skip").onclick = event => {
  event.preventDefault()
  $("workspace").focus()
}
for (const node of document.querySelectorAll("[data-close]")) node.onclick = () => node.closest("dialog").close()
for (const nav of $("views").children) nav.onclick = () => jump(nav.dataset.view)
$("recover").onclick = () => download("case.json")
$("refresh").onclick = load
$("filters").onsubmit = e => e.preventDefault()
$("filters").oninput = () => { page = 0; show() }
$("filters").onreset = () => { page = 0; queueMicrotask(() => show()) }
$("more").onclick = () => more($("ranges").hidden)
$("next").onclick = () => { page++; show(true) }
$("prev").onclick = () => { page--; show(true) }
window.onbeforeunload = e => { if (data?.dirty) e.preventDefault() }

async function load() {
  try {
    update(await api("case"))
    await show()
  } catch (err) { error(err.message) }
}
load()
