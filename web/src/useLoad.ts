import { useEffect, useState } from "react";
import { ApiError } from "./api";
import { useAuth } from "./auth";

/** Load data when the page opens, and again whenever `key` changes. */
export function useLoad<T>(load: (signal: AbortSignal) => Promise<T>, key: string) {
  const { logOut } = useAuth();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    const controller = new AbortController(); // cancels the request if the user leaves
    setData(null);
    setError(null);
    load(controller.signal).then(setData, (reason) => {
      if (controller.signal.aborted) return;
      if (reason.status === 401) logOut();
      setError(reason);
    });
    return () => controller.abort();
  }, [key]);

  return { data, setData, error };
}
