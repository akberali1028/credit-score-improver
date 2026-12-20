"""What-if chat graph: planner (LLM picks changes) -> check (code rejects bad ones) -> whatif (code does the maths)."""
from __future__ import annotations

import logging
import re
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from .analyzer import analyze, name
from .graph import numbers_in
from .llm import DEFAULT_MODEL, FALLBACK_MODEL, structured_completion
from .models import Analysis, ChatPlan, CreditReport, ScenarioChange
from .money import inr
from .whatif import apply_changes, describe, diff

log = logging.getLogger(__name__)

# 20B scored 9/9 on our chat prompts; Qwen 3.8 27B scored 7/9 (broken JSON twice). 120B covers rate limits.
CHAT_MODEL, CHAT_BACKUP = DEFAULT_MODEL, FALLBACK_MODEL
HISTORY_TOKENS = 1000  # rough budget for past messages (chars / 4); the oldest go first
MAX_CHANGES = 20
MAX_WAIT_MONTHS = 24
NO_ANSWER = "I couldn't work that one out. Try asking another way."


class ChatState(TypedDict, total=False):
    message: str
    history: list[dict]
    report: dict
    changes: list[dict]  # every change before this message
    facts: str
    plan: dict | None
    answer: str
    new_changes: list[dict]
    notes: list[str]
    all_changes: list[dict]
    applied: list[str]
    diff: list[dict]


CHAT_PROMPT = """You help a person in India try "what if" changes on their credit report.
Return:
- answer: 1 to 3 short, plain sentences, speaking to the user as "you". Do not write any digits: the
  app shows the before/after numbers itself. Never predict a score or a number of points.
- changes: only the NEW pretend changes this message asks for. Changes already applied stay applied;
  never repeat them. Empty for general questions ("why does utilisation matter?").
Change kinds:
- pay_down: pay an amount off an account. Needs account_ref and amount (rupees).
- set_balance: set an account's balance. "Pay off" or "clear" a card = set_balance with amount 0.
- clear_overdue: pay the overdue amount on an account. Needs account_ref.
- wait_months: time passes with no new credit applications ("stop applying"). Needs months; if the
  user gives no time, use 6. This is the ONLY change for "stop applying".
Rules:
- account_ref: copy it exactly from the accounts list, for the account the user means.
- amount: only an amount the user wrote ("59k" = 59000, "1 lakh" = 100000), or 0 for paying off.
  Never invent one. If the user wants a payment but gives no amount, return no change and ask how much.
- Fields a kind doesn't use are null.
- Questions not about this report or credit: say briefly that you can only help with this report."""


def _facts(report: CreditReport, scenario: CreditReport, analysis: Analysis, prior: list[ScenarioChange]) -> str:
    lines = [f"Real report date: {report.report_date}"]
    if prior:
        lines += ["Pretend changes already applied:", *(f"- {describe(c, report)}" for c in prior)]
        lines.append(f"Pretend date now: {scenario.report_date}")
    lines.append("Accounts now:")
    lines += [
        f'- account_ref "{a.account_number_masked}": {name(a)}, limit {inr(a.limit_or_sanctioned)}, '
        f"balance {inr(a.current_balance)}, overdue {inr(a.amount_overdue)}"
        for a in scenario.accounts
    ]
    lines.append(f"Credit applications in the last 6 months: {analysis.enquiries_last_6m}")
    lines.append("Issues now, in fix order:")
    lines += [f"- {i.severity}: {i.title}. {i.evidence} Fix: {i.fix}" for i in analysis.issues] or ["- none"]
    return "\n".join(lines)


def trim_history(history: list[dict], budget: int = HISTORY_TOKENS) -> list[dict]:
    """Keep the newest messages that fit the token estimate (chars / 4)."""
    kept, used = [], 0
    for msg in reversed(history):
        used += len(msg["content"]) // 4 + 1
        if used > budget:
            break
        kept.append(msg)
    return kept[::-1]


AMOUNT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakhs?|lacs?|crores?|cr)?\b", re.I)
SCALE = {"k": 1_000, "thousand": 1_000, "lakh": 1_00_000, "lakhs": 1_00_000, "lac": 1_00_000,
         "lacs": 1_00_000, "cr": 1_00_00_000, "crore": 1_00_00_000, "crores": 1_00_00_000}


def amounts_in(text: str) -> set[int]:
    """Every amount written in the text: "₹59k" -> 59000, "1.5 lakh" -> 150000, "84,000" -> 84000."""
    found = set()
    for digits, unit in AMOUNT.findall(text):
        value = float(digits.replace(",", ""))
        found.add(round(value * SCALE.get(unit.lower(), 1)))
    return found


