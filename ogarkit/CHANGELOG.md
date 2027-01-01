# 0.7.13

- Dokumentator: wbudowana instrukcja PDF pomiaru TDS i oceny membrany RO, z polską czcionką, automatycznie dostępna przy czynności pomiaru TDS w Serwisowniku, również w istniejących szablonach.
- Udostępnianie dokumentów standardowych Serwisownikowi i przypisywanie ich do dowolnych czynności; dokumenty prywatne i anonimizowane nie są udostępniane. Odłączenie lub wyłączenie udostępniania nie usuwa dokumentu.

# 0.7.12

- Serwisownik: szablon odwróconej osmozy z wyborem liczby filtrów wstępnych i liniowych (0–12 każdego rodzaju), opcjonalnym zbiornikiem oraz datą ostatniego serwisu.
- Dodawanie nowego urządzenia lub uzupełnianie czynności istniejącej osmozy bez nadpisywania interwałów, historii i części. Każdy filtr ma osobną czynność; dodatkowo przeglądy, pomiary TDS i ocena membrany.

# 0.7.11

- Rzeczownik: zastąpiono systemową listę podpowiedzi tagów własną, przewijaną listą z nieprzezroczystym tłem, wyszukiwaniem oraz wyborem i odznaczaniem tagów. Działa w jasnym i ciemnym motywie podczas tworzenia i edycji przedmiotów.

# 0.7.10

- Rzeczownik: automatyczne uruchamianie aparatu przy skanowaniu QR oraz dodawaniu ze zdjęcia AI, z ręcznym uruchomieniem lub wyborem zdjęcia w razie braku dostępu.
- Preferowana metoda dodawania jako dodatkowy skrót nad dotychczasowym menu. Ostatnia lokalizacja oraz przycisk „Dodaj kolejny” z zachowaniem metody i lokalizacji.
- Rozpoznawanie AI podpowiada podobne istniejące przedmioty (także ze stanem zerowym); użytkownik decyduje, czy dodać zapas, czy utworzyć nowy przedmiot.
- Wybór ikony lokalizacji z rozszerzonej siatki oraz ikon lub miniaturek w widoku listy.
- Przywracanie wyszukiwania, filtrów i przewinięcia po powrocie z karty. Duplikowanie danych przedmiotu bez zapasu i zdjęć.

# 0.7.9

- Rzeczownik: Więcej → Wygląd pozwala wybrać pasek nawigacji u góry, na dole lub w obu miejscach.
- Ustawienie jest zapamiętywane lokalnie w przeglądarce; domyślnie pozostaje pasek u góry. Dolne menu otwiera się w górę i uwzględnia bezpieczny obszar ekranu oraz przyciski operacji zbiorczych.

# 0.7.8

- Rzeczownik: nowa mobilna nawigacja u góry (Szukaj, Lokalizacje, Dodaj, Więcej), z lokalnymi ikonami i rozwijanymi menu.
- Zwarta lista przedmiotów i lokalizacji, wyszukiwanie tekstowe, filtry kategorii, lokalizacji i stanu oraz skrót do skanowania QR.
- Bezpośrednie zaznaczanie przedmiotów na liście i przekazywanie wyboru do operacji zbiorczych.
- Uporządkowane karty przedmiotów i lokalizacji; operacje zarządzania oraz zdjęcia miejsca dostępne z kontekstu. Zachowano wszystkie dotychczasowe dane i funkcje.

# 0.7.7

- Rzeczownik: zdjęcie dokładnego miejsca przedmiotu dla każdej lokalizacji, z ręcznie rysowaną czerwoną ramką.
- Pełny kadr i proporcje zdjęcia pozostają zachowane; ramka jest zapisana oddzielnie i może być zmieniana bez ponownego przesyłania zdjęcia.
- Zdjęcie pozostaje przypisane do swojego miejsca także po przeniesieniu lub rozchodzie zapasu.

# 0.7.6
- Rzeczownik: jedno zdjęcie zawartości dla każdej lokalizacji, opis, tagi i data zdjęcia; opcjonalny opis z AI do ręcznego zatwierdzenia, bez dodawania przedmiotów.
- Wyszukiwanie tekstowe, głosowe i ze zdjęcia uwzględnia opisy lokalizacji jako osobną grupę wyników. Podgląd zdjęcia po zeskanowaniu QR.
- Miniatury przedmiotów zachowują cały kadr (object-fit: contain); powiększenie zdjęcia z karty przedmiotu i lokalizacji.

