"""Calcula a cobertura e a carga da fila com e sem acerto de localização."""
import argparse
from collections import defaultdict
import json
from math import comb
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from prioriza.external import ABNORMAL, reference, sample_id
from prioriza.review import sector
from scipy.stats import binomtest


METHODS = {
    'original': ('original', 3), 'novo_classificador': ('original', 4),
    'novo_detector': ('refined', 3), 'ambos_refinados': ('refined', 4),
}
BUDGETS = (1, 2, 3, 5, 8)


def proposed_scores(cells, index):
    per_sector = {}
    for cell in cells:
        key = sector(cell[0] / 1024, cell[1] / 1024)
        per_sector[key] = max(per_sector.get(key, 0), cell[index])
    return [[*key, score] for key, score in sorted(per_sector.items(), key=lambda p: (-p[1], p[0]))]


def review(groups, method):
    rows = []
    for fields in groups.values():
        items = sorted(fields, key=lambda item: (-(item[2][method][0][2] if item[2][method] else 0), item[0]))
        any_positive = any(expected for _, expected, _ in items)
        first = next((i for i, (_, expected, _) in enumerate(items, 1) if expected), None)
        counts = []
        for _, expected, scores in items:
            shown = {tuple(pos[:2]) for pos in scores[method][:3]}
            counts.append((len(shown), len(expected & shown)))
        first_marked = next((i for i, (_, hits) in enumerate(counts, 1) if hits), None)
        rows.append((len(items), any_positive, first, first_marked, counts))
    return rows


def analyze(rows, ref, labels):
    groups = defaultdict(list)
    for row in rows:
        field = row.get('field')
        expected = {tuple(item) for item in reference(ref[field], labels)['consensus']}
        groups[sample_id(field)].append((field, expected, row['methods']))
    methods = {key: review(groups, key) for key in rows[0]['methods']}
    base = np.array([values[1] for values in next(iter(methods.values()))])
    if not base.any():
        raise ValueError('Nenhum grupo positivo na referência.')
    ix = np.random.default_rng(431).integers(len(base), size=(5000, len(base)))
    denom = base[ix].sum(axis=1)
    keep = denom > 0
    results = []
    for budget in BUDGETS:
        record = dict(fields_limit=budget, n_positive=int(base.sum()), total_groups=len(base), methods={})
        if 'original' in methods:
            control = np.asarray([bool(first and first <= budget) for _, _, first, _, _ in methods['original']])
            control_loc = np.asarray([bool(marked and marked <= budget) for _, _, _, marked, _ in methods['original']])
        for name, values in methods.items():
            hits = np.asarray([bool(first and first <= budget) for _, _, first, _, _ in values])
            localized = np.asarray([bool(i and i <= budget) for _, _, _, i, _ in values])
            shown, matched = 0, 0
            random_order = 0.
            for size, _, _, _, counts in values:
                quota = min(size, budget)
                shown += sum(n for n, _ in counts[:quota])
                matched += sum(n for _, n in counts[:quota])
                positives = sum(n > 0 for _, n in counts)
                random_order += 1 - comb(size - positives, quota) / comb(size, quota)
            item = dict(found=int(hits.sum()), localized=int(localized.sum()),
                        fields_reviewed=sum(min(size, budget) for size, *_ in values),
                        fields_available=sum(size for size, *_ in values), sectors_shown=shown,
                        sectors_matched=matched, random_order_expected=random_order)
            if 'original' in methods:
                for name_ci, result, base_outcome in [('ci95_vs_original', hits, control),
                                                      ('ci95_localized_vs_original', localized, control_loc)]:
                    diff = result.astype(int) - base_outcome.astype(int)
                    item[name_ci] = np.quantile(diff[ix].sum(axis=1)[keep] / denom[keep], [.025, .975]).tolist()
                gain = int((localized & ~control_loc).sum())
                loss = int((~localized & control_loc).sum())
                item['localized_gain'] = gain
                item['localized_loss'] = loss
                item['mcnemar_exact_p'] = float(binomtest(gain, gain + loss, p=.5).pvalue) if gain + loss else 1.
            record['methods'][name] = item
        results.append(record)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument('--combined', type=Path)
    sources.add_argument('--sectors', type=Path)
    parser.add_argument('--riva', type=Path, default=Path('local/riva-completa.zip'))
    parser.add_argument('--export-sectors', type=Path)
    parser.add_argument('--out', type=Path, default=Path('artifacts/remote-run/efetividade.json'))
    args = parser.parse_args()
    with ZipFile(args.riva) as archive:
        ref = json.loads(archive.read('annotations/annotations.json'))
    if args.combined:
        with args.combined.open() as stream:
            incoming = [json.loads(line) for line in stream]
        if any('field' not in item for item in incoming):
            lookup = json.loads(Path('artifacts/remote-run/mapping.json').read_text())['query']
            for item in incoming:
                item['field'] = lookup[item['file']]
        rows = [dict(field=item['field'], methods={
            method: proposed_scores(item[stage], score_index) for method, (stage, score_index) in METHODS.items()
        }) for item in incoming]
    elif args.sectors:
        rows = [json.loads(line) for line in args.sectors.read_text(encoding='utf-8').splitlines()]
    else:
        with Path('artifacts/riva/predicoes.jsonl').open() as stream:
            rows = [dict(field=row['field'], methods={'original': row['predictions']['cascade'],
                         'detector': row['predictions']['detector']}) for row in map(json.loads, stream)]
    if len(rows) != 959 or {row['field'] for row in rows} != ref.keys():
        raise ValueError('A avaliação precisa dos 959 campos.')
    if args.export_sectors:
        with args.export_sectors.open('w', encoding='utf-8') as handle:
            for row in rows:
                handle.write(json.dumps(row, separators=(',', ':')) + '\n')
    result = {key: analyze(rows, ref, labels) for key, labels in
              [('HSIL_SCC', {'HSIL', 'SCC'}), ('todos_anormais', ABNORMAL)]}
    args.out.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