async def planner(state: ChatState) -> ChatState:
    report = CreditReport.model_validate(state["report"])
    prior = [ScenarioChange.model_validate(c) for c in state["changes"]]
    scenario, _ = apply_changes(report, prior)
    facts = _facts(report, scenario, analyze(scenario), prior)
    talk = "\n".join(f"{m['role'].title()}: {m['content']}" for m in trim_history(state["history"]))
    prompt = f"{facts}\n\nConversation so far:\n{talk or '(none)'}\n\nNew message from the user:\n{state['message']}"
    try:
        plan = await structured_completion(
            system_prompt=CHAT_PROMPT, user_prompt=prompt, schema=ChatPlan, model=CHAT_MODEL,
            backup_model=CHAT_BACKUP,
        )
    except ValueError as exc:  # unusable answer; AIUnavailable goes up to the route as a 503
        log.warning("Chat plan unusable: %s", exc)
        return {"facts": facts, "plan": None}
    return {"facts": facts, "plan": plan.model_dump()}


def check_changes(state: ChatState) -> ChatState:
    """Code decides what the AI's changes may do. Anything it can't back up is skipped and said so."""
    prior = state["changes"]
    if state["plan"] is None:
        return {"answer": NO_ANSWER, "new_changes": [], "notes": [], "all_changes": prior}
    report = CreditReport.model_validate(state["report"])
    accounts = {a.account_number_masked: a for a in report.accounts}
    said = state["message"] + " " + " ".join(m["content"] for m in state["history"] if m["role"] == "user")
    said_amounts = amounts_in(said)

    accepted, notes = [], []
    for raw in state["plan"]["changes"]:
        change = ScenarioChange.model_validate(raw)
        acc = accounts.get(change.account_ref or "")
        if change.kind == "wait_months":
            if not change.months or not 1 <= change.months <= MAX_WAIT_MONTHS:
                notes.append(f"Waiting can be from 1 to {MAX_WAIT_MONTHS} months, so that change was skipped.")
                continue
            change = change.model_copy(update={"account_ref": None, "amount": None})
        elif acc is None:
            notes.append("The AI picked an account that isn't on your report, so that change was skipped.")
            continue
        elif change.kind == "clear_overdue":
            if acc.amount_overdue == 0:
                notes.append(f"{name(acc)} has nothing overdue, so that change was skipped.")
                continue
            change = change.model_copy(update={"amount": None, "months": None})
        # Only an amount the user wrote, 0, or the whole balance: the AI can't invent a payment.
        elif change.amount is None or change.amount not in said_amounts | {0, acc.current_balance}:
            notes.append("That needs an amount you gave, so that change was skipped. "
                         "Try something like \"pay ₹20,000 on my card\".")
            continue
        else:
            change = change.model_copy(update={"months": None})
        accepted.append(change.model_dump())

    if len(prior) + len(accepted) > MAX_CHANGES:
        notes.append("That's the most changes one chat can hold. Press Reset to start again.")
        accepted = accepted[: MAX_CHANGES - len(prior)]

    answer = state["plan"]["answer"].strip()
    if not answer or not numbers_in(answer) <= numbers_in(f"{said} {state['facts']}"):
        log.warning("Dropped chat answer with numbers not in the data: %r", answer)
        answer = "Here's what that changes." if accepted else NO_ANSWER
    return {"answer": answer, "new_changes": accepted, "notes": notes, "all_changes": prior + accepted}


def has_changes(state: ChatState) -> Literal["whatif", "done"]:
    return "whatif" if state["all_changes"] else "done"


def whatif(state: ChatState) -> ChatState:
    report = CreditReport.model_validate(state["report"])
    changes = [ScenarioChange.model_validate(c) for c in state["all_changes"]]
    scenario, notes = apply_changes(report, changes)
    return {
        "applied": [describe(c, report) for c in changes],
        "diff": [d.model_dump() for d in diff(report, analyze(report), analyze(scenario))],
        "notes": state["notes"] + notes,
    }


def build_chat_graph():
    graph = StateGraph(ChatState)
    graph.add_node("planner", planner)
    graph.add_node("check_changes", check_changes)
    graph.add_node("whatif", whatif)
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "check_changes")
    graph.add_conditional_edges("check_changes", has_changes, {"whatif": "whatif", "done": END})
    graph.add_edge("whatif", END)
    return graph.compile()


chat_graph = build_chat_graph()
