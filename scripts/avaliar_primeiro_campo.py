"""Compara a primeira posição positiva, usando as mesmas propostas em cada campo."""
import argparse
import json
from collections import Counter, defaultdict
from math import comb
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from prioriza.external import reference, sample_id
from prioriza.review import sector
from scripts.avaliar_efetividade import proposed_scores

DATA = Path('artigo/dados')
CACHE = DATA / 'prioridade-campos.jsonl'
METHODS = ['aleatoria', 'detector', 'cascata']


def export(path, mapping_path=None):
    mapping = json.loads(mapping_path.read_text())['query'] if mapping_path else {}
    output = []
    for line in path.read_text().splitlines():
        row = json.loads(line)
        field = row['field'] if 'field' in row else mapping[row['file']]
        cells = row['original']
        counts = Counter(sector(x / 1024, y / 1024) for x, y, *_ in cells)
        density = [[*key, count] for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]
        output.append(dict(field=field, count=len(cells), detector=density,
                           cascata=proposed_scores(cells, 3)))
    CACHE.write_text('\n'.join(json.dumps(r, separators=(',', ':')) for r in output)+'\n')


def load_groups():
    with ZipFile('local/riva-completa.zip') as archive:
        refs = json.loads(archive.read('annotations/annotations.json'))
    rows = [json.loads(line) for line in CACHE.read_text().splitlines()]
    if len(rows) != len(refs) or {r['field'] for r in rows} != refs.keys():
        raise ValueError('Campos duplicados ou ausentes.')
    groups = defaultdict(list)
    for row in rows:
        row['targets'] = reference(refs[row['field']])['consensus']
        groups[sample_id(row['field'])].append(row)
    return groups


def ordered(fields, method):
    if method == 'detector':
        return sorted(fields, key=lambda r: (-r['count'], r['field']))
    return sorted(fields, key=lambda r: (-next((s[2] for s in r[method]), 0), r['field']))


def analyze(groups):
    ranks = defaultdict(list)
    curves = defaultdict(list)
    by_group = []
    localized = defaultdict(int)
    maximum = max(map(len, groups.values()))
    for group, fields in sorted(groups.items()):
        n = len(fields)
        m = sum(bool(row['targets']) for row in fields)
        if not m:
            continue
        record = dict(group=group, fields=n, positives=m)
        ranks['aleatoria'].append((n+1)/(m+1))
        curves['aleatoria'].append([1-comb(n-m,min(k,n))/comb(n,min(k,n)) for k in range(1, maximum+1)])
        for method in METHODS[1:]:
            queue = ordered(fields, method)
            rank = next(i for i, row in enumerate(queue, 1) if row['targets'])
            first = queue[rank-1]
            located = any(s[:2] in first['targets'] for s in first[method][:1])
            localized[method] += int(located)
            ranks[method].append(rank)
            curves[method].append([int(rank <= k) for k in range(1, maximum+1)])
            record[method] = rank
        by_group.append(record)
    cascade = np.array(ranks['cascata'])
    rng = np.random.default_rng(431)
    ix = rng.integers(len(cascade), size=(10000, len(cascade)))
    contrasts = {}
    for name in METHODS[:2]:
        dif = np.array(ranks[name]) - cascade
        contrasts[name] = dict(mean=float(dif.mean()), ci=np.quantile(dif[ix].mean(axis=1), [.025,.975]).tolist())
    diff = np.array(ranks['detector']) - cascade
    # Exact paired sign-flip distribution of the sum of integer differences.
    ways = {0: 1}
    for d in abs(diff[diff != 0]).tolist():
        updated = defaultdict(int)
        for total, count in ways.items():
            updated[total+d] += count
            updated[total-d] += count
        ways = updated
    random_sum = np.ones(1)
    for row in by_group:
        n, m = row['fields'], row['positives']
        probabilities = [comb(n-k, m-1)/comb(n, m) for k in range(1, n-m+2)]
        random_sum = np.convolve(random_sum, [0] + probabilities)
    contrasts['aleatoria']['p_lower'] = float(random_sum[:int(cascade.sum())+1].sum())
    contrasts['detector']['p_perm'] = sum(c for s,c in ways.items() if abs(s)>=abs(diff.sum()))/sum(ways.values())
    return dict(groups=len(groups), positive=len(by_group), rank={m:float(np.mean(v)) for m,v in ranks.items()},
                coverage={m:np.mean(v, axis=0).tolist() for m,v in curves.items()},
                localized=dict(localized), contrasts=contrasts, paired=by_group)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path, help='JSONL de propostas e escores celulares')
    parser.add_argument('--mapping', type=Path, help='Correspondência para arquivos com nomes temporários')
    args = parser.parse_args()
    if args.export:
        export(args.export, args.mapping)
    result = analyze(load_groups())
    (DATA/'prioridade-resultados.json').write_text(json.dumps(result, indent=2)+'\n')
    print(result['rank'], result['localized'], result['contrasts'])
    for name, curve in result['coverage'].items():
        print(name, curve[:5])

