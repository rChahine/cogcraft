import { useEffect, useState } from "react";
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

createRoot(document.getElementById("root")!).render(<Home />);
