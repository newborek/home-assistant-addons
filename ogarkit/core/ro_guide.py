"""Built-in, Polish-language maintenance guide for a domestic RO system."""
import io
from xml.sax.saxutils import escape

TITLE = 'Odwrócona osmoza - pomiar TDS i ocena membrany'
DOC_ID = '28c4c0db7dd94a5194db8b27408ff0e1'
NOTE = 'Instrukcja serwisowa OgarKit: punkty pomiaru, przygotowanie miernika, obliczenie redukcji TDS i zapis wyników. Ogólna instrukcja; dopasuj do swojej instalacji.'
SECTIONS = [
    ('Przygotowanie', [
        'Przygotuj miernik TDS z jednostką ppm oraz trzy czyste naczynia. Sprawdź baterię i kalibrację według instrukcji miernika. Używaj tego samego miernika i podobnej temperatury próbek.',
        'Przepłucz układ zgodnie z instrukcją producenta; po postoju poczekaj na stabilizację odczytu przy normalnej pracy membrany. Nie pobieraj pierwszych kropli po długim postoju.']),
    ('1. Woda przed membraną (A)', [
        'Pobierz próbkę z dopływu do membrany, najlepiej w przewidzianym punkcie po filtrach wstępnych. Jeżeli nie ma takiego punktu, próbka zimnej wody zasilającej instalację jest orientacyjnym odniesieniem. Zapisz A w ppm.']),
    ('2. Woda za membraną (B)', [
        'Pobierz permeat bezpośrednio za membraną, przed zbiornikiem, filtrami liniowymi i mineralizatorem, z przeznaczonego do tego punktu poboru. Zapisz B w ppm. Nie rozpinaj przewodów pod ciśnieniem; jeżeli brak odpowiedniego punktu, zleć jego montaż serwisowi.']),
    ('3. Woda z wylewki (C, opcjonalnie)', [
        'Pobierz wodę po wszystkich stopniach uzdatniania, z wylewki. Zapisz C w ppm. Mineralizator może podnieść TDS: C pokazuje efekt końcowy, ale nie służy do obliczania redukcji membrany.']),
    ('Jak mierzyć każdą próbkę', [
        'Opłucz naczynie i sondę badaną wodą. Zanurz sondę zgodnie z instrukcją miernika, poczekaj na stabilny wynik i zapisz odczyt. Między próbkami opłucz sondę; nie dotykaj nią dna ani osadów.']),
    ('Ocena wyniku', [
        'Redukcja TDS [%] = (1 - B / A) × 100, gdy A > 0.',
        'Przykład: A = 350 ppm, B = 12 ppm, C = 65 ppm. Redukcja = 96,6%. C nie uczestniczy w obliczeniu.',
        'Porównaj wynik z parametrami konkretnej membrany i własnymi wcześniejszymi pomiarami. Powtórz nietypowy pomiar po stabilizacji; sprawdź temperaturę, ciśnienie i stan filtrów. Nie wymieniaj membrany wyłącznie na podstawie pojedynczego odczytu.',
        'TDS nie identyfikuje konkretnych zanieczyszczeń ani drobnoustrojów i nie potwierdza zdatności wody do picia.']),
    ('Zapis w Serwisowniku', [
        'W czynności „Pomiar TDS i skuteczności membrany RO” otwórz zakładkę „Wykonano”, wpisz w polu Notatka: A: … ppm | B: … ppm | C: … ppm | redukcja: … % | temperatura: … °C | ciśnienie: … bar | uwagi: … . Następnie zapisz serwis.',
        'Domyślny interwał szablonu wynosi 3 miesiące; dopasuj go do zaleceń producenta i warunków pracy.']),
]
SOURCES = [
    ('Water Quality Association - POU RO Performance and Sizing', 'https://wqa.org/wp-content/uploads/2022/09/Article-4-POU-RO-Performance-and-Sizing.pdf'),
    ('WaterCare - How to test reverse osmosis water using TDS', 'https://www.watercare.co.uk/news/how-to-test-reverse-osmosis-water-using-tds-to-check-system-performance/'),
]
TEXT = '\n'.join([TITLE, NOTE] + [line for heading, paragraphs in SECTIONS for line in (heading, *paragraphs)] + [label+' '+url for label,url in SOURCES])


def pdf():
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, KeepTogether, PageBreak

    pdfmetrics.registerFont(TTFont('ROText', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))
    pdfmetrics.registerFont(TTFont('ROBold', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'))
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=44, rightMargin=44, topMargin=44, bottomMargin=48,
                            title=TITLE, author='OgarKit')
    heading = ParagraphStyle('ro-heading', fontName='ROBold', fontSize=13, leading=17, textColor=colors.HexColor('#075b6c'), spaceBefore=11, spaceAfter=5)
    body = ParagraphStyle('ro-body', fontName='ROText', fontSize=11, leading=16, spaceAfter=7, textColor=colors.HexColor('#202b36'))
    formula = ParagraphStyle('ro-formula', parent=body, fontName='ROBold', fontSize=12, backColor=colors.HexColor('#e5f4f4'), borderPadding=8, spaceBefore=5, spaceAfter=13)
    title = ParagraphStyle('ro-title', parent=heading, fontSize=22, leading=28, spaceBefore=0, spaceAfter=11)
    small = ParagraphStyle('ro-small', parent=body, fontSize=9, leading=13, spaceAfter=4)
    story = [Paragraph('ODWRÓCONA OSMOZA', heading), Paragraph('Pomiar TDS i ocena membrany', title),
             Paragraph('Instrukcja serwisowa • OgarKit', body), Spacer(1, 5)]
    for i, (name, paragraphs) in enumerate(SECTIONS):
        if i == 5:
            story.extend([PageBreak(), Paragraph('Interpretacja i zapis', title)])
        section = [Paragraph(escape(name), heading)]
        for p in paragraphs:
            section.append(Paragraph(escape(p), formula if p.startswith('Redukcja TDS') else body))
        story.append(KeepTogether(section))
    story.append(Paragraph('Źródła techniczne', heading))
    for label, url in SOURCES:
        story.append(Paragraph('<link href="'+escape(url)+'" color="#075b6c">'+escape(label)+'</link>', small))
    def footer(canvas, d):
        canvas.setStrokeColor(colors.HexColor('#cbd5df'))
        canvas.line(44, 35, A4[0]-44, 35)
        canvas.setFont('ROText', 9)
        canvas.setFillColor(colors.HexColor('#536475'))
        canvas.drawString(44, 22, 'OgarKit / Serwisownik  •  instrukcja RO')
        canvas.drawRightString(A4[0]-44, 22, str(d.page))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
