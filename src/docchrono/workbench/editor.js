// The browser measures textarea offsets in UTF-16 with normalized newlines.
// Case files measure Unicode code points in the original loader text.
export function element(tag, text, className) {
  const node = document.createElement(tag)
  if (text != null) node.textContent = text
  if (className) node.className = className
  return node
}

export function button(text, click, style) {
  const node = element("button", text, style)
  node.type = "button"
  node.addEventListener("click", click)
  return node
}

export function field(root, label, value = "", options = null) {
  const wrapper = element("label", label)
  const input = element(options ? "select" : "input")
  if (options) {
    for (const [key, text] of options) input.add(new Option(text, key))
  } else {
    input.autocomplete = "off"
  }
  input.value = value
  wrapper.append(input)
  root.append(wrapper)
  return input
}

function choice(root, label, options, value) {
  return field(root, label, value || options[0], options.map(x => [x, x.toLowerCase()]))
}

function selection(root, raw, initial) {
  const label = element("label", "Select evidence in the source")
  const text = element("textarea")
  text.readOnly = true
  text.rows = 5
  text.value = raw
  text.className = "passage"
  text.spellcheck = false
  const points = Array.from(raw)
  const count = element("small")
  const separators = raw.match(/\r\n?|\n/g) || []
  const offset = position => {
    const before = text.value.slice(0, position)
    if (before.length && /[\uD800-\uDBFF]$/.test(before)) throw Error("Select whole characters.")
    const lines = before.split("\n").length - 1
    return Array.from(before).length + separators.slice(0, lines).filter(s => s === "\r\n").length
  }
  const display = n => points.slice(0, n).join("").replace(/\r\n?/g, "\n").length
  const read = () => {
    const start = offset(text.selectionStart)
    const end = offset(text.selectionEnd)
    if (start >= end || !points.slice(start, end).join("").trim()) {
      throw Error("Select the passage that supports this interpretation.")
    }
    return {raw_start: start, raw_end: end}
  }
  function changed() {
    try {
      const range = read()
      count.textContent = "Selected characters " + range.raw_start + "–" + range.raw_end + " (end excluded)"
    } catch (error) {
      count.textContent = error.message
    }
  }
  if (initial) text.setSelectionRange(display(initial.raw_start), display(initial.raw_end))
  else text.setSelectionRange(0, 0)
  text.addEventListener("select", changed)
  text.addEventListener("selectionchange", changed)
  label.append(text, count)
  root.append(label)
  const search = element("div", null, "row")
  root.append(search)
  const phrase = field(search, "Find an exact passage")
  phrase.placeholder = "Type or paste the source words"
  const result = element("small")
  result.setAttribute("role", "status")
  function find() {
    const value = phrase.value
    let start = text.value.indexOf(value, text.selectionEnd)
    if (start < 0) start = text.value.indexOf(value)
    if (start < 0 || !value.trim()) {
      result.textContent = "No exact match. Check spelling and punctuation."
      text.setSelectionRange(0, 0)
    } else {
      const end = start + value.length
      text.focus()
      text.setSelectionRange(start, end)
      result.textContent = "Passage selected. Select again to find the next occurrence."
    }
    changed()
  }
  search.append(button("Select match", find))
  phrase.onkeydown = event => {
    if (event.key === "Enter") {
      event.preventDefault()
      find()
    }
  }
  root.append(result)
  changed()
  return {read, text}
}

function participants(root, original, names) {
  const list = element("div")
  const rows = new Map()
  function add(person = {role: "actor"}) {
    const row = element("div", null, "row")
    list.append(row)
    const role = field(row, "Role", person.role)
    const old = person.literal || names[person.mention_id]?.text || ""
    const value = field(row, "Person or object", old)
    role.required = value.required = true
    row.append(button("Remove", () => {
      rows.delete(row)
      row.remove()
    }))
    rows.set(row, () => ({
      role: role.value.trim(),
      ...(person.mention_id && old === value.value
        ? {mention_id: person.mention_id} : {literal: value.value.trim()})
    }))
  }
  const more = button("+ Participant", () => add({role: ""}))
  root.append(list, more)
  if (original) original.participants.forEach(add)
  else add()
  return () => {
    if (!rows.size) throw Error("Add at least one participant.")
    return Array.from(rows.values(), read => read())
  }
}