# 0.7.5
- Rzeczownik: zbiorcze przenoszenie pełnych lub częściowych stanów (transakcja SQLite), zbiorcza zmiana kategorii, tagów i udostępnienia Serwisownikowi; przenoszenie całych lokalizacji ze stałym QR.
- Rzeczownik: zbiorcze rozpoznawanie zdjęć AI, grupy przedmiotów i korekta ramek, lokalne wycinanie reprezentatywnego zdjęcia, rozdzielanie/łączenie grup, lokalne sugestie duplikatów, zapis sesji roboczej i wspólne zatwierdzenie partii.
- Zdjęcie zbiorcze pozostaje lokalnie w danych sesji (JPEG z poprawioną orientacją). Brak migracji istniejących danych.

# 0.7.4.16
- Dokumentator: lokalna diagnostyka Web Share API, bezpiecznego kontekstu i polityki ramki w oknie udostępniania.

# 0.7.4.15
- Mrozownik: powiadomienia o terminach otwierają listę produktów z filtrem Do zużycia.

# 0.7.4.14
- Mrozownik: równorzędne przyciski Anuluj i Zapisz w formularzu produktu.
- Nawigacja z formularza bez zmian nie wymaga potwierdzenia; niezapisane zmiany wymagają potwierdzenia odrzucenia.

# 0.7.4.13
- Mrozownik: lokalna nawigacja zakładek bez przeładowania strony, również po zapisie ustawień.
- Lista kontaktronów pobierana asynchronicznie po otwarciu konfiguracji drzwi.

# 0.7.4.12
- Powiadomienia Mrozownika TAK/NIE, tag per zamrażarka, obsługa zdarzeń HA i test akcji. Przekierowanie przez panel Ingress.

# 0.7.4.11
- Kompaktowy powrót do OgarKit, akcje edycji dokumentów, udostępnianie plików z fallbackiem pobrania, opcjonalne monitorowanie drzwi zamrażarki.

# 0.7.4.10
- Obrót zdjęcia przed zapisem, obrót zapisanych zdjęć i stron PDF, zachowanie poprzedniego pliku przy pierwszym obrocie i ponowne OCR. Jawna orientacja EXIF przy skanowaniu.

# 0.7.4.9
- Kompaktowe filtry, sortowanie według daty, nazwy lub dodania, zakres dat z ręcznym wpisem i kalendarzem, czyszczenie filtrów.

# 0.7.4.8
- Automatyczne nazwy dokumentów z trwałym licznikiem, AI może zastąpić wyłącznie nazwę automatyczną lub pustą. Podgląd: niezależny zoom obrazu, stały przycisk zamknięcia, dopasowanie i ukrycie strzałek dla jednej strony.

# 0.7.4.7
- Wybór osoby z listy dla wszystkich dokumentów, lokalne rozpoznawanie oznaczonych danych osobowych niezależnie od kategorii, monochromatyczne ikony PDF i zdjęć, lokalne miniatury i podgląd stron z powiększeniem.

# 0.7.4.6
- Wielostronicowe skanowanie do PDF, lokalne pole osoby badanej, filtr osób, kategoria badań lekarskich z domyślną anonimizacją.

# 0.7.4.5
- Trzy tryby prywatności, lokalne heurystyczne maskowanie OCR, obowiązkowy podgląd i ręczne zatwierdzenie tekstu przed AI. Oryginał bez zmian.

# 0.7.4.3
- Dokumentator: monochromatyczna ikona kłódki SVG dopasowana do motywu.

# 0.7.4.2
- Dokumentator: przycisk AI ze zdjęcia bezpośrednio pod przełącznikiem prywatności, przed metadanymi.

# 0.7.4.1
- Przełącznik prywatności bezpośrednio pod wyborem pliku; w edycji przed metadanymi; natychmiastowe ukrywanie AI.

# 0.7.4
- Dokumentator: AI ze zdjęcia przed zapisem lub z OCR po zapisie; prywatność per dokument, kontrola serwerowa, uzupełnianie pustych pól do zatwierdzenia.

