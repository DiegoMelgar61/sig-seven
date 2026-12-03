"""Propone el primer lote de fotos de referencia a partir del inventario de Commons.

Uso: python docs/research/scripts/select_commons_batch.py ENTRADA.csv SALIDA.csv [N]

Es una propuesta para la revisión humana, no una aprobación. Criterios (deterministas):
1. Solo filas REGISTRAR, lado mayor >= 1600 px y sin pistas de revisión
   (posible interior, restricciones o autor dudoso).
2. Diversidad: reparto por turnos entre cargadores (orden alfabético) y, dentro de cada
   cargador, por fecha de captura y pageid; así ningún autor domina el lote.
3. Hasta N fotos por lugar (10 por defecto).
"""
import csv
import sys
from collections import defaultdict
from itertools import zip_longest


def eligible(row):
    return (row['accion'] == 'REGISTRAR' and not row['pistas_revision']
            and max(int(row['ancho_px']), int(row['alto_px'])) >= 1600)


def select(rows, limit):
    by_uploader = defaultdict(list)
    for row in sorted(rows, key=lambda r: (r['fecha_captura'] or '9999', int(r['pageid']))):
        by_uploader[row['cargador']].append(row)
    turns = zip_longest(*(by_uploader[name] for name in sorted(by_uploader)))
    return [row for turn in turns for row in turn if row][:limit]


def main(source, target, limit=10):
    with open(source, encoding='utf-8') as handle:
        rows = list(csv.DictReader(handle))
    places = defaultdict(list)
    for row in rows:
        places[row['qid']].append(row)
    chosen = [row for qid in places for row in select([r for r in places[qid] if eligible(r)], limit)]
    with open(target, 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, rows[0].keys())
        writer.writeheader()
        writer.writerows(chosen)
    print(f'{len(chosen)} fotos propuestas en {target}')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 10)
