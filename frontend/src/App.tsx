import { useApp, useAppDispatch } from "./hooks";
import { Dashboard } from "./screens/Dashboard";
import { Review } from "./screens/Review";
import { Upload } from "./screens/Upload";
import { dismissError } from "./store";

export function App() {
  const dispatch = useAppDispatch();
  const step = useApp((s) => s.step);
  const error = useApp((s) => s.error);

  return (
    <div className={`app${step === "results" ? " with-chat" : ""}`}>
      <div className="topbar"><div className="wrap"><span className="wordmark">Credit Score Improver</span></div></div>
      {error && (
        <div className="error-banner" role="alert">
          <div className="wrap">
            <span>{error}</span>
            <button className="link" onClick={() => dispatch(dismissError())}>Dismiss</button>
          </div>
        </div>
      )}
      <main>
        {step === "upload" && <Upload />}
        {step === "review" && <Review />}
        {step === "results" && <Dashboard />}
      </main>
    </div>
  );
}
