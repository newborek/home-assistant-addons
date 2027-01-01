"""Reusable reverse-osmosis service schedule. No history is fabricated."""

import datetime

MAX_FILTERS = 12

def migrate(c):
    if 'ro_template_key' not in [r[1] for r in c.execute('PRAGMA table_info(svc_task)')]:
        c.execute('ALTER TABLE svc_task ADD COLUMN ro_template_key TEXT')
    c.execute('CREATE UNIQUE INDEX IF NOT EXISTS svc_ro_template_key ON svc_task(device,ro_template_key) WHERE ro_template_key IS NOT NULL')


def read_options(form, today):
    try:
        pre = int(form.get('pre_filters', ''))
        inline = int(form.get('inline_filters', ''))
        if not (0 <= pre <= MAX_FILTERS and 0 <= inline <= MAX_FILTERS):
            raise ValueError()
        last = form.get('last', '').strip()
        if last:
            last = datetime.date.fromisoformat(last)
            if last > today:
                raise ValueError()
            last = last.isoformat()
        return pre, inline, form.get('tank') == '1', last or None
    except (ValueError, TypeError):
        raise ValueError('Podaj liczbę filtrów od 0 do 12 oraz poprawną datę ostatniego serwisu (nie późniejszą niż dziś).')


def schedule(pre, inline, tank):
    for i in range(1, pre + 1):
        yield (f'pre:{i}', f'Wymiana filtra wstępnego nr {i}', 6, 'Uzupełnij typ wkładu i numer części. Wymieniaj według instrukcji producenta i jakości wody.')
    for i in range(1, inline + 1):
        yield (f'inline:{i}', f'Wymiana filtra liniowego nr {i}', 12, 'Uzupełnij typ wkładu (np. węgiel, mineralizator) i numer części. Dopasuj interwał do producenta.')
    yield ('leak', 'Kontrola szczelności instalacji RO', 3, 'Sprawdź połączenia, obudowy, przewody i ewentualne wycieki.')
    yield ('tds', 'Pomiar TDS i skuteczności membrany RO', 3, 'Zapisz TDS przed RO i za membraną, przed mineralizatorem (ppm). Skuteczność = (1 − TDS za membraną / TDS przed RO) × 100%, przy TDS wejściowym > 0. TDS nie potwierdza bezpieczeństwa mikrobiologicznego.')
    yield ('output', 'Kontrola wydajności membrany RO', 6, 'Zapisz wydajność w l/h oraz warunki pomiaru (temperatura i ciśnienie).')
    yield ('pressure', 'Kontrola ciśnienia zasilania RO', 6, 'Zapisz ciśnienie w barach; porównaj z instrukcją urządzenia.')
    if tank:
        yield ('tank_pressure', 'Kontrola ciśnienia pustego zbiornika RO', 6, 'Sprawdź zgodnie z instrukcją producenta; zapisz ciśnienie w barach.')
    yield ('sanitize', 'Dezynfekcja układu RO', 12, 'Dezynfekuj i przepłucz układ według instrukcji producenta; uwzględnij zbiornik, jeśli występuje.')
    yield ('valves', 'Kontrola odcięcia i ogranicznika przepływu RO', 12, 'Jeśli występują, sprawdź zawór ASO, odcięcie dopływu i przepływ odrzutu.')
    yield ('membrane', 'Ocena konieczności wymiany membrany RO', 24, 'Oceń wydajność i redukcję TDS; wymień w razie potrzeby według zaleceń producenta. Interwał 24 miesięcy to termin oceny, nie obowiązkowej wymiany.')


def apply_template(c, device, pre, inline, tank, last):
    """Add missing tasks only; preserve edits, materials, dates and history."""
    rows = c.execute('SELECT id,name,ro_template_key FROM svc_task WHERE device=?', (device,)).fetchall()
    keys = {r[2] for r in rows if r[2]}
    by_name = {}
    for task_id, name, key in rows:
        if not key:
            by_name.setdefault(name.strip().casefold(), task_id)
    for key, name, months, notes in schedule(pre, inline, tank):
        if key in keys:
            continue
        existing = by_name.get(name.casefold())
        if existing is not None:
            c.execute('UPDATE svc_task SET ro_template_key=? WHERE id=?', (key, existing))
        else:
            c.execute('INSERT INTO svc_task(device,name,months,days,usage,last,notes,ro_template_key) VALUES (?,?,?,0,0,?,?,?)',
                      (device, name, months, last, notes, key))


def current_options(tasks):
    keys = [t['ro_template_key'] for t, _ in tasks if t['ro_template_key']]
    if not keys:
        return 3, 2, True
    pre = max((int(k.split(':')[1]) for k in keys if k.startswith('pre:')), default=0)
    inline = max((int(k.split(':')[1]) for k in keys if k.startswith('inline:')), default=0)
    return pre, inline, 'tank_pressure' in keys
