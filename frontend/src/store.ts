import { configureStore, createAsyncThunk, createSlice, type PayloadAction } from "@reduxjs/toolkit";
import { analyzeReport, extractReport, fetchSample } from "./api";
import type { Analysis, CreditReport, ExtractResponse, Problem } from "./types";

export type Step = "upload" | "review" | "results";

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
};

const initialState: AppState = {
  step: "upload", busy: null, error: null,
  report: null, problems: [], usedFallbackModel: false, offline: false,
  analysis: null, explanationsError: null, focusedIssue: null,
};

const message = (error: { message?: string }) => error.message ?? "Something went wrong. Please try again.";

export const extract = createAsyncThunk("report/extract", async (file: File | "sample") =>
  file === "sample"
    ? extractReport(await fetchSample(), "Sample_Credit_Report.pdf")
    : extractReport(file, file.name));
export const runAnalysis = createAsyncThunk("report/analyze", (report: CreditReport) => analyzeReport(report));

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
    startOver: () => initialState,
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
      });
  },
});

export const { editField, focusIssue, backToReview, showResults, dismissError, startOver } = slice.actions;
export const store = configureStore({ reducer: { app: slice.reducer } });
export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;
