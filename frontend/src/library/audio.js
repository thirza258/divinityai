// Recitation queue logic, kept free of the DOM so it can be unit-tested.
// Tracks are the API's per-verse entries: {key: "quran:<s>:<v>", url}.

export function verseOf(key) {
  return Number(String(key).split(":")[2]);
}

// Each verse in [from, to] plays `verseRepeat` times; the whole range then
// repeats `rangeRepeat` times.
export function buildQueue(tracks, { from = 1, to = Infinity, verseRepeat = 1, rangeRepeat = 1 } = {}) {
  const range = tracks.filter((track) => verseOf(track.key) >= from && verseOf(track.key) <= to);
  const queue = [];
  for (let round = 0; round < Math.max(1, rangeRepeat); round += 1) {
    for (const track of range) {
      for (let i = 0; i < Math.max(1, verseRepeat); i += 1) queue.push(track);
    }
  }
  return queue;
}

// Index of the next queue entry, or -1 when playback should stop.
export function nextIndex(queue, index) {
  return index + 1 < queue.length ? index + 1 : -1;
}
