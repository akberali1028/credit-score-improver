// Mirrors backend/app/models.py.

export type MonthStatus = { month: string; code: string };

export type Account = {
  lender: string;
  account_type: string;
  account_number_masked: string;
  date_opened: string;
  limit_or_sanctioned: number;
  current_balance: number;
  amount_overdue: number;
  payment_history: MonthStatus[];
};

export type Enquiry = { lender: string; date: string; purpose: string; amount: number };

export type CreditReport = {
  score: number | null;
  report_date: string;
  summary_total_balance: number | null;
  summary_total_accounts: number | null;
  summary_accounts_overdue: number | null;
  summary_enquiries_12m: number | null;
  accounts: Account[];
  enquiries: Enquiry[];
};

export type Problem = { field: string | null; message: string };

export type ExtractResponse = {
  report: CreditReport;
  problems: Problem[];
  used_fallback_model: boolean;
  offline: boolean;
};

export type Severity = "High" | "Medium" | "Low";

export type Issue = {
  id: string;
  category: "late_payment" | "utilisation" | "enquiries" | "overdue";
  severity: Severity;
  account_ref: string | null;
  title: string;
  evidence: string;
  fix: string;
  explanation: string | null;
};

export type Strength = { title: string; evidence: string };

export type Analysis = {
  card_utilisation_overall: number | null;
  per_card_utilisation: Record<string, number>;
  issues: Issue[];
  strengths: Strength[];
  enquiries_last_30d: number;
  enquiries_last_6m: number;
};

export type AnalyzeResponse = { analysis: Analysis; explanations_error: string | null; offline: boolean };

export type ScenarioChange = {
  kind: "pay_down" | "set_balance" | "clear_overdue" | "wait_months";
  account_ref: string | null;
  amount: number | null;
  months: number | null;
};

export type DiffLine = { label: string; before: string; after: string };

export type ChatMessage = { role: "user" | "assistant"; content: string };

export type ChatRequest = { message: string; history: ChatMessage[]; report: CreditReport; changes: ScenarioChange[] };

export type ChatResponse = { answer: string; changes: ScenarioChange[]; applied: string[]; diff: DiffLine[]; notes: string[] };
