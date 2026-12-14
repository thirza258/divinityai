import { Component, StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { loadLocale } from "../shared/i18n";
import "../index.css";
import "./library.css";
import Library from "./Library";

/* Last-resort guard: a render error must never leave a blank page */
class ErrorBoundary extends Component {
  state = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error, info) {
    console.error("Unhandled render error:", error, info);
  }

  render() {
    if (!this.state.hasError) return this.props.children;
    return (
      <div className="p-8 text-center">
        <h1 className="text-xl font-bold mb-2">Something went wrong</h1>
        <p className="mb-4">Sorry — the page hit an unexpected error. Please reload to continue.</p>
        <button type="button" className="account-button" onClick={() => window.location.reload()}>Reload</button>
      </div>
    );
  }
}

loadLocale().then(() => {
  createRoot(document.getElementById("root")).render(
    <StrictMode>
      <ErrorBoundary>
        <Library />
      </ErrorBoundary>
    </StrictMode>,
  );
});
