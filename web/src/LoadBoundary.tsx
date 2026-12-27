import { Component, type ReactNode } from "react";

/**
 * Catches a crash in one part of the page, so the rest keeps working. The usual
 * cause is a file that cannot be loaded, such as after the site was updated.
 */
export class LoadBoundary extends Component<{ children: ReactNode }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="load-error">
        <p>This part of the page couldn't load. Your code is saved.</p>
        <button onClick={() => window.location.reload()}>Reload the page</button>
      </div>
    );
  }
}
