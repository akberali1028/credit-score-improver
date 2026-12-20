import type { CSSProperties } from "react";
import { accountName, niceDate } from "../format";
import { useAppDispatch } from "../hooks";
import { focusIssue } from "../store";
import type { Account } from "../types";

type Status = "ok" | "late" | "serious" | "none";

export function status(code: string): Status {
  if (code === "000" || code === "STD") return "ok";
  if (code === "XXX") return "none";
  if (["SUB", "DBT", "LSS"].includes(code) || (/^\d{3}$/.test(code) && Number(code) >= 60)) return "serious";
  return "late"; // 030, SMA, or anything unknown
}

const MEANING: Record<Status, string> = {
  ok: "paid on time", late: "paid late", serious: "seriously late or in default", none: "not reported",
};

export function PaymentGrid({ accounts }: { accounts: Account[] }) {
  const dispatch = useAppDispatch();

  const open = (ref: string) => {
    const id = `late_payment:${ref}`;
    dispatch(focusIssue(id));
    document.getElementById(`issue-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  return (
    <section className="strip" aria-labelledby="strip-h">
      <h2 id="strip-h">Payment history</h2>
      <p className="block-note">Last 12 months per account, oldest on the left. Select a late month to see its fix.</p>
      <div className="grid">
        {accounts.map((acc) => {
          const months = [...acc.payment_history].sort((a, b) => a.month.localeCompare(b.month));
          return (
            <div className="grid-row" key={acc.account_number_masked}>
              <div className="grid-name">
                <strong>{accountName(acc.lender, acc.account_type)}</strong>
                <span className="mono">{acc.account_number_masked}</span>
              </div>
              <ol className="grid-cells">
                {months.map((m, j) => {
                  const s = status(m.code);
                  const label = `${niceDate(m.month)}: ${m.code}, ${MEANING[s]}`;
                  return (
                    <li key={m.month} style={{ "--i": j } as CSSProperties}>
                      {s === "late" || s === "serious" ? (
                        <button className={`cell ${s}`} title={label} aria-label={label} onClick={() => open(acc.account_number_masked)}>
                          {m.code}
                        </button>
                      ) : (
                        <span className={`cell ${s}`} title={label} aria-label={label}>{m.code}</span>
                      )}
                      <small>{niceDate(m.month).slice(0, 3)}</small>
                    </li>
                  );
                })}
              </ol>
            </div>
          );
        })}
      </div>
      <ul className="legend">
        {(["ok", "late", "serious", "none"] as Status[]).map((s) => (
          <li key={s}><i className={`swatch ${s}`} />{MEANING[s][0].toUpperCase() + MEANING[s].slice(1)}</li>
        ))}
      </ul>
    </section>
  );
}
