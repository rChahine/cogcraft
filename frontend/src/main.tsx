import { FormEvent, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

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

function ExperimentPage({ slug }: { slug: string }) {
  const [experiment, setExperiment] = useState<(Experiment & { method: string }) | null>(null);
  const [title, setTitle] = useState("");
  const [status, setStatus] = useState("");
  useEffect(() => {
    fetch(`/api/experiments/${slug}`).then((r) => r.json()).then((e) => { setExperiment(e); setTitle(e.title); });
  }, [slug]);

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

  if (!experiment) return <main><p>Loading…</p></main>;
  return (
    <main>
      <h1>{experiment.title}</h1>
      <p>{FRAMEWORKS[experiment.framework]} · {experiment.status === "draft" ? "Draft" : "Validated"} · folder: {experiment.slug}</p>
      <form onSubmit={rename}>
        <label htmlFor="rename">Title</label>{" "}
        <input id="rename" value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={200} />{" "}
        <button type="submit">Rename</button>
      </form>
      <p role="status">{status}</p>
      <h2>Method</h2>
      <pre style={{ whiteSpace: "pre-wrap" }}>{experiment.method}</pre>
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
        : page.name === "experiment" ? <ExperimentPage slug={page.slug} />
        : <Settings notice={page.notice} />}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
