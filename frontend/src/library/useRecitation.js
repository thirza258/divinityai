import { useEffect, useRef, useState } from "react";
import { apiRequest } from "../api";
import { buildQueue, nextIndex } from "./audio";
import { useApi, useStoredState, withParams } from "./hooks";

// Audio state for one surah. The <audio> element is rendered by
// RecitationControls and attached through `audioRef`.
export function useRecitation(surah) {
  const reciters = useApi(surah ? "/quran/reciters/" : null);
  const list = reciters.data?.results || [];
  const [slug, setSlug] = useStoredState("library.reciter", "");
  const reciter = list.find((r) => r.slug === slug) || list[0] || null;
  const audioRef = useRef(null);
  const trackCache = useRef({});
  const [queue, setQueue] = useState([]);
  const [index, setIndex] = useState(-1);
  const [paused, setPaused] = useState(false);
  const [error, setError] = useState("");
  const [speed, setSpeed] = useState(1);
  const [verseRepeat, setVerseRepeat] = useState(1);
  const current = queue[index] || null;

  async function tracks() {
    const cacheKey = `${surah}|${reciter.slug}`;
    trackCache.current[cacheKey] ??= apiRequest(withParams(`/quran/surahs/${surah}/audio/`, { reciter: reciter.slug })).then((data) => data.results || []);
    try {
      return await trackCache.current[cacheKey];
    } catch (err) {
      delete trackCache.current[cacheKey];
      throw err;
    }
  }

  async function play(options) {
    if (!reciter) return;
    setError("");
    try {
      const next = buildQueue(await tracks(), { verseRepeat, ...options });
      if (!next.length) {
        setError("No recitation audio is available for this selection.");
        return;
      }
      setQueue(next);
      setIndex(0);
      setPaused(false);
    } catch (err) {
      setError(`The recitation could not be loaded. ${err.message}`);
    }
  }

  function stop() {
    audioRef.current?.pause();
    setIndex(-1);
    setPaused(false);
  }

  function togglePause() {
    const audio = audioRef.current;
    if (!audio || !current) return;
    if (paused) Promise.resolve(audio.play()).catch(() => setError("Playback could not resume."));
    else audio.pause();
    setPaused(!paused);
  }

  // Load each queue step. A new src resets playbackRate to defaultPlaybackRate,
  // which the speed effect below keeps in step with the chosen speed.
  useEffect(() => {
    const audio = audioRef.current;
    if (!audio || !current) return;
    audio.src = current.url;
    audio.playbackRate = audio.defaultPlaybackRate;
    Promise.resolve(audio.play()).catch(() => setError("Playback was blocked or failed. Press a play button to try again."));
  }, [current, index]);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.defaultPlaybackRate = speed;
    audio.playbackRate = speed;
  }, [speed]);

  return {
    reciters, list, reciter, current, position: index + 1, total: queue.length, paused, error, speed, audioRef,
    selectReciter: (value) => { stop(); setSlug(value); },
    setSpeed, setVerseRepeat, play, stop, togglePause,
    playVerse: (verse) => play({ from: verse, to: verse }),
    onEnded: () => {
      const next = nextIndex(queue, index);
      if (next < 0) stop();
      else setIndex(next);
    },
    onError: () => {
      if (!current) return;
      setError(`Audio for ${current.key.replace("quran:", "")} could not be played. Check your connection or choose another reciter.`);
      stop();
    },
  };
}