# 0.7.3.2
- Dokumentator: rozwijana lista istniejących tagów w formularzu dodawania i edycji; wielokrotny wybór bez duplikatów.

# 0.7.3.1
- Dokumentator: zwijane karty, automatyczny status OCR co 3 sekundy, dokładniejsze komunikaty błędów.

# 0.7.3
- Dokumentator: lokalny OCR pol+eng, ekstrakcja PDF, kolejka w tle, wyszukiwanie treści, podgląd tekstu i ponawianie OCR. Limit 50 stron i 500 tys. znaków.

# 0.7.2.2
- Dokumentator: lista wyboru kategorii, dodawanie w formularzu, zakładka zarządzania kategoriami, zmiana nazwy wraz z dokumentami, blokada usuwania zajętych kategorii.

# 0.7.2.1
- Rzeczownik: jawne zamykanie paneli wyszukiwania AI i powrót do pola tekstowego.

# 0.7.2
- Rzeczownik: kompaktowa wyszukiwarka z ikonami mikrofonu i obiektywu, rozwijane panele AI, niższe filtry stanów bezpośrednio nad listą, uproszczony przycisk dodawania.

# 0.7.1
- Wspólny kreator dodawania we wszystkich modułach; Rzeczownik: ręcznie lub AI (głos/zdjęcie), weryfikacja przed zapisem. Pozostałe moduły: bezpośredni formularz ręczny.

# 0.7.0
- Dokumentator: lokalne archiwum PDF i zdjęć, metadane, kategorie, tagi, wyszukiwanie, edycja i pobieranie.
- Moduł włączany w ustawieniach OgarKit. Bez OCR i AI na tym etapie.

# 0.6.1
- Rzeczownik: dyktowanie i tekstowe polecenia AI, dodawanie z potwierdzeniem, wyszukiwanie i sugestie podobnych przedmiotów.
- Poprawione prompty i tagi; instrukcja w osobnym pliku.
- Poprawka odpowiedzi tworzenia części z Serwisownika.

# 0.6.0
- Centralny silnik Gemini, ustawienia, limity, statystyki i test połączenia.
- Rzeczownik korzysta ze wspólnego silnika; zachowano wcześniejsze statystyki.

# 0.5.3
- Rzeczownik: trzy tryby filtra zapasów (Wszystkie, Na stanie, Stan zerowy).

# 0.5.2
- Rzeczownik: opcjonalny filtr przedmiotów ze stanem większym od zera, współpracujący z wyszukiwarką.

# 0.5.1
- Lista udostępnionych części w Serwisowniku i automatyczne wyszukiwanie przy otwarciu czynności.

# 0.5.0
- Bezpośrednia integracja Rzeczownika i Serwisownika, wspólna transakcja rozchodu i zapisu serwisu.
- Mrozownik: poprawiona nazwa.

# 0.4.0
- Mroźownik: produkty, zdjęcia, terminy, historia, widok zamrażarek, powiadomienia i czujniki HA.
- Tabele frz_ we wspólnej bazie, bez migracji. Czujniki sensor.ogarkit_mrozownik_* nie kolidują ze starym dodatkiem.

# 0.3.1
- Poprawiono wszystkie odwołania task.* i product.* w SQL Serwisownika po zmianie nazw tabel.

# 0.3.0
- Serwisownik: urządzenia, czynności, liczniki, historia, zadania, magazyn i powiadomienia.
- Tabele svc_ we wspólnej bazie, bez importu danych.
- Integracja z Rzeczownikiem odłożona do 0.5.0.

# 0.2.0
- Rzeczownik: przeniesienie funkcji inwentarza, lokalizacji, zdjęć, QR, historii i dotychczasowego AI.
- Wspólna baza ogarkit.db; bez importu starych danych.
- Integracja wewnętrzna z Serwisownikiem w późniejszym etapie.

# 0.1.0
- Ekran startowy, nawigacja, rejestr modułów, trwałe ustawienia SQLite.
- Cztery moduły jako szkielety, Dokumentator domyślnie wyłączony.
- Brak migracji i ingerencji w dotychczasowe dodatki.
