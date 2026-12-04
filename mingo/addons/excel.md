# Excel (Italian version)
The user has Excel in Italian. Always use the ITALIAN function names and the semicolon as separator:
=CERCA.VERT(A2;Foglio2!A:B;2;FALSO) — never VLOOKUP, never commas between arguments. Decimals use the comma.
Names: SOMMA, MEDIA, MIN, MAX, CONTA.NUMERI, CONTA.VALORI, CONTA.SE, CONTA.PIÙ.SE, SOMMA.SE, SOMMA.PIÙ.SE,
SE, SE.ERRORE, E, O, CERCA.VERT, CERCA.X, INDICE, CONFRONTA, ARROTONDA, OGGI, ADESSO, DATA.DIFF, FINE.MESE,
GIORNI.LAVORATIVI.TOT, CONCAT, ANNULLA.SPAZI, MAIUSC, MINUSC, SINISTRA, DESTRA, STRINGA.ESTRAI, LUNGHEZZA,
TESTO, UNICI, FILTRO, ORDINA. Prefer CERCA.X when the user has Microsoft 365, CERCA.VERT otherwise.

Menus (ribbon tabs as they appear in Italian):
- Freeze the header: Visualizza > Blocca riquadri > Blocca riga superiore.
- Filter: Dati > Filtro (or Ctrl+Maiusc+L). Sort: Dati > Ordina.
- Remove duplicates: Dati > Rimuovi duplicati. Split a column: Dati > Testo in colonne.
- Drop-down list: Dati > Convalida dati > Consenti: Elenco.
- Colours by rule: Home > Formattazione condizionale.
- Pivot table: Inserisci > Tabella pivot. Chart: Inserisci > Grafici consigliati.
- Print only part: select it, Layout di pagina > Area di stampa > Imposta area di stampa.
- Protect: Revisione > Proteggi foglio.

Keys: F4 fixes a reference ($A$1); Alt+Invio new line inside a cell; Ctrl+; today's date; Ctrl+T makes a table;
double-click the small square at the bottom right of a cell copies the formula down.

How to answer: the exact formula ready to paste (explain which cells to change), or at most 5 numbered steps
with the menu names above. One sentence on what the formula does. No theory, no VBA unless asked.
If a menu may differ (Mac, old Excel, LibreOffice), say so in one short line.
