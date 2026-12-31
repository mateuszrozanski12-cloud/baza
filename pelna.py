#!/usr/bin/env python3
"""Pełna baza Rozanfit: wszystkie produkty wszystkich krajów, pocięte na małe pliki (Open Food Facts, licencja ODbL).

Telefon ma u siebie tylko najpopularniejsze produkty (repo rozkfit, baza.py), a stąd dociąga jeden mały kawałek:
  k/<numer>.json          skan: 5000 plików, numer = 4 cyfry kodu przed ostatnią, podzielone przez 2
  s/<kraj>/<numer>.json   szukanie: {"p": {początek słowa: {"m": 0/1, "p": [produkty]}}}, numer = fnv(początek) % n
  meta.json               data i liczba plików
Produkt: [nazwa, kcal, białko, tłuszcz, węgle, porcja_g, nutri, kod, [błonnik, cukry, sód]?], tak samo jak w baza.py.
Użycie: python3 pelna.py plik.csv.gz folder [folder z baza.py]
"""
import collections, datetime, heapq, json, os, re, sys
sys.path.insert(0, sys.argv[3] if len(sys.argv) > 3 else 'rozkfit/narzedzia')
import baza

KODY = 5000
POMIN = 80000   # tyle najpopularniejszych telefon ma już u siebie
NAJ = 1500      # najwięcej produktów pod jednym początkiem słowa
LIMIT = 900e6   # GitHub Pages przyjmuje do 1 GB

# To samo co norm() w lib/products.dart. Zmiana tu wymaga zmiany tam.
Z = 'ţąćęłńóśźżäöüéè’áàâãåæçčďđêëěíìîïñňôõøőòœřšťúùûůűýÿžğışșțăāēīūģķļņßþĺľŕėųį'
NA = "tacelnoszzaouee'aaaaaaccddeeeiiiinnoooooorstuuuuuyyzgisstaaeiugklnstllreui"
LAT = dict(zip('абвгґѓдђеёѐєэжзѕиіїйѝыјкќлмнопрстћуўфхцчшщъюя', 'a b v g g g d d e e e e e z z z i i i i i i j k k l m n o p r s t c u u f h c c s s a ju ja'.split()))
LAT |= {'љ': 'lj', 'њ': 'nj', 'џ': 'dz', 'ь': ''}
LAT |= dict(zip('αάβγδεέζηήθιίϊΐκλμνξοόπρσςτυύϋΰφχψωώ', 'a a v g d e e z i i th i i i i k l m n x o o p r s s t y y y y f x ps o o'.split()))
LAT |= dict(zip('աբգդեզէըթժիլխծկհձղճմյնշոչպջռսվտրցւփքօֆև', 'a b g d e z e y t zh i l kh ts k h dz gh ch m y n sh o ch p j r s v t r ts v p k o f ev'.split()))
ZAMIEN = str.maketrans({**LAT, **dict(zip(Z, NA)), 'ß': 'ss', 'œ': 'oe'})


def norm(s):
    return s.lower().replace('ու', 'u').translate(ZAMIEN)


def slowa(s):
    return [w for w in re.split(r'[\W_]+', norm(s)) if len(w) > 1]


def fnv(s):
    h = 2166136261
    for c in s.encode('utf-8'):
        h = (h ^ c) * 16777619 & 0xffffffff
    return h


def plik_kodu(code):
    return int(code[-5:-1]) // 2


