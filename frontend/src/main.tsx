import { FormEvent, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Excalidraw } from "@excalidraw/excalidraw";
import "@excalidraw/excalidraw/index.css";

type Framework = "psychopy" | "jspsych";
type Experiment = { slug: string; title: string; framework: Framework; status: "draft" | "validated"; updated: string };
type Page = { name: "home" } | { name: "new" } | { name: "settings"; notice?: string } | { name: "experiment"; slug: string };
type Go = (page: Page) => void;

const FRAMEWORKS: Record<Framework, string> = { psychopy: "PsychoPy", jspsych: "jsPsych" };

async function send(url: string, method: string, body: object) {
  const r = await fetch(url, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await r.json();
  if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Please check the form.");
  return data;
}

function Home({ go }: { go: Go }) {
  const [experiments, setExperiments] = useState<Experiment[] | null>(null);
  const load = () => fetch("/api/experiments").then((r) => r.json()).then(setExperiments);
  useEffect(() => { load(); }, []);

  async function remove(e: Experiment) {
    if (!confirm(`Move "${e.title}" to the trash? You can restore its folder from the system trash.`)) return;
    await fetch(`/api/experiments/${e.slug}`, { method: "DELETE" });
    load();
  }

  async function startNew() {
    const settings = await fetch("/api/settings").then((r) => r.json());
    go(settings.api_key_set ? { name: "new" } : { name: "settings", notice: "Set your Anthropic API key before creating an Experiment." });
  }

  return (
    <main>
      <h1>Experiments</h1>
      <button onClick={startNew}>New Experiment</button>
      {experiments === null ? <p>Loading…</p>
        : experiments.length === 0 ? <p>No experiments yet.</p>
        : (
          <table>
            <thead><tr><th>Title</th><th>Framework</th><th>Status</th><th>Last edited</th><th></th></tr></thead>
            <tbody>
              {experiments.map((e) => (
                <tr key={e.slug}>
                  <td><a href="#" onClick={(ev) => { ev.preventDefault(); go({ name: "experiment", slug: e.slug }); }}>{e.title}</a></td>
                  <td>{FRAMEWORKS[e.framework]}</td>
                  <td>{e.status === "draft" ? "Draft" : "Validated"}</td>
                  <td>{new Date(e.updated).toLocaleString()}</td>
                  <td><button onClick={() => remove(e)} aria-label={`Delete ${e.title}`}>Delete</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
    </main>
  );
}

function NewExperiment({ go }: { go: Go }) {
  const [title, setTitle] = useState("");
  const [framework, setFramework] = useState<Framework>("psychopy");
  const [method, setMethod] = useState("");
  const [error, setError] = useState("");

  async function create(e: FormEvent) {
    e.preventDefault();
    try {
      const created: Experiment = await send("/api/experiments", "POST", { title, framework, method });
      go({ name: "experiment", slug: created.slug });
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <main>
      <h1>New Experiment</h1>
      <form onSubmit={create}>
        <p><label htmlFor="title">Title</label><br />
          <input id="title" value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={200} /></p>
        <fieldset>
          <legend>Framework (cannot be changed later)</legend>
          {(Object.keys(FRAMEWORKS) as Framework[]).map((f) => (
            <label key={f}>
              <input type="radio" name="framework" value={f} checked={framework === f} onChange={() => setFramework(f)} /> {FRAMEWORKS[f]}
            </label>
          ))}
        </fieldset>
        <p><label htmlFor="method">Method (markdown)</label><br />
          <textarea id="method" value={method} onChange={(e) => setMethod(e.target.value)} required rows={16} cols={80} /></p>
        <button type="submit">Create</button>
      </form>
      <p role="alert">{error}</p>
    </main>
  );
}

type Question = { title: string; body: string; recommended: string };
type Message =
  | { role: "user" | "agent" | "note"; text: string; failed?: { message: string; settings: boolean } }
  | { role: "questions"; questions: Question[] };
type DiffLine = { op: "same" | "added" | "removed"; text: string };
type Revised = { revised_method: string | null; method_diff: DiffLine[] | null };
type Scene = { elements: readonly object[]; appState: object };
type OpenedExperiment = Experiment & Revised & { method: string; chat: Message[]; scene: Scene | null; assumptions: string[] };

function Diagram({ scene }: { scene: Scene }) {
  // remounted on every new scene: the Diagram is read-only, so there is no local state to keep
  return (
    <div style={{ height: "100%" }}>
      <Excalidraw
        key={JSON.stringify(scene.elements)}
        initialData={{ elements: scene.elements as never, appState: scene.appState, scrollToContent: true }}
        viewModeEnabled
      />
    </div>
  );
}

const DIFF_STYLE = { same: {}, added: { background: "#d3f9d8" }, removed: { background: "#ffe3e3", textDecoration: "line-through" } };

function RevisedMethod({ revised }: { revised: Revised }) {
  const [compare, setCompare] = useState(false);
  if (revised.revised_method === null) return <p>No Revised Method yet: the agent writes it with the first Design.</p>;
  return (
    <div style={{ overflowY: "auto", height: "100%" }}>
      <label><input type="checkbox" checked={compare} onChange={(e) => setCompare(e.target.checked)} /> Show changes since the original</label>
      <pre style={{ whiteSpace: "pre-wrap" }}>
        {compare
          ? revised.method_diff!.map((line, i) => (
            <div key={i} style={DIFF_STYLE[line.op]}>
              {line.op === "added" ? "+ " : line.op === "removed" ? "− " : "  "}{line.text}
            </div>
          ))
          : revised.revised_method}
      </pre>
    </div>
  );
}

const START_INTERVIEW = "Start the Interview.";
const DESIGN_IT_NOW = "Design it now: take your recommended answer for every open question.";

function QuestionRound({ questions, onAnswer, disabled }: { questions: Question[]; onAnswer: (message: string) => void; disabled: boolean }) {
  const [answers, setAnswers] = useState(questions.map((q) => q.recommended));
  const answer = (chosen: string[]) => onAnswer("Answers:\n" + questions.map((q, i) =>
    `Q${i + 1} (${q.title}): ${chosen[i]}${chosen[i] === q.recommended ? " (your recommendation)" : ""}`).join("\n"));
  return (
    <form onSubmit={(e) => { e.preventDefault(); answer(answers); }}>
      {questions.map((q, i) => (
        <fieldset key={i}>
          <legend><strong>Q{i + 1} · {q.title}</strong></legend>
          <p style={{ whiteSpace: "pre-wrap" }}>{q.body}</p>
          <label htmlFor={`answer-${i}`}>Answer (recommended: {q.recommended})</label><br />
          <textarea id={`answer-${i}`} value={answers[i]} rows={2} style={{ width: "100%" }} required
            onChange={(e) => setAnswers(answers.map((a, j) => (j === i ? e.target.value : a)))} />
        </fieldset>
      ))}
      <button type="submit" disabled={disabled}>Send answers</button>{" "}
      <button type="button" disabled={disabled} onClick={() => answer(questions.map((q) => q.recommended))}>Accept all recommendations</button>
    </form>
  );
}

// a note or question round goes before the agent's reply if that reply hasn't started yet
function beforeEmptyReply(chat: Message[], entry: Message): Message[] {
  const last = chat[chat.length - 1];
  return last.role === "agent" && last.text === "" ? [...chat.slice(0, -1), entry, last] : [...chat, entry];
}

function ExperimentPage({ slug, go }: { slug: string; go: Go }) {
  const [experiment, setExperiment] = useState<OpenedExperiment | null>(null);
  const [title, setTitle] = useState("");
  const [status, setStatus] = useState("");
  const [chat, setChat] = useState<Message[]>([]);
  const [scene, setScene] = useState<Scene | null>(null);
  const [revised, setRevised] = useState<Revised>({ revised_method: null, method_diff: null });
  const [tab, setTab] = useState<"diagram" | "method">("diagram");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [openAssumptions, setOpenAssumptions] = useState<string[]>([]);
  const [exporting, setExporting] = useState(false);
  // the saved state: also used to discard everything a failed turn showed
  const load = () => fetch(`/api/experiments/${slug}`).then((r) => r.json()).then((e: OpenedExperiment) => {
    setExperiment(e); setTitle(e.title); setChat(e.chat); setScene(e.scene); setRevised(e); setOpenAssumptions(e.assumptions);
    return e;
  });
  // a new Experiment starts with the Interview; only on opening, so a failed start doesn't loop
  useEffect(() => { load().then((e) => { if (e.chat.length === 0) sendMessage(START_INTERVIEW); }); }, [slug]);

  async function rename(e: FormEvent) {
    e.preventDefault();
    try {
      const renamed: Experiment = await send(`/api/experiments/${slug}`, "PATCH", { title });
      setExperiment({ ...experiment!, ...renamed });
      setStatus("Renamed.");
    } catch (err) {
      setStatus((err as Error).message);
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setDraft("");
    await sendMessage(draft);
  }

  async function sendMessage(message: string) {
    setStatus("");
    setBusy(true);
    setChat((c) => [...c, { role: "user", text: message }, { role: "agent", text: "" }]);
    const r = await fetch(`/api/experiments/${slug}/chat`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message }),
    });
    if (!r.ok) {
      setStatus((await r.json()).detail);
      setChat((c) => c.slice(0, -2));
      setDraft(message);
      setBusy(false);
      return;
    }
    const reader = r.body!.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    let outcome: { type: string; message?: string; settings?: boolean } = {
      type: "error", message: "The connection to Cogcraft's backend was lost. Nothing was changed; you can retry.", settings: false,
    };
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const events = (buffer + value).split("\n\n");
      buffer = events.pop()!;
      for (const raw of events) {
        const event = JSON.parse(raw.slice("data: ".length));
        if (event.type === "text") setChat((c) => {
          const last = c[c.length - 1];
          return last.role === "agent" ? [...c.slice(0, -1), { role: "agent", text: last.text + event.delta }] : [...c, { role: "agent", text: event.delta }];
        });
        if (event.type === "scene") setScene(event.scene);
        if (event.type === "done" || event.type === "error") outcome = event;
        if (event.type === "done") setOpenAssumptions(event.assumptions);
        if (event.type === "questions") setChat((c) => beforeEmptyReply(c, { role: "questions", questions: event.questions }));
        if (event.type === "method") {
          setRevised(event);
          setChat((c) => beforeEmptyReply(c, { role: "note", text: event.note }));
        }
      }
    }
    if (outcome.type === "error") {
      await load();
      setChat((c) => [...c, { role: "user", text: message, failed: { message: outcome.message!, settings: outcome.settings! } }]);
    }
    setBusy(false);
  }

  async function validate() {
    if (openAssumptions.length && !confirm(
      `These Assumptions are still open:\n\n${openAssumptions.map((a) => `• ${a}`).join("\n")}\n\nValidate anyway?`)) return;
    setExporting(true);
    setStatus("Writing the experiment code… the chat is locked until it finishes.");
    try {
      const validated: Experiment = await send(`/api/experiments/${slug}/validate`, "POST", {});
      setExperiment({ ...experiment!, ...validated });
      setStatus(`Validated: the code is in ~/.cogcraft/experiments/${slug}/code`);
    } catch (err) {
      setStatus((err as Error).message);
    }
    setExporting(false);
  }

  async function backToDraft() {
    const reopened: Experiment = await send(`/api/experiments/${slug}/reopen`, "POST", {});
    setExperiment({ ...experiment!, ...reopened });
    setStatus("Back to Draft: you can change the Experiment and validate it again (this replaces its code/ folder).");
  }

  function retry(index: number) {
    const message = (chat[index] as { text: string }).text;
    setChat((c) => c.filter((_, i) => i !== index));
    sendMessage(message);
  }

  if (!experiment) return <main><p>Loading…</p></main>;
  const lastRound = chat.map((m) => m.role).lastIndexOf("questions");
  const roundPending = lastRound >= 0 && !chat.slice(lastRound).some((m) => m.role === "user");
  const locked = busy || exporting || experiment.status === "validated";
  return (
    <main style={{ display: "grid", gridTemplateColumns: "minmax(320px, 2fr) 3fr", gap: 16, height: "calc(100vh - 60px)" }}>
      <section style={{ display: "flex", flexDirection: "column", minHeight: 0 }}>
        <h1>{experiment.title}</h1>
        <p>
          {FRAMEWORKS[experiment.framework]} · {experiment.status === "draft" ? "Draft" : "Validated"} · folder: {experiment.slug}{" "}
          {experiment.status === "validated"
            ? <button onClick={backToDraft}>Back to Draft</button>
            : <button onClick={validate} disabled={busy || exporting || !scene}>{exporting ? "Writing code…" : "Validate"}</button>}
        </p>
        <details>
          <summary>Title and Method</summary>
          <form onSubmit={rename}>
            <label htmlFor="rename">Title</label>{" "}
            <input id="rename" value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={200} />{" "}
            <button type="submit">Rename</button>
          </form>
          <h2>Method</h2>
          <pre style={{ whiteSpace: "pre-wrap" }}>{experiment.method}</pre>
        </details>
        <ol aria-label="Chat" aria-live="polite" style={{ flex: 1, overflowY: "auto", listStyle: "none", padding: 0 }}>
          {chat.map((m, i) => (
            <li key={i} style={{ whiteSpace: "pre-wrap", margin: "8px 0" }}>
              {m.role === "questions"
                ? (i === lastRound && roundPending
                  ? <QuestionRound key={i} questions={m.questions} onAnswer={sendMessage} disabled={locked} />
                  : <ol>{m.questions.map((q, j) => <li key={j}><strong>{q.title}</strong>: {q.body}</li>)}</ol>)
                : m.role === "note"
                ? <em>{m.text}</em>
                : <><strong>{m.role === "user" ? "You" : "Agent"}:</strong> {m.text || (busy ? "…" : "")}</>}
              {m.role !== "questions" && m.failed && (
                <div role="alert">
                  {m.failed.message}{" "}
                  <button onClick={() => retry(i)} disabled={busy}>Retry</button>{" "}
                  {m.failed.settings && <button onClick={() => go({ name: "settings" })}>Open Settings</button>}
                </div>
              )}
            </li>
          ))}
        </ol>
        {openAssumptions.length > 0 && (
          <details>
            <summary>Open Assumptions ({openAssumptions.length})</summary>
            <ul>{openAssumptions.map((a, i) => <li key={i}>{a}</li>)}</ul>
          </details>
        )}
        {!scene && chat.length > 0 && (
          <button onClick={() => sendMessage(DESIGN_IT_NOW)} disabled={locked}>Design it now</button>
        )}
        {experiment.status === "validated"
          ? <p>This Experiment is Validated. Move it back to Draft to change it.</p>
          : (
          <form onSubmit={submit}>
            <label htmlFor="message">{chat.length ? "Message" : "Ask the agent to design this Experiment from its Method"}</label><br />
            <textarea id="message" value={draft} onChange={(e) => setDraft(e.target.value)} required rows={3} style={{ width: "100%" }} disabled={locked} />
            <button type="submit" disabled={locked}>{busy ? "Working…" : "Send"}</button>
          </form>
          )}
        <p role="status">{status}</p>
      </section>
      <section style={{ display: "flex", flexDirection: "column", minHeight: 0 }}>
        <div role="tablist">
          <button role="tab" aria-selected={tab === "diagram"} onClick={() => setTab("diagram")}>Diagram</button>{" "}
          <button role="tab" aria-selected={tab === "method"} onClick={() => setTab("method")}>Revised Method</button>
        </div>
        <div role="tabpanel" style={{ flex: 1, minHeight: 0 }}>
          {tab === "method" ? <RevisedMethod revised={revised} />
            : scene ? <Diagram scene={scene} />
            : <p>No Design yet: the Workflow Diagram appears after the agent's first Design.</p>}
        </div>
      </section>
    </main>
  );
}

function Settings({ notice }: { notice?: string }) {
  const [keySet, setKeySet] = useState<boolean | null>(null);
  const [key, setKey] = useState("");
  const [status, setStatus] = useState("");
  const refresh = () => fetch("/api/settings").then((r) => r.json()).then((s) => setKeySet(s.api_key_set));
  useEffect(() => { refresh(); }, []);

  async function save(e: FormEvent) {
    e.preventDefault();
    setStatus("Checking the key with Anthropic…");
    const r = await fetch("/api/settings/api-key", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key }),
    });
    setStatus(r.ok ? "Key saved." : (await r.json()).detail);
    if (r.ok) setKey("");
    refresh();
  }

  async function remove() {
    await fetch("/api/settings/api-key", { method: "DELETE" });
    setStatus("Key removed.");
    refresh();
  }

  return (
    <main>
      <h1>Settings</h1>
      {notice && <p role="alert">{notice}</p>}
      <p>Your Method and your chat with the agent are sent to Anthropic to design your Experiments.</p>
      <p>Anthropic API key: {keySet === null ? "…" : keySet ? "set" : "not set"}</p>
      <form onSubmit={save}>
        <label htmlFor="api-key">{keySet ? "Replace key" : "API key"}</label>{" "}
        <input id="api-key" type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} required />{" "}
        <button type="submit">Save</button>
      </form>
      {keySet && <button onClick={remove}>Remove key</button>}
      <p role="status">{status}</p>
    </main>
  );
}

function App() {
  const [page, setPage] = useState<Page>({ name: "home" });
  return (
    <>
      <nav>
        <button onClick={() => setPage({ name: "home" })} aria-current={page.name === "home"}>Experiments</button>{" "}
        <button onClick={() => setPage({ name: "settings" })} aria-current={page.name === "settings"}>Settings</button>
      </nav>
      {page.name === "home" ? <Home go={setPage} />
        : page.name === "new" ? <NewExperiment go={setPage} />
        : page.name === "experiment" ? <ExperimentPage slug={page.slug} go={setPage} />
        : <Settings notice={page.notice} />}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
