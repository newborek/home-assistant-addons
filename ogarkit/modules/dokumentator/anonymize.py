"""Local heuristic masking. Manual review is mandatory."""
import re
def mask(text):
 rules=[
 (r'(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b','[EMAIL]'),
 (r'(?i)\b(?:PL\s*)?\d{2}(?:[\s-]*\d{4}){6}\b','[RACHUNEK]'),
 (r'(?<!\d)\d(?:[ -]?\d){10}(?!\d)','[PESEL / NUMER]'),
 (r'(?i)\bNIP\s*[:\-]?\s*\d(?:[ -]?\d){9}(?!\d)','NIP: [USUNIĘTO]'),
 (r'(?<!\d)(?:\+48[ -]?)?\d{3}[ -]?\d{3}[ -]?\d{3}(?!\d)','[NUMER]'),
 (r'(?i)\b(?:imię i nazwisko|nazwisko|imię|pacjent|nabywca|odbiorca|adres|zamieszkały|zamieszkała)\s*:\s*[^\n]+','[DANE OSOBOWE]'),
 (r'(?im)\b(?:ul\.|ulica|al\.|aleja|os\.|plac)\s+[^\n]+','[ADRES]'),
 (r'\b\d{2}-\d{3}\b','[KOD POCZTOWY]'),
 (r'\b[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]{2,}\s+[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]{2,}(?:-[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]+)?\b','[MOŻLIWA OSOBA]')]
 for pattern,replacement in rules:text=re.sub(pattern,replacement,text)
 return text
