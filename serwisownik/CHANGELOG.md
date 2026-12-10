## 1.13.0
- Opcjonalny rozchód GTJ przy zapisie serwisu.
## 1.12.0
- Dodawanie i przypisywanie części bezpośrednio do GTJ.

## 1.11.0
- Opcjonalna integracja GTJ: test połączenia, wyszukiwanie udostępnionych części, przypisanie do czynności, stany i lokalizacje na żywo.
- Stary magazyn i jego dane pozostają nietknięte jako archiwum do przyszłej migracji; brak automatycznego rozchodu GTJ.
- Istniejące przyciski nawigacyjne i bursztynowy motyw zachowane.

## 1.10.2
- Match service add button to outlined task add button.

## 1.10.1
- Refine expanded device layout to match approved mockup: icon actions, formatted counter, compact service add, filled cards and divider-separated tasks.

## 1.10.0
- Amber add buttons, collapsible filters and service cards, compact device details and counter.
- Persistent device sorting: urgency, name, category, open tasks.
- No database or form endpoint changes.

## 1.9.2
- Rebuild container on Python slim, explicit working directory and init disabled.
- Explicit Ingress base URL, HTTP 303 after form submissions, disable automatic default-route redirects and log POST status.
- Preserve database and notification worker.

# 1.9.1
- Naprawiono błąd HTTP 500 przy pustej bazie urządzeń: inicjalizacja ustawień i listy zakupów poza pętlą urządzeń.

# Historia zmian

## 1.9.0
- Zakładki, magazyn, lista zakupów, powiadomienia HA.
## 1.8.0
- Produkty, stany magazynowe i materiały przypisane do czynności.
## 1.6.0–1.7.0
- Lista zadań do wykonania.
## 1.2.0–1.5.0
- Zarządzanie kategoriami.
## 1.0.0–1.1.0
- Urządzenia, czynności, interwały i historia serwisu.

Wariant publiczny: neutralna domyślna usługa powiadomień; ustaw właściwą usługę w aplikacji.
