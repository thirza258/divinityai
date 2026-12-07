"""
Run the retrieval benchmark.

    cd backend
    python -m evaluation --modes existing,dense_only,hybrid --out evaluation_results
    python -m evaluation --e2e --price-per-call 0.0004

Needs the same environment as the server (Ollama, ChromaDB, BM25 index
files, LLM provider and reranker as each mode requires).
"""

import argparse
import os
from pathlib import Path

DEFAULT_DATASET = Path(__file__).resolve().parent / 'datasets' / 'seed_v1.json'


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog='python -m evaluation', description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dataset', default=str(DEFAULT_DATASET), help='benchmark JSON file')
    parser.add_argument('--modes', default='', help='comma-separated retrieval modes (default: all)')
    parser.add_argument('--e2e', action='store_true', help='also run the full pipeline per item')
    parser.add_argument('--price-per-call', type=float, default=None, help='USD per LLM call, for cost_per_query')
    parser.add_argument('--out', default='evaluation_results', help='output directory')
    args = parser.parse_args(argv)

    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')
    import django
    django.setup()

    from .runner import MODES, build_report, load_dataset, run_e2e_eval, run_retrieval_eval, write_report

    dataset = load_dataset(args.dataset)
    modes = [m.strip() for m in args.modes.split(',') if m.strip()] or list(MODES)
    results = run_retrieval_eval(dataset['items'], modes)
    e2e = run_e2e_eval(dataset['items'], price_per_call=args.price_per_call) if args.e2e else None
    json_path, md_path = write_report(build_report(dataset, results, e2e), args.out)
    print(md_path.read_text(encoding='utf-8'))
    print(f'Wrote {json_path} and {md_path}')


if __name__ == '__main__':
    main()
