import { FormEvent, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

type Experiment = { slug: string; title: string };

function Home() {
  const [experiments, setExperiments] = useState<Experiment[] | null>(null);
  useEffect(() => {
    fetch("/api/experiments").then((r) => r.json()).then(setExperiments);
  }, []);
  return (
    <main>
      <h1>Experiments</h1>
      {experiments === null ? <p>Loading…</p>
        : experiments.length === 0 ? <p>No experiments yet.</p>
        : <ul>{experiments.map((e) => <li key={e.slug}>{e.title}</li>)}</ul>}
    </main>
  );
}

function Settings() {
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
  const [page, setPage] = useState<"home" | "settings">("home");
  return (
    <>
      <nav>
        <button onClick={() => setPage("home")} aria-current={page === "home"}>Experiments</button>{" "}
        <button onClick={() => setPage("settings")} aria-current={page === "settings"}>Settings</button>
      </nav>
      {page === "home" ? <Home /> : <Settings />}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
