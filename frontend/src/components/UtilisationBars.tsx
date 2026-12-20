import { accountName, inr } from "../format";
import type { Account, Analysis } from "../types";

function Bar({ label, detail, pct }: { label: string; detail: string; pct: number }) {
  const level = pct > 75 ? "high" : pct > 50 ? "medium" : pct > 30 ? "low" : "good";
  return (
    <div className="bar-row">
      <div className="bar-label">
        <strong>{label}</strong>
        <span className="num">{pct.toFixed(1)}%</span>
      </div>
      <div className="bar" role="img" aria-label={`${label}: ${pct.toFixed(1)}% used`}>
        <i className={level} style={{ width: `${Math.min(pct, 100)}%` }} />
        <b className="marker" title="30% guidance" />
      </div>
      <span className="bar-detail">{detail}</span>
    </div>
  );
}

export function UtilisationBars({ accounts, analysis }: { accounts: Account[]; analysis: Analysis }) {
  const cards = accounts.filter((a) => a.account_number_masked in analysis.per_card_utilisation);
  if (cards.length === 0) return null;
  const used = cards.reduce((sum, c) => sum + c.current_balance, 0);
  const limit = cards.reduce((sum, c) => sum + c.limit_or_sanctioned, 0);
  return (
    <section className="block">
      <h2>Card utilisation</h2>
      <p className="block-note">How much of each limit you're using. The line marks 30%, the level common guidance suggests staying under.</p>
      {cards.map((c) => (
        <Bar
          key={c.account_number_masked}
          label={accountName(c.lender, c.account_type)}
          detail={`${inr(c.current_balance)} of ${inr(c.limit_or_sanctioned)}`}
          pct={analysis.per_card_utilisation[c.account_number_masked]}
        />
      ))}
      {cards.length > 1 && analysis.card_utilisation_overall !== null && (
        <Bar label="All cards" detail={`${inr(used)} of ${inr(limit)}`} pct={analysis.card_utilisation_overall} />
      )}
    </section>
  );
}
