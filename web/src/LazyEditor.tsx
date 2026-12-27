import { lazy, Suspense, type ComponentProps } from "react";
import { LoadBoundary } from "./LoadBoundary";

// The code editor is by far the largest part of the site. It is downloaded on
// its own, so the problem can be read while it is still on its way.
const loadEditor = () => import("./Editor");
const Editor = lazy(loadEditor);

/** Start the download early, while the user is still choosing a problem. */
export const preloadEditor = () => void loadEditor().catch(() => {});

export function LazyEditor(props: ComponentProps<typeof Editor>) {
  return (
    <LoadBoundary>
      <Suspense fallback={<div className="editor panel-body muted">Loading editor…</div>}>
        <Editor {...props} />
      </Suspense>
    </LoadBoundary>
  );
}
