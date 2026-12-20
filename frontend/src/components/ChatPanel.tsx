import { useEffect, useRef, useState } from "react";
import { useApp, useAppDispatch } from "../hooks";
import { CHAT_LIMIT, openChat, resetChat, sendChat, type ChatTurn } from "../store";
import type { Analysis, CreditReport } from "../types";

/** Starter questions that fit this report: its worst card, its applications, then a general one. */
function suggestions(report: CreditReport, analysis: Analysis): string[] {
  const out: string[] = [];
  const lender = (ref: string | null) => report.accounts.find((a) => a.account_number_masked === ref)?.lender;
  const card = lender(analysis.issues.find((i) => i.category === "utilisation" && i.account_ref)?.account_ref ?? null);
  if (card) out.push(`What if I pay off my ${card} card?`);
  const overdue = lender(analysis.issues.find((i) => i.category === "overdue")?.account_ref ?? null);
  if (overdue) out.push(`What if I clear the overdue amount on ${overdue}?`);
  if (analysis.issues.some((i) => i.category === "enquiries")) out.push("What if I stop applying for new credit for 6 months?");
  out.push("Why does utilisation matter?");
  return out.slice(0, 3);
}

function Reply({ turn }: { turn: ChatTurn }) {
  return (
    <div className="msg assistant">
      <p>{turn.content}</p>
      {!!turn.applied?.length && (
        <div className="msg-part">
          <strong>Pretend changes</strong>
          <ul>{turn.applied.map((a, i) => <li key={i}>{a}</li>)}</ul>
        </div>
      )}
      {!!turn.diff?.length && (
        <table className="diff">
          <thead><tr><th scope="col">What changes</th><th scope="col">Now</th><th scope="col">With changes</th></tr></thead>
          <tbody>
            {turn.diff.map((d, i) => (
              <tr key={i}><th scope="row">{d.label}</th><td>{d.before}</td><td><strong>{d.after}</strong></td></tr>
            ))}
          </tbody>
        </table>
      )}
      {!!turn.applied?.length && !turn.diff?.length && <p className="msg-note">These changes don't move any of the numbers we track.</p>}
      {turn.notes?.map((n, i) => <p key={i} className="msg-note">{n}</p>)}
    </div>
  );
}

/** A fixed panel on wide screens; a drawer or bottom sheet behind a button on smaller ones. */
export function ChatPanel() {
  const dispatch = useAppDispatch();
  const chat = useApp((s) => s.chat);
  const offline = useApp((s) => s.offline);
  const report = useApp((s) => s.report) as CreditReport;
  const analysis = useApp((s) => s.analysis) as Analysis;
  const [text, setText] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const launch = useRef<HTMLButtonElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const wasOpen = useRef(false);

  const limitHit = chat.used >= CHAT_LIMIT;
  const locked = limitHit || offline;
  const close = () => dispatch(openChat(false));

  useEffect(() => {
    if (chat.open) input.current?.focus();
    else if (wasOpen.current) launch.current?.focus(); // give focus back to where it came from
    wasOpen.current = chat.open;
  }, [chat.open]);
  // Scroll only the chat, never the page (scrollIntoView would move the dashboard too).
  useEffect(() => { if (body.current) body.current.scrollTop = body.current.scrollHeight; }, [chat.messages.length, chat.busy]);

  const send = (message: string) => {
    const clean = message.trim();
    if (!clean || chat.busy || locked) return;
    dispatch(sendChat(clean));
    setText("");
  };

  return (
    <>
      <button ref={launch} className="primary chat-launch" hidden={chat.open} onClick={() => dispatch(openChat(true))}>
        Ask what if
      </button>
      {chat.open && <div className="chat-scrim" onClick={close} />}
      <aside className={`chat${chat.open ? " open" : ""}`} aria-labelledby="chat-h" onKeyDown={(e) => e.key === "Escape" && close()}>
        <header className="chat-head navy">
          <div>
            <h2 id="chat-h">What if…</h2>
            <p>Try changes on a copy of your report. The dashboard keeps showing the real one.</p>
          </div>
          <div className="chat-tools">
            <button className="link" onClick={() => dispatch(resetChat())} disabled={!chat.messages.length || chat.busy}>Reset</button>
            <button className="secondary chat-close" onClick={close} aria-label="Close chat">✕</button>
          </div>
        </header>

        <div className="chat-body" ref={body} aria-live="polite">
          {chat.messages.length === 0 && (
            <div className="starters">
              <p>Ask about a payment, waiting, or anything on this report. Some to start with:</p>
              {suggestions(report, analysis).map((q) => (
                <button key={q} className="secondary" onClick={() => send(q)} disabled={locked}>{q}</button>
              ))}
            </div>
          )}
          {chat.messages.map((turn, i) =>
            turn.role === "user"
              ? <p key={i} className="msg user">{turn.content}</p>
              : <Reply key={i} turn={turn} />)}
          {chat.busy && <p className="msg-note" role="status">Working it out…</p>}
          {chat.error && <p className="chat-error" role="alert">{chat.error}</p>}
        </div>

        <form className={`chat-form${locked ? " locked" : ""}`} onSubmit={(e) => { e.preventDefault(); send(text); }}>
          {limitHit && <p className="msg-note">Chat limit reached. You can still read this conversation.</p>}
          {!limitHit && offline && <p className="msg-note">Chat needs internet. The rest of the dashboard works offline.</p>}
          <div className="chat-row">
            <label htmlFor="chat-input" className="sr-only">Ask a what-if question</label>
            <input
              id="chat-input" ref={input} value={text} maxLength={500} disabled={locked} autoComplete="off"
              placeholder="What if I pay ₹20,000 on my card?" onChange={(e) => setText(e.target.value)}
            />
            <button className="primary" disabled={locked || chat.busy || !text.trim()}>Send</button>
          </div>
          {!locked && (
            <small className="chat-count num">
              {text.length > 400 ? `${500 - text.length} characters left` : `${CHAT_LIMIT - chat.used} of ${CHAT_LIMIT} questions left`}
            </small>
          )}
        </form>
      </aside>
    </>
  );
}
