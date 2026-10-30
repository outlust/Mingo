"use strict";
// Mingo's notebook: you write, Mingo corrects every finished sentence where it is (Ctrl+Z undoes it), saves as
// you go (Markdown files in the memory, Obsidian opens them too) and turns a note into a schema to study.

const TOKEN = new URLSearchParams(location.search).get("t") || "";
const $ = (id) => document.getElementById(id);
const { Editor, StarterKit, Placeholder, Markdown } = window.MingoEditor;
const SAVE_AFTER = 800;   // ms without typing: save
const FIX_AFTER = 700;    // ms without typing: correct the finished sentences

let current = null;       // the name of the open note
let saveTimer = null, fixTimer = null, fixesShown = 0;
const checked = new Set();  // paragraphs already corrected: never asked twice

async function api(path, body) {
  const opts = { headers: { "X-Mingo-Token": TOKEN } };
  if (body !== undefined) {
    opts.method = "POST";
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  const data = await res.json();
  if (data.error) throw new Error(data.error);
  return data;
}

const editor = new Editor({
  element: $("nb-editor"),
  extensions: [StarterKit, Placeholder.configure({ placeholder: "Scrivi qui: Mingo corregge ogni frase appena la finisci." }),
               Markdown.configure({ html: false, linkify: true, breaks: true })],
  autofocus: true,
  injectCSS: false,  // its base style is in style.css: the page allows no inline styles
  onUpdate: () => {
    $("nb-saved").textContent = "…";
    clearTimeout(saveTimer); saveTimer = setTimeout(save, SAVE_AFTER);
    clearTimeout(fixTimer); fixTimer = setTimeout(fixFinished, FIX_AFTER);
  },
});

async function save() {
  if (!current) return;
  try {
    await api("/api/note", { op: "save", name: current, markdown: editor.storage.markdown.getMarkdown() });
    $("nb-saved").textContent = "Salvato";
  } catch (e) {
    $("nb-saved").textContent = "Non salvato: " + e.message;
  }
}

// ---- the live correction: the paragraph you write in (only its finished sentences) and the ones you left ----

function paragraphs() {
  const out = [];
  editor.state.doc.descendants((node, pos) => {
    if (node.isTextblock) {
      const onlyText = node.content.content.every((c) => c.isText);
      out.push({ node, pos, text: node.textContent, onlyText });
      return false;
    }
    return true;
  });
  return out;
}

async function fixFinished() {
  const { from } = editor.state.selection;
  for (const p of paragraphs()) {
    if (!p.onlyText || !p.text.trim() || checked.has(p.text)) continue;
    const inside = from > p.pos && from <= p.pos + p.node.nodeSize - 1;
    const cursor = inside ? from - p.pos - 1 : null;
    let data;
    try {
      data = await api("/api/note", { op: "fix", text: p.text, cursor });
    } catch (e) {
      return;
    }
    // the paragraph must still be the same: you may have typed meanwhile
    const now = editor.state.doc.nodeAt(p.pos);
    if (!now || now.textContent !== p.text) return;
    if (data.edits.length) {
      let tr = editor.state.tr;
      for (const e of data.edits) {  // the last first: the positions of the others do not move
        tr = tr.insertText(e.text, p.pos + 1 + e.start, p.pos + 1 + e.end);
      }
      editor.view.dispatch(tr);
      fixesShown += data.edits.length;
      const e = data.edits[data.edits.length - 1];
      $("nb-fixes").textContent = `Corretto «${e.old}» → «${e.text}» · ${fixesShown} in tutto (Ctrl+Z annulla)`;
    }
    if (cursor === null) checked.add(editor.state.doc.nodeAt(p.pos)?.textContent || p.text);
  }
}

// ---- the notes -------------------------------------------------------------------------------------------

async function list() {
  const data = await api("/api/notes");
  $("nb-where").textContent = `Le note sono in ${data.folder}`;
  $("nb-list").replaceChildren(...data.notes.map((n) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "nb-note" + (n.name === current ? " active" : "");
    b.textContent = n.name;
    b.onclick = () => open(n.name);
    return b;
  }));
  return data.notes;
}

async function open(name) {
  await save();
  const data = await api("/api/note?name=" + encodeURIComponent(name));
  current = name;
  checked.clear();
  editor.commands.setContent(data.markdown || "", { emitUpdate: false });
  for (const p of paragraphs()) checked.add(p.text);  // what was already written is not touched
  $("nb-title").value = name;
  $("nb-saved").textContent = "Salvato";
  $("nb-fixes").textContent = "";
  fixesShown = 0;
  editor.commands.focus("end");
  list();
}

async function newNote() {
  await save();
  const made = await api("/api/note", { op: "new" });
  await open(made.name);
  $("nb-title").select();
}

$("nb-new").onclick = newNote;
$("nb-title").addEventListener("change", async () => {
  const wanted = $("nb-title").value.trim();
  if (!current || !wanted || wanted === current) return;
  await save();
  try {
    current = (await api("/api/note", { op: "rename", name: current, new: wanted })).name;
  } catch (e) {
    $("nb-saved").textContent = e.message;
  }
  $("nb-title").value = current;
  list();
});
$("nb-title").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); editor.commands.focus(); } });

for (const b of document.querySelectorAll(".nb-tool")) {
  b.onclick = () => {
    const c = editor.chain().focus();
    ({ bold: () => c.toggleBold(), italic: () => c.toggleItalic(), h2: () => c.toggleHeading({ level: 2 }),
       list: () => c.toggleBulletList() })[b.dataset.cmd]().run();
  };
}

$("nb-outline").onclick = async () => {
  if (!current) return;
  await save();
  const btn = $("nb-outline");
  btn.disabled = true;
  btn.textContent = "Faccio lo schema…";
  try {
    const made = await api("/api/note", { op: "outline", name: current, markdown: editor.storage.markdown.getMarkdown() });
    await open(made.name);
    $("nb-fixes").textContent = "Schema pronto: le tue righe, raggruppate per argomento. L'originale è rimasto com'era.";
  } catch (e) {
    $("nb-fixes").textContent = "Schema non riuscito: " + e.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "Schematizza";
  }
};

(async () => {
  const notes = await list();
  if (notes.length) await open(notes[0].name);
  else await newNote();
})();