function dates(root, original) {
  const rows = new Map()
  const list = element("div")
  function add(time = {}) {
    const row = element("div", null, "date-editor")
    list.append(row)
    const phrase = field(row, "Date phrase in the passage", time.original_text)
    phrase.required = true
    const inputs = element("div", null, "row")
    row.append(inputs)
    const precision = choice(inputs, "Precision", ["UNRESOLVED", "DAY", "MONTH", "YEAR", "RANGE", "INSTANT"], time.precision)
    const start = field(inputs, "Start", time.start || "")
    const end = field(inputs, "End", time.end || "")
    start.placeholder = end.placeholder = "YYYY-MM-DD"
    row.append(element("p", "Use the first and last dates of a month, year or range. For an instant, enter a clock time with its offset, such as 2026-03-05T09:00:00-05:00.", "muted"))
    const zone = field(row, "Time zone or offset", time.timezone || time.source_offset || "")
    row.append(button("Remove date", () => {
      rows.delete(row)
      row.remove()
    }))
    const signature = () => [phrase, precision, start, end, zone].map(input => input.value).join("\u0000")
    const previous = signature()
    rows.set(row, sameSpan => {
      if (time.original_text && sameSpan && signature() === previous) return time
      const resolved = precision.value !== "UNRESOLVED"
      if (resolved !== Boolean(start.value) || (!resolved && end.value)) {
        throw Error("Supply a start for a resolved date. Leave unresolved dates blank.")
      }
      return {
        original_text: phrase.value.trim(), precision: precision.value, resolved,
        start: start.value || null, end: end.value || null, timezone: zone.value || null,
        time_role: "EVENT", unresolved_reason: resolved ? null : "Reviewer left the time open"
      }
    })
  }
  root.append(list, button("+ Date", () => add()))
  original?.temporal.forEach(add)
  return sameSpan => Array.from(rows.values(), read => read(sameSpan))
}

export function edit(root, documentId, raw, span, claim, names) {
  const parts = []
  function add(original, initial) {
    const panel = element("fieldset")
    panel.append(element("legend", "Interpretation " + (parts.length + 1)))
    const evidence = selection(panel, raw, initial)
    const summary = element("div", null, "row")
    panel.append(summary)
    const predicate = field(summary, "Predicate", original?.predicate || "")
    predicate.required = true
    predicate.placeholder = "e.g. PAID"
    const kind = choice(summary, "Kind", ["EVENT", "RELATIONSHIP"], original?.kind)
    const scope = element("div", null, "row")
    panel.append(scope)
    const polarity = choice(scope, "Polarity", ["AFFIRMED", "NEGATED", "UNKNOWN"], original?.polarity)
    const modality = choice(scope, "Modality", ["ASSERTED", "POSSIBLE", "ALLEGED", "CONDITIONAL", "UNKNOWN"], original?.modality)
    const readPeople = participants(panel, original, names)
    const readTime = dates(panel, original)
    parts.push(() => {
      const range = evidence.read()
      return {
        document_id: documentId, ...range, predicate: predicate.value.trim(),
        kind: kind.value, polarity: polarity.value, modality: modality.value,
        participants: readPeople(),
        temporal: readTime(initial && initial.raw_start === range.raw_start && initial.raw_end === range.raw_end)
      }
    })
    root.insertBefore(panel, root.querySelector(".split"))
    if (parts.length > 1) evidence.text.focus()
  }
  add(claim, span)
  if (claim) {
    const split = button("+ Split into another claim", () => add(null, null), "split")
    root.append(split)
  }
  return () => ({drafts: parts.map(read => read())})
}
