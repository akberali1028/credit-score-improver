import { useApp } from "../hooks";
import type { Issue } from "../types";

export function IssueCard({ issue }: { issue: Issue }) {
  const focused = useApp((s) => s.focusedIssue === issue.id);
  return (
    <li id={`issue-${issue.id}`} className={`issue${focused ? " focused" : ""}`}>
      <header>
        <span className={`severity sev-${issue.severity.toLowerCase()}`}>{issue.severity} impact</span>
        <h3>{issue.title}</h3>
      </header>
      <p className="evidence">{issue.evidence}</p>
      <div className="fix">
        <strong>What to do</strong>
        <p>{issue.fix}</p>
      </div>
      {issue.explanation && (
        <div className="why">
          <strong>Why it matters</strong>
          <p>{issue.explanation}</p>
          <small>Written by AI from the facts above</small>
        </div>
      )}
    </li>
  );
}
