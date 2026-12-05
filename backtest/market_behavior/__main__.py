"""python -m backtest.market_behavior [--config v2] [--out DIR] [--no-b1]"""
import argparse
import logging
import os
import time

from .config import CONFIGS, DEFAULT
from .run import OUT_ROOT, load_inputs, run, write


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=DEFAULT, choices=sorted(CONFIGS))
    parser.add_argument('--out', help=f"output folder (default {OUT_ROOT}/<config>)")
    parser.add_argument('--no-b1', action='store_true', help="skip the current model's replay (B1 unavailable)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format='%(levelname)s %(name)s: %(message)s')
    cfg = CONFIGS[args.config]
    out = args.out or os.path.join(OUT_ROOT, cfg['version'])
    t0 = time.time()
    inputs = load_inputs(cfg['season'], with_b1=not args.no_b1)
    print(f"inputs read ({time.time() - t0:.0f} s)")
    progress = lambda k, n: print(f"  B1 replay {k}/{n}", end='\r' if k < n else '\n', flush=True)
    result = run(inputs, cfg, with_b1=not args.no_b1, progress=progress)
    paths = write(result, out)
    print(f"verdict: {result['verdict']['verdict']} ({'; '.join(result['verdict']['why'])})")
    print(f"cohort: {result['funnel']['cohort_lines']} lines; report: {paths['report']} ({time.time() - t0:.0f} s)")


if __name__ == '__main__':
    main()
