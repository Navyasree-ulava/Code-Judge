import { useEffect, useState } from "react";
import { api, type Language } from "./api";

let loaded: Language[] | null = null; // the list never changes, so one request is enough

export function useLanguages() {
  const [languages, setLanguages] = useState(loaded);
  useEffect(() => {
    if (loaded) return;
    const controller = new AbortController();
    api.languages(controller.signal).then(
      (list) => setLanguages((loaded = list)),
      () => {}, // pages that need it say that the server cannot be reached
    );
    return () => controller.abort();
  }, []);
  return languages;
}