def main():
    src, out = sys.argv[1], sys.argv[2]
    ai = {}
    try:
        ai = json.load(open(os.path.join(os.path.dirname(os.path.abspath(baza.__file__)), 'uzupelnione.json'), encoding='utf-8'))
    except OSError:
        pass
    teksty, nazwy, kcal = [], [], []            # jeden wpis na produkt
    kraj = {k: [] for k in baza.K}              # (miejsce w rankingu, numer produktu)
    wk = [[] for _ in range(KODY)]
    J = json.JSONEncoder(ensure_ascii=False, separators=(',', ':')).encode
    byly, swiat = set(), 0
    for i, g in enumerate(baza.rows(src)):
        if i % 500000 == 0:
            print(i, len(teksty), flush=True)
        code = g('code')
        if not re.fullmatch(r'\d{8,14}', code) or code in byly:
            continue
        ks = {baza.TAG[t] for t in g('countries_tags').split(',') if t in baza.TAG}
        kk = baza.kod_kraju(code)
        dop = kk if kk and kk not in ks else None
        if dop:
            ks.add(dop)
        v, err = baza.values(g)
        if not v and err == 'brak wartości' and code in ai:
            v = tuple(ai[code])
        name = baza.clean(g('product_name') or g('generic_name'), g('brands')) if v else None
        if not name:
            continue
        if ks and not (ks := [k for k in ks if baza.name_for(name, k)]):
            continue
        swiat += not ks   # produkt spoza naszych krajów: znajdzie go tylko skaner
        byly.add(code)
        ns = g('nutriscore_grade').lower()
        portion = baza.num(g('serving_quantity'))
        portion = baza.r1(portion) if portion and 1 <= portion <= 1500 else 0
        nr = len(teksty)
        teksty.append(J([name, *v, portion, ns if ns in ('a', 'b', 'c', 'd', 'e') else '', code, *baza.etykieta(g)]))
        nazwy.append(name)
        kcal.append(v[0])
        wk[plik_kodu(code)].append(nr)
        scans, full = baza.num(g('unique_scans_n')) or 0, baza.num(g('completeness')) or 0
        n = g('countries_tags').count(',') + 1
        for k in ks:
            kraj[k].append(((scans + 0.5) * baza.local(k, code, name, n) * (0.3 if k == dop else 1) + full * 1e-6, nr))
    del byly
    razem = 0

    def zapisz(p, t):
        nonlocal razem
        b = t.encode('utf-8')
        razem += len(b)
        with open(f'{out}/{p}', 'wb') as f:
            f.write(b)
    os.makedirs(f'{out}/k', exist_ok=True)
    for i, l in enumerate(wk):
        zapisz(f'k/{i}.json', '{"p":[' + ','.join(teksty[n] for n in l) + ']}')
    print('Skan:', len(teksty), 'produktów,', round(razem / 1e6), 'MB', flush=True)
    dzis = datetime.date.today().isoformat()
    meta = {'v': dzis, 'src': 'Open Food Facts, ODbL', 'kody': KODY, 's': {}}
    rap = [f'# Pełna baza Rozanfit ({dzis})', '', 'Dane: [Open Food Facts](https://world.openfoodfacts.org), licencja [ODbL](https://opendatacommons.org/licenses/odbl/1-0/).', '',
           f'Produktów, które znajdzie skaner: **{len(teksty)}**, w tym spoza naszych krajów (np. z USA): {swiat}', '', '| Kraj | Wszystkie produkty | Szukanie po nazwie |', '|---|---|---|']
    for k, l in kraj.items():
        ile = len(l)
        if ile <= baza.MAX:   # cały kraj mieści się w telefonie
            rap.append(f'| {k.upper()} | {ile} | w telefonie |')
            kraj[k] = None
            continue
        l.sort(reverse=True)
        seen, wg, n_szuk = set(), collections.defaultdict(list), 0
        for m, (_, nr) in enumerate(l):
            w = slowa(nazwy[nr])
            kl = (' '.join(w), round(kcal[nr] / 15))
            if kl in seen:
                continue
            seen.add(kl)
            if m < POMIN:
                continue
            n_szuk += 1
            for p in {x[:4] for x in w} | {x[:6] for x in w if len(x) > 4}:
                wg[p].append(nr)
        kraj[k] = None
        # Dłuższy początek zapisujemy tylko wtedy, gdy krótszy się nie zmieścił.
        klucze = [p for p in wg if len(p) <= 4 or len(wg[p[:4]]) > NAJ]
        ile_pl = min(4000, max(300, sum(min(NAJ, len(wg[p])) for p in klucze) // 700))
        pl = collections.defaultdict(list)
        for p in klucze:
            pl[fnv(p) % ile_pl].append(p)
        os.makedirs(f'{out}/s/{k}', exist_ok=True)
        przed = razem
        for i in range(ile_pl):
            zapisz(f's/{k}/{i}.json', '{"p":{' + ','.join(f'{J(p)}:{{"m":{int(len(wg[p]) > NAJ)},"p":[' + ','.join(teksty[n] for n in wg[p][:NAJ]) + ']}' for p in pl[i]) + '}}')
        meta['s'][k] = ile_pl
        rap.append(f'| {k.upper()} | {ile} | {n_szuk} ponad to, co w telefonie |')
        print(k, ile, n_szuk, ile_pl, 'plików,', round((razem - przed) / 1e6), 'MB', flush=True)
    zapisz('meta.json', json.dumps(meta))
    zapisz('RAPORT.md', '\n'.join(rap + ['', f'Rozmiar: {razem / 1e6:.0f} MB.', '']))
    print('\n'.join(rap), f'\n\nRozmiar: {razem / 1e6:.0f} MB')
    if razem > LIMIT:
        sys.exit('Za duże na GitHub Pages. Zmniejsz NAJ.')
    if len(teksty) < 500000 and '--test' not in sys.argv:
        sys.exit('Za mało produktów – coś poszło nie tak, nie publikuję.')


if __name__ == '__main__':
    main()
