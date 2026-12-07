import { useState } from "react";
import { webUrl } from "./format";
import { ErrorMessage, Loading } from "./ui";

const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 2];

export default function RecitationControls({ player, verseCount }) {
  // Raw text so a field can be cleared while typing; numbers are clamped on use.
  const [fields, setFields] = useState({ repeat: "1", from: "1", to: String(verseCount || 1), times: "1" });
  const { reciter, current, audioRef, onEnded, onError } = player;
  const sourceUrl = webUrl(reciter?.source_url);
  const downloadUrl = reciter?.offline_download_allowed && current ? webUrl(current.url) : null;
  const count = (value) => Math.max(1, Math.min(20, Number(value) || 1));
  const verseNumber = (value) => Math.max(1, Math.min(verseCount || 1, Number(value) || 1));
  const field = (name) => (event) => {
    setFields({ ...fields, [name]: event.target.value });
    if (name === "repeat") player.setVerseRepeat(count(event.target.value));
  };
  const from = verseNumber(fields.from);
  const to = verseNumber(fields.to);

  let body;
  if (player.reciters.loading) body = <Loading>Loading reciters…</Loading>;
  else if (player.reciters.error) body = <ErrorMessage error={player.reciters.error}>Reciters could not be loaded.</ErrorMessage>;
  else if (!reciter) body = <p className="text-sm text-dune-700">No recitations have been published yet.</p>;
  else body = (
    <div className="space-y-3">
      <label className="account-label">Reciter
        <select className="account-input" value={reciter.slug} onChange={(e) => player.selectReciter(e.target.value)}>
          {player.list.map((r) => <option key={r.slug} value={r.slug}>{r.name}{r.style ? ` (${r.style})` : ""}</option>)}
        </select>
      </label>
      <p className="text-xs text-dune-700">
        Recitation: {reciter.name}{reciter.license && ` · License: ${reciter.license}`}{reciter.attribution && ` · ${reciter.attribution}`}
        {sourceUrl && <> · <a href={sourceUrl} target="_blank" rel="noopener noreferrer" className="underline">Source</a></>}
        {" · Audio is streamed from the source above, not hosted by DivinityAI."}
      </p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="account-button account-primary" onClick={() => player.play({ rangeRepeat: 1 })}>Play surah</button>
        <button type="button" className="account-button" disabled={!current} onClick={player.togglePause}>{player.paused ? "Resume" : "Pause"}</button>
        <button type="button" className="account-button" disabled={!current} onClick={player.stop}>Stop</button>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <label className="account-label">Repeat each verse
          <input type="number" className="account-input w-24" min={1} max={20} value={fields.repeat} onChange={field("repeat")} />
        </label>
        <label className="account-label">Speed
          <select className="account-input" value={player.speed} onChange={(e) => player.setSpeed(Number(e.target.value))}>
            {SPEEDS.map((s) => <option key={s} value={s}>{s}×</option>)}
          </select>
        </label>
      </div>
      <fieldset className="flex flex-wrap items-end gap-3">
        <legend className="account-label">Repeat a range of verses</legend>
        <label className="account-label">From verse
          <input type="number" className="account-input w-24" min={1} max={verseCount} value={fields.from} onChange={field("from")} />
        </label>
        <label className="account-label">To verse
          <input type="number" className="account-input w-24" min={1} max={verseCount} value={fields.to} onChange={field("to")} />
        </label>
        <label className="account-label">Times
          <input type="number" className="account-input w-24" min={1} max={20} value={fields.times} onChange={field("times")} />
        </label>
        <button type="button" className="account-button" onClick={() => player.play({ from: Math.min(from, to), to: Math.max(from, to), rangeRepeat: count(fields.times) })}>Play range</button>
      </fieldset>
      <p role="status" className="text-sm text-dune-800">
        {current ? `${player.paused ? "Paused" : "Playing"} ${current.key.replace("quran:", "")} (${player.position} of ${player.total})` : ""}
      </p>
      {downloadUrl && <a href={downloadUrl} download className="text-sm underline">Download this verse's audio</a>}
    </div>
  );

  return (
    <section aria-labelledby="recitation-heading" className="border border-dune-300 bg-dune-50 p-4 min-w-0">
      <h2 id="recitation-heading" className="font-semibold text-islam-800 mb-2">Recitation</h2>
      {body}
      {player.error && <p role="alert" className="account-error mt-3">{player.error}</p>}
      <audio ref={audioRef} preload="none" onEnded={onEnded} onError={onError} />
    </section>
  );
}
