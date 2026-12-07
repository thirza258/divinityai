import { useState } from "react";
import { apiRequest } from "../api";
import { useLibrary } from "./hooks";
import { webUrl } from "./format";

export function Breadcrumbs({ items }) {
  return (
    <nav aria-label="Breadcrumb" className="text-sm text-dune-700 mb-4">
      <ol className="flex flex-wrap gap-1">
        {items.map(([label, href], i) => (
          <li key={i} className="min-w-0">
            {i > 0 && <span aria-hidden="true" className="mx-1">›</span>}
            {href && i < items.length - 1
              ? <a href={href} className="underline underline-offset-4 hover:text-islam-800">{label}</a>
              : <span aria-current={i === items.length - 1 ? "page" : undefined}>{label}</span>}
          </li>
        ))}
      </ol>
    </nav>
  );
}

export function Loading({ children = "Loading…" }) {
  return <p role="status" className="text-dune-700 py-4">{children}</p>;
}

export function ErrorMessage({ error, children = "Something went wrong." }) {
  return <p role="alert" className="account-error my-3">{children}{error?.message ? ` ${error.message}` : ""}</p>;
}

export function Empty({ children }) {
  return <p className="border border-dashed border-dune-400 bg-dune-50 p-4 my-3 text-dune-700">{children}</p>;
}

// Renders the loading / error / not-found state for a useApi result, or null when data is ready.
export function RequestState({ result, notFound = "This item is not available in the published data." }) {
  if (result.loading) return <Loading />;
  if (result.error?.status === 404) return <Empty>{notFound}</Empty>;
  if (result.error) return <ErrorMessage error={result.error}>Could not load this page.</ErrorMessage>;
  return null;
}

export function Attribution({ dataset, label = "Source" }) {
  if (!dataset) return null;
  const url = webUrl(dataset.source_url);
  return (
    <p className="text-xs text-dune-700 mt-3">
      {label}: {dataset.name || dataset.identifier}{dataset.version ? ` (version ${dataset.version})` : ""}
      {dataset.license && <> · License: {dataset.license}</>}
      {dataset.attribution && <> · {dataset.attribution}</>}
      {url && <> · <a href={url} target="_blank" rel="noopener noreferrer" className="underline">Original source</a></>}
    </p>
  );
}

export function BookmarkButton({ targetKey, label = "Bookmark" }) {
  const { user, requireSignIn } = useLibrary();
  const [state, setState] = useState("idle");

  async function save() {
    if (!user) {
      setState("signin");
      requireSignIn();
      return;
    }
    setState("saving");
    try {
      await apiRequest("/library/bookmarks/", { method: "POST", body: { target_key: targetKey, collection: null, note: "" } });
      setState("saved");
    } catch {
      setState("error");
    }
  }

  return (
    <>
      <button type="button" className="account-button" onClick={save} disabled={state === "saving"}>
        {state === "saved" ? "Bookmarked" : state === "saving" ? "Saving…" : label}
      </button>
      {state === "signin" && <span role="status" className="text-xs text-dune-700">Sign in to save bookmarks.</span>}
      {state === "error" && <span role="alert" className="text-xs text-red-700">Bookmark not saved. Please try again.</span>}
    </>
  );
}
