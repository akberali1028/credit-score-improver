import { configureStore, createAsyncThunk, createSlice, type PayloadAction } from "@reduxjs/toolkit";
import { analyzeReport, askWhatIf, extractReport, fetchSample, saveAnalysis } from "./api";
import type { Analysis, ChatMessage, CreditReport, DiffLine, ExtractResponse, Problem, ScenarioChange } from "./types";

export type Step = "upload" | "review" | "results";

/** Messages per page visit. Each one is a Groq request, and the free tier allows 100 a day per model. */
export const CHAT_LIMIT = 10;

export type ChatTurn = ChatMessage & { applied?: string[]; diff?: DiffLine[]; notes?: string[] };

type ChatState = {
  open: boolean;
  messages: ChatTurn[];
  changes: ScenarioChange[]; // the stack: every change so far, re-applied to the real report each time
  busy: boolean;
  error: string | null;
  used: number; // answered messages this visit; survives "New report"
};

type AppState = {
  step: Step;
  busy: "extract" | "analyze" | null;
  error: string | null;
  report: CreditReport | null;
  problems: Problem[];
  usedFallbackModel: boolean;
  offline: boolean;
  analysis: Analysis | null;
  explanationsError: string | null;
  focusedIssue: string | null;
  chat: ChatState;
  save: "idle" | "saving" | "saved";
};

const freshChat: ChatState = { open: false, messages: [], changes: [], busy: false, error: null, used: 0 };

const initialState: AppState = {
  step: "upload", busy: null, error: null,
  report: null, problems: [], usedFallbackModel: false, offline: false,
  analysis: null, explanationsError: null, focusedIssue: null, chat: freshChat, save: "idle",
};

const message = (error: { message?: string }) => error.message ?? "Something went wrong. Please try again.";

export const extract = createAsyncThunk("report/extract", async (file: File | "sample") =>
  file === "sample"
    ? extractReport(await fetchSample(), "Sample_Credit_Report.pdf")
    : extractReport(file, file.name));
export const runAnalysis = createAsyncThunk("report/analyze", (report: CreditReport) => analyzeReport(report));

export const sendChat = createAsyncThunk<Awaited<ReturnType<typeof askWhatIf>>, string, { state: RootState }>(
  "chat/send",
  (message, { getState }) => {
    const { report, chat } = getState().app;
    // Last 6 messages, words only: the backend re-reads the report and the change stack itself.
    const history = chat.messages.slice(-6).map(({ role, content }) => ({ role, content }));
    return askWhatIf({ message, history, report: report as CreditReport, changes: chat.changes });
  },
);

export const save = createAsyncThunk<{ id: string }, void, { state: RootState }>("report/save", (_, { getState }) => {
  const { report, analysis } = getState().app;
  return saveAnalysis(report as CreditReport, analysis as Analysis);
});

/** Read the PDF, then go straight to the dashboard when the checks found nothing to fix. */
export const loadReport = (file: File | "sample") => async (dispatch: AppDispatch) => {
  const result = await dispatch(extract(file));
  if (extract.fulfilled.match(result) && result.payload.problems.length === 0) {
    await dispatch(runAnalysis(result.payload.report));
  }
};

const slice = createSlice({
  name: "app",
  initialState,
  reducers: {
    /** Review screen edits. path = "accounts.0.current_balance", same names as the backend's problems. */
    editField(state, action: PayloadAction<{ path: string; value: string | number | null }>) {
      if (!state.report) return;
      const keys = action.payload.path.split(".");
      let target: any = state.report;
      for (const key of keys.slice(0, -1)) target = target[key];
      target[keys[keys.length - 1]] = action.payload.value;
      // Once the user touches a flagged field, stop flagging it.
      state.problems = state.problems.filter((p) => p.field !== action.payload.path);
    },
    focusIssue(state, action: PayloadAction<string | null>) {
      state.focusedIssue = action.payload;
    },
    backToReview(state) {
      state.step = "review";
      state.error = null;
    },
    showResults(state) {
      if (state.analysis) state.step = "results";
    },
    dismissError(state) {
      state.error = null;
    },
    startOver: (state) => ({ ...initialState, chat: { ...freshChat, used: state.chat.used } }),
    openChat(state, action: PayloadAction<boolean>) {
      state.chat.open = action.payload;
    },
    /** Back to the real report: empty the stack and the conversation that refers to it. */
    resetChat(state) {
      state.chat = { ...freshChat, open: true, used: state.chat.used };
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(extract.pending, (state) => { state.busy = "extract"; state.error = null; })
      .addCase(extract.rejected, (state, action) => { state.busy = null; state.error = message(action.error); })
      .addCase(extract.fulfilled, (state, action: PayloadAction<ExtractResponse>) => {
        const clean = action.payload.problems.length === 0;
        state.report = action.payload.report;
        state.problems = action.payload.problems;
        state.usedFallbackModel = action.payload.used_fallback_model;
        state.offline = action.payload.offline;
        // Clean: stay on the upload screen while the analysis runs. Problems: let the user fix them first.
        state.busy = clean ? "analyze" : null;
        if (!clean) state.step = "review";
      })
      .addCase(runAnalysis.pending, (state) => { state.busy = "analyze"; state.error = null; })
      .addCase(runAnalysis.rejected, (state, action) => {
        state.busy = null;
        state.error = message(action.error);
        if (state.report) state.step = "review"; // the report is read; let the user fix what blocked it
      })
      .addCase(runAnalysis.fulfilled, (state, action) => {
        state.busy = null;
        state.analysis = action.payload.analysis;
        state.explanationsError = action.payload.explanations_error;
        state.offline = state.offline || action.payload.offline;
        state.focusedIssue = null;
        state.step = "results";
        state.chat = { ...freshChat, used: state.chat.used }; // a re-read report: old what-ifs no longer apply
        state.save = "idle";
      })
      .addCase(save.pending, (state) => { state.save = "saving"; state.error = null; })
      .addCase(save.rejected, (state, action) => { state.save = "idle"; state.error = message(action.error); })
      .addCase(save.fulfilled, (state) => { state.save = "saved"; })
      .addCase(sendChat.pending, (state, action) => {
        state.chat.messages.push({ role: "user", content: action.meta.arg });
        state.chat.busy = true;
        state.chat.error = null;
      })
      .addCase(sendChat.rejected, (state, action) => {
        state.chat.busy = false;
        state.chat.error = message(action.error);
      })
      .addCase(sendChat.fulfilled, (state, action) => {
        const { answer, changes, applied, diff, notes } = action.payload;
        state.chat.busy = false;
        state.chat.used += 1;
        state.chat.changes = changes;
        state.chat.messages.push({ role: "assistant", content: answer, applied, diff, notes });
      });
  },
});

export const { editField, focusIssue, backToReview, showResults, dismissError, startOver, openChat, resetChat } = slice.actions;
export const store = configureStore({ reducer: { app: slice.reducer } });
export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;
