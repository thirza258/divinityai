// Minimal, safe Markdown rendering for generated learning/report content.
// Headings, bullet lists and paragraphs only; raw HTML is never injected.
function inline(text) {
  const parts = text.split(/(\*\*[^*]+\*\*|\[[^\]]+\])/g);
  return parts.map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={index}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("[") && part.endsWith("]")) {
      return (
        <span key={index} className="inline-block bg-gold-100 text-gold-800 px-1 rounded text-xs border border-gold-300 mx-0.5">
          {part}
        </span>
      );
    }
    return <span key={index}>{part}</span>;
  });
}

export default function Markdown({ text, className = "" }) {
  const lines = String(text || "").split("\n");
  const blocks = [];
  let list = [];
  const flush = () => {
    if (list.length) {
      blocks.push(<ul key={`ul-${blocks.length}`} className="list-disc pl-5 space-y-1">{list}</ul>);
      list = [];
    }
  };
  lines.forEach((line, index) => {
    if (line.startsWith("- ")) {
      list.push(<li key={index}>{inline(line.slice(2))}</li>);
      return;
    }
    flush();
    if (line.startsWith("### ")) blocks.push(<h3 key={index} className="font-semibold text-base mt-3">{inline(line.slice(4))}</h3>);
    else if (line.startsWith("## ")) blocks.push(<h2 key={index} className="font-bold text-lg mt-4" style={{ color: "var(--color-islam-800)" }}>{inline(line.slice(3))}</h2>);
    else if (line.startsWith("# ")) blocks.push(<h1 key={index} className="font-bold text-xl mt-4">{inline(line.slice(2))}</h1>);
    else if (line.trim()) blocks.push(<p key={index}>{inline(line)}</p>);
  });
  flush();
  return <div className={`space-y-2 ${className}`}>{blocks}</div>;
}