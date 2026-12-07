import { PROVENANCE_LABELS } from "./format";
import { keyLabel, keyToHref } from "./routes";
import { useApi, withParams } from "./hooks";
import { Empty, ErrorMessage, Loading } from "./ui";

// Established references first; AI suggestions last and visibly different.
const GROUPS = ["source", "editorial", "ai_inferred"];

function Item({ item }) {
  const other = item.direction === "incoming" ? item.subject_key : item.object_key;
  const href = keyToHref(other);
  const ai = item.provenance === "ai_inferred";
  return (
    <li data-provenance={item.provenance} className={`p-3 text-sm min-w-0 ${ai ? "border-2 border-dashed border-dune-400 bg-dune-100 text-dune-700" : "border border-dune-300 bg-dune-50"}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span>{item.predicate.replace(/_/g, " ")}{item.direction === "incoming" ? " (from)" : ""}:</span>
        {href ? <a href={href} className={`underline underline-offset-4 ${ai ? "" : "font-semibold text-islam-800"}`}>{keyLabel(other)}</a> : <span>{keyLabel(other)}</span>}
        <span className={`text-xs px-1.5 py-0.5 border ${ai ? "border-dashed border-dune-500 italic" : "border-islam-800 text-islam-800"}`}>{PROVENANCE_LABELS[item.provenance] || item.provenance}</span>
      </div>
      {(item.status || typeof item.provenance_detail === "string" || item.dataset) && (
        <p className="text-xs text-dune-700 mt-1">
          {[item.status && `Status: ${item.status}`, typeof item.provenance_detail === "string" && item.provenance_detail, item.dataset && `Dataset: ${item.dataset.name || item.dataset.identifier}`].filter(Boolean).join(" · ")}
        </p>
      )}
    </li>
  );
}

export default function CrossReferences({ targetKey }) {
  const xref = useApi(withParams("/xref/", { key: targetKey }));
  const results = xref.data?.results || [];
  const groups = [...GROUPS, ...new Set(results.map((r) => r.provenance).filter((p) => !GROUPS.includes(p)))]
    .map((provenance) => [provenance, results.filter((r) => r.provenance === provenance)])
    .filter(([, items]) => items.length);

  return (
    <section aria-labelledby="xref-heading" className="space-y-3">
      <h2 id="xref-heading" className="text-xl font-semibold text-islam-800">Cross-references</h2>
      {xref.loading ? <Loading /> : xref.error ? <ErrorMessage error={xref.error}>Cross-references could not be loaded.</ErrorMessage>
        : !groups.length ? <Empty>No cross-references are recorded for this item.</Empty>
        : groups.map(([provenance, items]) => (
          <div key={provenance}>
            <h3 className="font-semibold text-dune-800 mb-2">{PROVENANCE_LABELS[provenance] || provenance}</h3>
            {provenance === "ai_inferred" && <p className="text-xs text-dune-700 mb-2">These links were suggested automatically and have not been reviewed. They are not established references.</p>}
            <ul className="space-y-2">{items.map((item, i) => <Item key={i} item={item} />)}</ul>
          </div>
        ))}
    </section>
  );
}
