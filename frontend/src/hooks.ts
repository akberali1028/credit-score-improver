import { useDispatch, useSelector } from "react-redux";
import type { AppDispatch, RootState } from "./store";

export const useAppDispatch = useDispatch.withTypes<AppDispatch>();
export const useApp = <T,>(pick: (state: RootState["app"]) => T) => useSelector((s: RootState) => pick(s.app));
