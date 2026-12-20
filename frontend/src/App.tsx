import { useEffect, useState } from "react";

export function App() {
  const [health, setHealth] = useState("checking…");
  useEffect(() => {
    fetch("/api/health").then((r) => r.json()).then((d) => setHealth(d.status)).catch(() => setHealth("backend unreachable"));
  }, []);
  return <main className="shell"><h1>Credit Score Improver</h1><p>Backend: {health}</p></main>;
}
