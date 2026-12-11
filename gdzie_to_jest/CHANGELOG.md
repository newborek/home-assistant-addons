## 1.6.1
- Fix text search visibility despite article display CSS; scope searches, normalize Polish characters and show result count.

## 1.6.0
- Atomiczny, idempotentny rozchód części przez API, bez zapasów wypożyczonych.
## 1.5.0
- API tworzenia części i katalogu lokalizacji. Osobne opcje uprawnień zapisu.

# Gdzie to jest? — historia rozwoju

Domowy inwentarz jako dodatek Home Assistant. Daty: 10.12.2026. Obie wersje są testowe; poniższy zakres opisuje wydania i ustalenia projektowe, nie potwierdzenie wszystkich testów funkcjonalnych.

## 1.4.1 — 2026-12-10

- Checkbox udostępnienia w Serwisowniku w formularzu dodawania i edycji.
- API zwraca wyłącznie udostępnione przedmioty; istniejące i nowe pozycje domyślnie nieudostępnione.
- Odznaczenie nie usuwa przedmiotu ani jego identyfikatora; ponowne udostępnienie zachowuje identyfikator.

## 1.4.0 — 2026-12-10

- Opcjonalne lokalne API v1 tylko do odczytu, Bearer token minimum 32 znaki.
- Stabilne identyfikatory przedmiotów, również dla istniejących danych; stany zerowe i rozróżnienie wypożyczeń.
- Endpointy health, items, items/<id>; wyszukiwanie i paginacja.
- Bez publikowania dodatkowego portu hosta. Integracja wymaga testu komunikacji między dodatkami.

## 1.3.0 — 2026-12-10

- Wyszukiwanie ze zdjęcia, lokalne punktowe dopasowanie nazwy, tagów, producenta/modelu, kategorii i notatek. Wyniki z lokalizacjami i ilościami.
- Poprawiony nagłówek przedmiotu, pełna szerokość kart lokalizacji, zielone ramki, kompaktowa nawigacja.
- Liczniki zdjęć obejmują również wyszukiwanie. Bez zmian danych przedmiotów.

## 1.2.1 — 2026-12-10

- Naprawa błędu składni JavaScript po renderowaniu szablonu Python (znak nowej linii).
- Czytelny stan nieaktywnego przycisku i komunikat błędu HTTP.
- Rozpoznawanie po świadomym kliknięciu bez dodatkowego dialogu, który może być blokowany przez Ingress.

## 1.2.0 — 2026-12-10

- Opcjonalne rozpoznawanie zdjęć Gemini, kompresja 1280 px, edytowalne sugestie, bez automatycznego zapisu.
- Konfiguracja HA: klucz, model, limit; zakładka AI z testem i licznikami lokalnymi.
- Trzy próby przy HTTP 503; istniejąca baza zachowana, nowa tabela liczników.
- Producent i model w notatkach. Wymaga testów na HA.

## 1.1.0 — 2026-12-10

- Rozbudowa kategorii i tagów, dodawanie danych słownikowych w formularzu.
- Etykiety QR, pula wolnych identyfikatorów, przypisywanie do lokalizacji i arkusze PDF A4.
- Widok zawartości lokalizacji wraz z podlokalizacjami.
- Rejestrowanie wypożyczeń i dat.
- Ujednolicenie wyglądu dodatków; zielony akcent GTJ.
- Rozszerzenie istniejącej bazy danych.

Do weryfikacji: skanowanie aparatem przez HA Ingress/HTTPS, migracja danych, zarządzanie kategoriami i tagami, wydruk i przypisanie QR. Szybki zwrot oraz ciągłe dodawanie wymagają dopracowania. Brak integracji z Serwisownikiem.

## 1.0.0 — 2026-12-10

- Pierwsze wydanie testowe: Python, Flask, SQLite, HA Ingress.
- Przedmioty, zdjęcia, wyszukiwanie, ilości i jednostki.
- Hierarchiczne lokalizacje, ikony, wiele lokalizacji jednego przedmiotu.
- Przenoszenie przedmiotów lub części ilości oraz całych lokalizacji.
- Dodawanie istniejącego przedmiotu z widoku lokalizacji, historia operacji.
- Lokalizacje początkowe: Dom, Garaż, Strych, Kotłownia, Pożyczone.
- Zgłoszenie z testów: brak wygodnego dodawania kategorii.

## Planowane — niewydane

- Dopracowanie QR: wolny kod otwiera tworzenie lub przypisanie lokalizacji; kod przypisany otwiera jej zawartość; ręczny identyfikator jako alternatywa dla aparatu.
- Tagi: podpowiedzi, tworzenie bez opuszczania formularza, deduplikacja bez względu na wielkość liter, filtrowanie i globalna edycja.
- Wypożyczenia: data dla osoby i ilości, poprzednia lokalizacja, opcjonalny termin zwrotu, szybki zwrot i historia.
- Tryb ciągłego dodawania i przenoszenie z użyciem dwóch QR.
- Integracja z Serwisownikiem przez API: GTJ jako źródło stanów i lokalizacji, checkbox udostępnienia materiału, rozliczanie zużycia po potwierdzeniu, zachowanie pozycji z zerowym stanem, obsługa niedostępności API. Bez migracji dotychczasowych materiałów Serwisownika na życzenie użytkownika.

Zasada UX: tworzenie lokalizacji, kategorii, tagów i jednostek bez opuszczania bieżącego formularza i utraty danych.
