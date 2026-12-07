import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, page, renderAt, resetLibrary, surahList, translationList, verse } from "./test-utils";

const reciter = { slug: "synthetic-reciter", name: "Synthetic Reciter", style: "murattal", license: "Synthetic audio licence", attribution: "Synthetic recitation attribution", source_url: "https://example.org/audio", offline_download_allowed: true };
const url = (v) => `https://audio.example.org/${v}.mp3`;

function setup(reciterOverrides = {}) {
  const api = mockApi({
    "GET /quran/surahs/": surahList,
    "GET /quran/translations/": translationList,
    "GET /quran/surahs/1/verses/": page([1, 2, 3].map((n) => verse(n))),
    "GET /quran/reciters/": { results: [{ ...reciter, ...reciterOverrides }] },
    "GET /quran/surahs/1/audio/": { reciter, results: [1, 2, 3].map((v) => ({ key: `quran:1:${v}`, url: url(v) })) },
  });
  const view = renderAt("#/quran/1");
  const audio = () => view.container.querySelector("audio");
  return { api, audio };
}

describe("Recitation", () => {
  let play;
  beforeEach(() => {
    resetLibrary();
    play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  });
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it("shows the reciter's licence and attribution", async () => {
    setup();
    const section = (await screen.findByRole("heading", { name: "Recitation" })).parentElement;
    expect(await within(section).findByText(/Synthetic recitation attribution/)).toHaveTextContent("License: Synthetic audio licence");
    expect(within(section).getByRole("link", { name: "Source" })).toHaveAttribute("href", "https://example.org/audio");
  });

  it("plays the surah verse by verse, highlighting the playing verse, then stops", async () => {
    const user = userEvent.setup();
    const { api, audio } = setup();
    await user.click(await screen.findByRole("button", { name: "Play surah" }));
    await waitFor(() => expect(audio()).toHaveAttribute("src", url(1)));
    expect(api.find("GET", "/quran/surahs/1/audio/")[0].params.get("reciter")).toBe("synthetic-reciter");
    expect(screen.getByText("Playing 1:1 (1 of 3)")).toBeInTheDocument();
    expect(screen.getByRole("article", { name: "Verse 1:1" })).toHaveAttribute("aria-current", "true");
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled();

    fireEvent.ended(audio());
    await waitFor(() => expect(audio()).toHaveAttribute("src", url(2)));
    expect(screen.getByRole("article", { name: "Verse 1:2" })).toHaveAttribute("aria-current", "true");
    expect(screen.getByRole("article", { name: "Verse 1:1" })).not.toHaveAttribute("aria-current");
    fireEvent.ended(audio());
    await waitFor(() => expect(audio()).toHaveAttribute("src", url(3)));
    fireEvent.ended(audio());
    await waitFor(() => expect(screen.queryByText(/Playing 1:3/)).not.toBeInTheDocument());
    expect(play).toHaveBeenCalledTimes(3);
  });

  it("repeats a single verse the chosen number of times", async () => {
    const user = userEvent.setup();
    const { audio } = setup();
    const repeat = await screen.findByRole("spinbutton", { name: "Repeat each verse" });
    await user.clear(repeat);
    await user.type(repeat, "2");
    await user.click(screen.getByRole("button", { name: "Play verse 1:2" }));
    await screen.findByText("Playing 1:2 (1 of 2)");
    fireEvent.ended(audio());
    await screen.findByText("Playing 1:2 (2 of 2)");
    expect(audio()).toHaveAttribute("src", url(2));
  });

  it("repeats a verse range", async () => {
    const user = userEvent.setup();
    const { audio } = setup();
    const from = await screen.findByRole("spinbutton", { name: "From verse" });
    await user.clear(from);
    await user.type(from, "2");
    const times = screen.getByRole("spinbutton", { name: "Times" });
    await user.clear(times);
    await user.type(times, "2");
    await user.click(screen.getByRole("button", { name: "Play range" }));
    await screen.findByText("Playing 1:2 (1 of 4)");
    const heard = [audio().getAttribute("src")];
    for (let i = 0; i < 3; i += 1) {
      fireEvent.ended(audio());
      await screen.findByText(`Playing ${i % 2 ? "1:2" : "1:3"} (${i + 2} of 4)`);
      heard.push(audio().getAttribute("src"));
    }
    expect(heard).toEqual([url(2), url(3), url(2), url(3)]);
  });

  it("applies the playback speed and keeps it for the next verse", async () => {
    const user = userEvent.setup();
    const { audio } = setup();
    await user.selectOptions(await screen.findByRole("combobox", { name: "Speed" }), "1.5");
    expect(audio().playbackRate).toBe(1.5);
    expect(audio().defaultPlaybackRate).toBe(1.5);
    await user.click(screen.getByRole("button", { name: "Play surah" }));
    await waitFor(() => expect(audio()).toHaveAttribute("src", url(1)));
    fireEvent.ended(audio());
    await waitFor(() => expect(audio()).toHaveAttribute("src", url(2)));
    expect(audio().playbackRate).toBe(1.5);
  });

  it("offers an offline download only when the reciter allows it", async () => {
    const user = userEvent.setup();
    setup();
    await user.click(await screen.findByRole("button", { name: "Play verse 1:1" }));
    expect(await screen.findByRole("link", { name: "Download this verse's audio" })).toHaveAttribute("href", url(1));
  });

  it("hides the download link when offline use is not allowed", async () => {
    const user = userEvent.setup();
    setup({ offline_download_allowed: false });
    await user.click(await screen.findByRole("button", { name: "Play verse 1:1" }));
    await screen.findByText("Playing 1:1 (1 of 1)");
    expect(screen.queryByRole("link", { name: "Download this verse's audio" })).not.toBeInTheDocument();
  });

  it("reports an audio error and stops", async () => {
    const user = userEvent.setup();
    const { audio } = setup();
    await user.click(await screen.findByRole("button", { name: "Play surah" }));
    await screen.findByText("Playing 1:1 (1 of 3)");
    fireEvent.error(audio());
    expect(await screen.findByRole("alert")).toHaveTextContent("Audio for 1:1 could not be played.");
    expect(screen.queryByText(/Playing 1:1/)).not.toBeInTheDocument();
  });

  it("says when no recitation is published", async () => {
    mockApi({
      "GET /quran/surahs/": surahList,
      "GET /quran/translations/": translationList,
      "GET /quran/surahs/1/verses/": page([verse(1)]),
      "GET /quran/reciters/": { results: [] },
    });
    renderAt("#/quran/1");
    expect(await screen.findByText("No recitations have been published yet.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Play verse 1:1" })).not.toBeInTheDocument();
  });
});
