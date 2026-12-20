import { useRef, useState } from "react";
import { useApp, useAppDispatch } from "../hooks";
import { loadReport } from "../store";

const STAGES = { extract: "Step 1 of 2: reading your report", analyze: "Step 2 of 2: finding what's holding your score back" };

export function Upload() {
  const dispatch = useAppDispatch();
  const busy = useApp((s) => s.busy);
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const send = (file: File | undefined) => file && dispatch(loadReport(file));

  return (
    <section className="upload navy">
      <div className="upload-inner">
        <h1>See what's holding your credit score back</h1>
        <p className="lede">
          Upload your credit report. You'll see where you lost points, month by month, and what to fix first.
        </p>

        <div
          className={`dropzone${dragging ? " dragging" : ""}`}
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => { e.preventDefault(); setDragging(false); send(e.dataTransfer.files[0]); }}
        >
          {busy ? (
            <div className="reading" role="status">
              <span className="steps" aria-hidden>
                <i className={busy === "extract" ? "now" : "done"} /><i className={busy === "analyze" ? "now" : ""} />
              </span>
              <strong>{STAGES[busy]}…</strong>
              <span>This usually takes a few seconds.</span>
            </div>
          ) : (
            <>
              <strong>Drop your credit report PDF here</strong>
              <span>A PDF downloaded from CIBIL, Experian, Equifax or CRIF, up to 5 MB</span>
              <div className="actions">
                <button className="primary" onClick={() => input.current?.click()}>Choose PDF</button>
                <button className="secondary" onClick={() => dispatch(loadReport("sample"))}>Try the sample report</button>
              </div>
            </>
          )}
          <input
            ref={input} type="file" accept="application/pdf" hidden
            onChange={(e) => { send(e.target.files?.[0]); e.target.value = ""; }}
          />
        </div>

        <p className="privacy">
          Your PDF is never stored. Your name, PAN and date of birth are hidden before anything is sent to the AI.
        </p>
      </div>
    </section>
  );
}
