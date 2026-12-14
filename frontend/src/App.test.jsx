import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';

// Mock fetch globally, routed by URL: the health poll (fired on mount every
// render) gets a canned healthy response so it can never consume the mocks
// meant for the query endpoint. Tests control the query endpoint via mockQuery().
const mockFetch = vi.fn();
globalThis.fetch = mockFetch;

let queryImpl;

function mockQuery(impl) {
  queryImpl = impl;
}

function jsonResponse(body, ok = true, status = 200) {
  return { ok, status, json: () => Promise.resolve(body) };
}

const queryCalls = () =>
  mockFetch.mock.calls.filter(([url]) => String(url).includes('/api/v1/query'));

async function renderApp() {
  render(<App />);
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Your question' })).not.toBeDisabled());
}

describe('App', () => {
  beforeEach(() => {
    mockFetch.mockReset();
    queryImpl = () =>
      Promise.resolve(
        jsonResponse({
          answer: 'Default answer.',
          sources: [],
          citations: [],
          intent: 'general',
          safety: {},
          pipeline_meta: {},
        })
      );
    mockFetch.mockImplementation((url) => {
      if (String(url).includes('/api/v1/health')) {
        return Promise.resolve(jsonResponse({ status: 'ok', phase: 2, checks: {} }));
      }
      if (String(url).includes('/api/v1/auth/session')) {
        return Promise.resolve(jsonResponse({ user: null, csrf_token: 'test-csrf' }));
      }
      return queryImpl();
    });
  });

  // =========================================================================
  // Rendering tests
  // =========================================================================

  it('renders the app title', async () => {
    await renderApp();
    const elements = screen.getAllByText('DivinityAI');
    expect(elements.length).toBeGreaterThanOrEqual(1);
    // The h1 heading should exist
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('DivinityAI');
  });

  it('renders the subtitle', async () => {
    await renderApp();
    expect(screen.getByText('Quran & Hadith QA')).toBeInTheDocument();
  });

  it('renders the welcome message', async () => {
    await renderApp();
    expect(
      screen.getByText(/Welcome to DivinityAI/)
    ).toBeInTheDocument();
  });

  it('renders the input field', async () => {
    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    expect(input).toBeInTheDocument();
  });

  it('renders the language selector', async () => {
    await renderApp();
    const select = screen.getByRole('combobox', { name: 'Answer language' });
    expect(select).toBeInTheDocument();
    expect(screen.getByText('EN')).toBeInTheDocument();
  });

  it('renders the submit button', async () => {
    await renderApp();
    const button = screen.getByRole('button', { name: /Ask/i });
    expect(button).toBeInTheDocument();
  });

  it('renders example question buttons', async () => {
    await renderApp();
    expect(
      screen.getByText('What does the Quran say about patience?')
    ).toBeInTheDocument();
    expect(
      screen.getByText('Hadith about seeking knowledge')
    ).toBeInTheDocument();
    expect(
      screen.getByText('What is the ruling on zakat?')
    ).toBeInTheDocument();
  });

  it('renders the footer disclaimer', async () => {
    await renderApp();
    const elements = screen.getAllByText(/Not a fatwa-issuing system/);
    expect(elements.length).toBeGreaterThanOrEqual(1);
  });

  // =========================================================================
  // Interaction tests
  // =========================================================================

  it('disables submit button when input is empty', async () => {
    await renderApp();
    const button = screen.getByRole('button', { name: /Ask/i });
    expect(button).toBeDisabled();
  });

  it('enables submit button when input has text', async () => {
    const user = userEvent.setup();
    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'What is patience?');
    expect(button).not.toBeDisabled();
  });

  it('updates input value when typing', async () => {
    const user = userEvent.setup();
    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);

    await user.type(input, 'Hello');
    expect(input).toHaveValue('Hello');
  });

  it('clears input after submitting', async () => {
    const user = userEvent.setup();
    mockQuery(() =>
      Promise.resolve(
        jsonResponse({
          answer: 'The Quran says...',
          sources: [],
          citations: [],
          intent: 'general',
          safety: {},
          pipeline_meta: {},
        })
      )
    );

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'Test query');
    await user.click(button);

    await waitFor(() => {
      expect(input).toHaveValue('');
    });
  });

  it('clicking an example question fills the input', async () => {
    const user = userEvent.setup();
    await renderApp();
    const exampleBtn = screen.getByText('What does the Quran say about patience?');

    await user.click(exampleBtn);

    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    expect(input).toHaveValue('What does the Quran say about patience?');
  });

  it('changes language when selector is changed', async () => {
    const user = userEvent.setup();
    await renderApp();
    const select = screen.getByRole('combobox', { name: 'Answer language' });

    await user.selectOptions(select, 'ar');
    expect(select).toHaveValue('ar');

    await user.selectOptions(select, 'id');
    expect(select).toHaveValue('id');
  });

  // =========================================================================
  // API interaction tests
  // =========================================================================

  it('sends a POST request with correct payload', async () => {
    const user = userEvent.setup();

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'What is Islam?');
    await user.click(button);

    expect(queryCalls()).toHaveLength(1);
    const [url, options] = queryCalls()[0];
    expect(url).toContain('/api/v1/query');
    expect(options.method).toBe('POST');
    expect(options.headers['Content-Type']).toBe('application/json');
    // Requests must carry an abort signal so they can time out
    expect(options.signal).toBeDefined();

    const body = JSON.parse(options.body);
    expect(body.query).toBe('What is Islam?');
    expect(body.language).toBe('en');
    expect(body.max_sources).toBe(5);
  });

  it('displays the bot response after successful API call', async () => {
    const user = userEvent.setup();
    mockQuery(() =>
      Promise.resolve(
        jsonResponse({
          answer: 'The Quran emphasizes patience.',
          sources: [
            {
              source_tag: 'Q 2:153',
              corpus: 'quran',
              text_ar: '...',
              text_en: 'O you who have believed...',
              verification_status: 'exact',
              retrieval_score: 0.94,
            },
          ],
          citations: ['Q 2:153'],
          intent: 'quran_verse',
          safety: {
            hallucination_detected: false,
            flagged_spans: [],
            fatwa_boundary_triggered: false,
            disclaimer: null,
          },
          pipeline_meta: { phase: 1, llm_calls: 1, elapsed: 0.5 },
        })
      )
    );

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'patience');
    await user.click(button);

    await waitFor(() => {
      expect(screen.getByText('The Quran emphasizes patience.')).toBeInTheDocument();
    });
  });

  it('shows sources section when sources are returned', async () => {
    const user = userEvent.setup();
    mockQuery(() =>
      Promise.resolve(
        jsonResponse({
          answer: 'Answer with sources.',
          sources: [
            {
              source_tag: 'Q 2:153',
              corpus: 'quran',
              text_ar: '...',
              text_en: 'O you who have believed...',
              verification_status: 'exact',
              retrieval_score: 0.94,
            },
          ],
          citations: ['Q 2:153'],
          intent: 'quran_verse',
          safety: {},
          pipeline_meta: {},
        })
      )
    );

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'test');
    await user.click(button);

    await waitFor(() => {
      expect(screen.getByText(/Sources \(1\)/)).toBeInTheDocument();
    });
  });

  it('shows safety disclaimer when present', async () => {
    const user = userEvent.setup();
    mockQuery(() =>
      Promise.resolve(
        jsonResponse({
          answer: 'Regarding talaq...',
          sources: [],
          citations: [],
          intent: 'fiqh',
          safety: {
            hallucination_detected: false,
            flagged_spans: [],
            fatwa_boundary_triggered: true,
            disclaimer: 'For a definitive ruling, please consult a qualified scholar.',
          },
          pipeline_meta: {},
        })
      )
    );

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'divorce');
    await user.click(button);

    await waitFor(() => {
      expect(
        screen.getByText(/For a definitive ruling, please consult a qualified scholar/)
      ).toBeInTheDocument();
    });
  });

  it('shows error message on API failure', async () => {
    const user = userEvent.setup();
    mockQuery(() =>
      Promise.resolve(
        jsonResponse(
          {
            error: 'Pipeline processing failed',
            detail: 'Something went wrong',
          },
          false,
          500
        )
      )
    );

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'test');
    await user.click(button);

    // The specific server detail is surfaced, loading is cleared, input usable
    await waitFor(() => {
      expect(
        screen.getByText(/Sorry, something went wrong: Something went wrong/)
      ).toBeInTheDocument();
    });
    expect(screen.queryByText(/Searching Quran & Hadith/)).not.toBeInTheDocument();
    expect(input).not.toBeDisabled();
  });

  it('shows error message on network failure', async () => {
    const user = userEvent.setup();
    mockQuery(() => Promise.reject(new TypeError('Failed to fetch')));

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'test');
    await user.click(button);

    await waitFor(() => {
      expect(
        screen.getByText(/Sorry, something went wrong: Failed to fetch/)
      ).toBeInTheDocument();
    });
    expect(input).not.toBeDisabled();
  });

  it('shows a readable error when the response body is not JSON', async () => {
    const user = userEvent.setup();
    // e.g. an nginx 502/504 HTML page — res.json() rejects
    mockQuery(() =>
      Promise.resolve({
        ok: false,
        status: 502,
        json: () => Promise.reject(new SyntaxError('Unexpected token <')),
      })
    );

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'test');
    await user.click(button);

    await waitFor(() => {
      expect(screen.getByText(/HTTP 502/)).toBeInTheDocument();
    });
    expect(input).not.toBeDisabled();
  });

  it('renders a backend chat-shaped error (HTTP 200, error flag) as an error bubble', async () => {
    const user = userEvent.setup();
    mockQuery(() =>
      Promise.resolve(
        jsonResponse({
          answer: 'Sorry — something went wrong while processing your question.',
          error: true,
          sources: [],
          citations: [],
          intent: 'error',
          safety: {},
          pipeline_meta: {},
        })
      )
    );

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'test');
    await user.click(button);

    await waitFor(() => {
      expect(
        screen.getByText(/Sorry — something went wrong while processing your question/)
      ).toBeInTheDocument();
    });
    expect(input).not.toBeDisabled();
  });

  it('shows a fallback message when the answer is empty', async () => {
    const user = userEvent.setup();
    mockQuery(() =>
      Promise.resolve(
        jsonResponse({
          answer: '',
          sources: [],
          citations: [],
          intent: 'general',
          safety: {},
          pipeline_meta: {},
        })
      )
    );

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'test');
    await user.click(button);

    await waitFor(() => {
      expect(screen.getByText(/no answer was received/)).toBeInTheDocument();
    });
  });

  // =========================================================================
  // Citation formatting tests
  // =========================================================================

  it('renders Quran citations with styled spans', async () => {
    const user = userEvent.setup();
    mockQuery(() =>
      Promise.resolve(
        jsonResponse({
          answer: 'Allah says [Q 2:255] is the greatest verse.',
          sources: [],
          citations: ['Q 2:255'],
          intent: 'quran_verse',
          safety: {},
          pipeline_meta: {},
        })
      )
    );

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'ayatul kursi');
    await user.click(button);

    await waitFor(() => {
      expect(screen.getByText('[Q 2:255]')).toBeInTheDocument();
    });
  });

  it('renders **bold** markdown as bold text without literal asterisks', async () => {
    const user = userEvent.setup();
    mockQuery(() =>
      Promise.resolve(
        jsonResponse({
          answer: '**Evidence:**\n- **[Q 2:153]** – Seek help through patience.',
          sources: [],
          citations: ['Q 2:153'],
          intent: 'quran_verse',
          safety: {},
          pipeline_meta: {},
        })
      )
    );

    await renderApp();
    await user.type(screen.getByPlaceholderText(/Ask about the Quran or Hadith/), 'patience');
    await user.click(screen.getByRole('button', { name: /Ask/i }));

    await waitFor(() => {
      expect(screen.getByText('Evidence:').closest('strong')).not.toBeNull();
    });
    expect(screen.getByText('[Q 2:153]').closest('strong')).not.toBeNull();
    expect(document.body.textContent).not.toContain('**');
  });

  // =========================================================================
  // Loading state tests
  // =========================================================================

  it('shows loading indicator while waiting for response', async () => {
    const user = userEvent.setup();
    // Create a promise that doesn't resolve immediately
    let resolvePromise;
    const promise = new Promise((resolve) => {
      resolvePromise = resolve;
    });
    mockQuery(() => promise);

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'test');
    await user.click(button);

    expect(screen.getByText(/Searching Quran & Hadith/)).toBeInTheDocument();

    // Clean up
    resolvePromise(
      jsonResponse({
        answer: 'Done',
        sources: [],
        citations: [],
        intent: 'general',
        safety: {},
        pipeline_meta: {},
      })
    );
    await waitFor(() => {
      expect(screen.queryByText(/Searching Quran & Hadith/)).not.toBeInTheDocument();
    });
  });

  it('disables input while loading', async () => {
    const user = userEvent.setup();
    let resolvePromise;
    const promise = new Promise((resolve) => {
      resolvePromise = resolve;
    });
    mockQuery(() => promise);

    await renderApp();
    const input = screen.getByPlaceholderText(/Ask about the Quran or Hadith/);
    const button = screen.getByRole('button', { name: /Ask/i });

    await user.type(input, 'test');
    await user.click(button);

    expect(input).toBeDisabled();

    // Clean up
    resolvePromise(
      jsonResponse({
        answer: 'Done',
        sources: [],
        citations: [],
        intent: 'general',
        safety: {},
        pipeline_meta: {},
      })
    );
    await waitFor(() => {
      expect(input).not.toBeDisabled();
    });
  });

  // =========================================================================
  // Claim verification
  // =========================================================================

  // Synthetic placeholder passages and tags, not Quran or Hadith text.
  const verifiedAnswer = {
    answer: 'Travellers rest at the blue well. [Q 901:1]',
    sources: [],
    citations: ['Q 901:1'],
    intent: 'general',
    safety: {},
    pipeline_meta: {},
    verification: {
      checked: true,
      claims: [
        { text: 'Travellers rest at the blue well. [Q 901:1]', status: 'supported', citations: ['Q 901:1'], supporting_sources: ['Q 901:1'], reason: 'Passage A says this.' },
        { text: 'Resting guarantees wealth.', status: 'unsupported', citations: [], supporting_sources: [], reason: 'States a fact without citing a retrieved passage.' },
        { text: 'This suggests rest is valued.', status: 'interpretation', citations: [], supporting_sources: ['Q 901:1'], reason: '' },
      ],
      summary: { supported: 1, partially_supported: 0, contradicted: 0, unsupported: 1, interpretation: 1, requires_scholarly_review: 0 },
      contradictions: [
        { group_id: 'g1', sources: ['Q 901:1', 'Q 901:2'], kind: 'genuine_disagreement', summary: 'The passages name different times for resting.', notes: '' },
      ],
      contradictions_checked: true,
    },
  };

  async function ask(response) {
    const user = userEvent.setup();
    mockQuery(() => Promise.resolve(jsonResponse(response)));
    await renderApp();
    await user.type(screen.getByPlaceholderText(/Ask about the Quran or Hadith/), 'test');
    await user.click(screen.getByRole('button', { name: /Ask/i }));
  }

  it('shows claim statuses, counts, and the not-a-certification note', async () => {
    await ask(verifiedAnswer);
    expect(await screen.findByText('Verification (3 claims checked)')).toBeInTheDocument();
    expect(screen.getByText('Supported by cited passage: 1')).toBeInTheDocument();
    expect(screen.getByText('Not supported by retrieved passages: 1')).toBeInTheDocument();
    expect(screen.getByText('Interpretation: 1')).toBeInTheDocument();
    expect(screen.queryByText(/Contradicted by a retrieved passage/)).not.toBeInTheDocument();
    expect(screen.getByText('Resting guarantees wealth.')).toBeInTheDocument();
    expect(screen.getByText('States a fact without citing a retrieved passage.')).toBeInTheDocument();
    expect(screen.getByText(/removed from the answer/)).toBeInTheDocument();
    expect(screen.getByText(/not a certification of religious correctness/)).toBeInTheDocument();
  });

  it('lists differing passages neutrally with their source tags', async () => {
    await ask(verifiedAnswer);
    expect(await screen.findByText('Retrieved passages differ (1)')).toBeInTheDocument();
    expect(screen.getByText('Q 901:1 · Q 901:2')).toBeInTheDocument();
    expect(screen.getByText('The passages name different times for resting.')).toBeInTheDocument();
    expect(screen.getByText(/does not decide between them/)).toBeInTheDocument();
  });

  it('says when verification could not be completed', async () => {
    await ask({
      ...verifiedAnswer,
      verification: { checked: false, claims: [], summary: {}, contradictions: [], contradictions_checked: false },
    });
    expect(await screen.findByText('Verification (not completed)')).toBeInTheDocument();
    expect(screen.getByText(/could not be checked automatically/)).toBeInTheDocument();
    expect(screen.queryByText(/Retrieved passages differ/)).not.toBeInTheDocument();
  });

  it('renders no verification section for answers without verification', async () => {
    await ask({ ...verifiedAnswer, verification: undefined });
    expect(await screen.findAllByText(/Travellers rest at the blue well/)).not.toHaveLength(0);
    expect(screen.queryByText(/^Verification/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Retrieved passages differ/)).not.toBeInTheDocument();
  });

  it('shows verification again when a saved conversation is reopened', async () => {
    const user = userEvent.setup();
    const chat = { id: 'chat-1', title: 'Synthetic chat', language: 'en', updated_at: '2026-09-17T10:00:00Z' };
    mockFetch.mockImplementation((url) => {
      const path = new URL(String(url), 'http://localhost').pathname;
      const body = path.endsWith('/auth/session') ? { user: { id: 7, name: 'Reader', email: 'r@example.com', memory_enabled: false }, csrf_token: 't' }
        : path.endsWith('/conversations') ? { results: [chat], count: 1, next: null }
        : path.endsWith('/conversations/chat-1') ? { ...chat, messages: [
          { role: 'user', content: 'When do travellers rest?', response: {} },
          { role: 'assistant', content: verifiedAnswer.answer, response: verifiedAnswer },
        ] }
        : { status: 'ok', checks: {} };
      return Promise.resolve(jsonResponse(body));
    });
    render(<App />);
    await user.click(await screen.findByRole('button', { name: 'Open Synthetic chat' }));
    expect(await screen.findByText('Verification (3 claims checked)')).toBeInTheDocument();
    expect(screen.getByText('Retrieved passages differ (1)')).toBeInTheDocument();
  });
});
