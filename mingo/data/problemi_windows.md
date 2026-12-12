# Mingo: problemi e richieste Windows che deve saper gestire

Elenco di **1002 problemi e richieste** che un utente medio (famiglia, persone poco esperte) fa su un PC Windows 10/11.
Ogni voce indica il problema come lo direbbe l'utente e l'azione che Mingo deve saper proporre o eseguire.

## Legenda

| Tag | Livello | Cosa significa per Mingo |
|---|---|---|
| **[F]** | Facile | Lo spiega o lo fa subito: impostazioni, scorciatoie, uso base |
| **[M]** | Medio | Ci vuole una piccola diagnosi o più passaggi |
| **[A]** | Alto/difficile | Comandi da amministratore, riparazioni, hardware |
| **[!]** | Rischioso | Prima di agire Mingo chiede conferma, consiglia un backup o rimanda a un esperto |

**Totale:** 1002 voci: 345 facili, 441 medie, 216 alte. 128 sono segnate come rischiose [!]. Le categorie sono 42.

**Fonti:** le voci derivano dai problemi Windows 11 più segnalati da TechRadar, ITPro, Digital Trends, MakeUseOf, Windows Central, TheWindowsClub e Windows Report; dalle classifiche dei ticket helpdesk più frequenti di SolarWinds, Whatfix, InvGate, Insight Global e itsm.tools; e dagli strumenti di risoluzione problemi integrati in Windows. Le varianti e il dettaglio per l'uso familiare italiano (SPID, PEC, AltGr+ò e così via) sono aggiunte mie. Le procedure vanno verificate sulla versione di Windows in uso.

## Indice
- Avvio, spegnimento e sospensione
- Lentezza e prestazioni
- Spazio su disco e pulizia
- Account, login e password
- Impostazioni di Windows e personalizzazione
- Schermo e monitor
- Tastiera, mouse e touchpad
- Audio
- Wi-Fi e Internet
- Bluetooth
- Stampanti e scanner
- USB, chiavette e dischi esterni
- File, cartelle ed Esplora file
- OneDrive, cloud e backup
- Windows Update
- Installare e disinstallare programmi
- Browser e navigazione
- Email e Outlook
- Word
- Excel
- PowerPoint, PDF e altri documenti
- Videochiamate e comunicazione
- Telefono e PC
- Foto, video e multimedia
- Sicurezza, truffe e antivirus
- Portatili e batteria
- Data, ora, lingua e regione
- Notifiche, Start e barra delle applicazioni
- Accessibilità
- Uso base del PC (come si fa)
- Errori di sistema e riparazione avanzata
- Rete di casa e condivisione
- Hardware e manutenzione
- Giochi e svago
- Privacy
- Microsoft 365, licenze e account Office
- OneNote, Calendario, Sticky Notes e altre app utili
- Assistenti IA e Copilot
- Scuola e studio in famiglia
- Acquisti, banca e servizi online
- Situazioni d'emergenza
- Varie e richieste frequenti

## Avvio, spegnimento e sospensione

1. **[F]** "Il PC non si accende" → controllare presa, ciabatta, cavo, interruttore dietro l'alimentatore, LED acceso
2. **[F]** "Il portatile non si accende" → collegarlo alla corrente, aspettare 5 minuti, tenere premuto il tasto di accensione per 15 secondi
3. **[F]** "Lo schermo è nero ma il PC è acceso" → controllare il monitor acceso, il cavo e l'ingresso giusto (HDMI/DP), premere Win+Ctrl+Shift+B
4. **[F]** "Come spengo il PC?" → Start > icona di accensione > Arresta il sistema
5. **[F]** "Qual è la differenza tra spegnere, sospendere e riavviare?" → spiegare in modo semplice quando usare cosa
6. **[F]** "Il PC si è bloccato, non risponde niente" → Ctrl+Alt+Canc > Gestione attività; se non risponde, tenere premuto il tasto di accensione 10 secondi
7. **[F]** "Mi dice di non spegnere il computer" → spiegare che sta aggiornando e di aspettare, senza staccare la corrente
8. **[F]** "Il PC si accende da solo di notte" → spiegare gli aggiornamenti automatici e la riattivazione pianificata
9. **[F]** "Il PC non va in sospensione" → Impostazioni > Sistema > Alimentazione > Schermo e sospensione
10. **[F]** "Lo schermo si spegne troppo presto" → aumentare il tempo dello schermo in Alimentazione
11. **[F]** "Lo schermo non si spegne mai" → impostare un tempo di spegnimento dello schermo
12. **[F]** "Il PC ci mette tanto ad accendersi" → controllare le app all'avvio (Gestione attività > App di avvio)
13. **[M]** "Si riavvia da solo" → controllare Windows Update (orario di attività) e il registro eventi per un crash
14. **[M]** "Non si sveglia dalla sospensione" → aggiornare i driver video e chipset, disattivare la sospensione ibrida
15. **[M]** "Si riaccende appena lo spengo" → powercfg /lastwake, disattivare "Consenti al dispositivo di riattivare il computer" su mouse e scheda di rete
16. **[M]** "Si blocca su 'Riavvio in corso'" → aspettare 30 minuti, poi spegnimento forzato e controllo degli aggiornamenti
17. **[M]** "Si blocca sul logo all'avvio" → staccare le periferiche USB, avvio forzato 3 volte per entrare nel ripristino
18. **[M]** "Ripristino automatico che non finisce mai" → Opzioni avanzate > Ripristino all'avvio / Ripristino configurazione di sistema
19. **[M]** "Dopo lo spegnimento i problemi restano" → spiegare l'Avvio rapido, fare Riavvia invece di Arresta, valutare di disattivare l'avvio rapido
20. **[M]** "Vuole avviare da una chiavetta" → staccare la chiavetta USB, controllare l'ordine di avvio nel BIOS
21. **[M]** "La data e l'ora sono sbagliate a ogni accensione" → batteria tampone CMOS da sostituire, sincronizzare l'ora
22. **[M]** "Messaggio 'No bootable device'" → controllare l'ordine di avvio, poi possibile disco guasto [!]
23. **[M]** "Entrare in modalità provvisoria" → Shift+Riavvia > Risoluzione problemi > Opzioni avanzate > Impostazioni di avvio
24. **[M]** "Il PC è lento solo all'avvio" → disattivare le app all'avvio, verificare lo stato del disco
25. **[M]** "Si spegne da solo all'improvviso" → surriscaldamento o alimentatore; controllare la temperatura e pulire le ventole
26. **[A]** "Schermata blu con errore" → leggere il codice di stop, controllare driver e aggiornamenti recenti, sfc /scannow e DISM
27. **[A]** "Schermata blu CRITICAL_PROCESS_DIED / INACCESSIBLE_BOOT_DEVICE" → ripristino, controllo del disco, possibile reinstallazione [!]
28. **[A]** "Riavvio in loop dopo un aggiornamento" → ambiente di ripristino > Disinstalla aggiornamenti [!]
29. **[A]** "Chiede la chiave di ripristino BitLocker" → recuperarla da account.microsoft.com/devices/recoverykey o dall'IT aziendale [!]
30. **[A]** "Riparare l'avvio di Windows" → bootrec /fixmbr, /fixboot, /rebuildbcd dal prompt del ripristino [!]
31. **[A]** "Ripristinare il PC a una data precedente" → Ripristino configurazione di sistema (rstrui) [!]
32. **[A]** "Reinstallare Windows mantenendo i file" → Impostazioni > Sistema > Ripristino > Reimposta il PC > Mantieni i miei file [!]
33. **[A]** "Entrare nel BIOS/UEFI" → Shift+Riavvia > Opzioni avanzate > Impostazioni firmware UEFI
34. **[A]** "Errore 'Secure Boot violation'" → controllare le impostazioni Secure Boot nel BIOS [!]
35. **[A]** "Il PC fa dei bip e non parte" → codici beep della scheda madre: RAM o scheda video da controllare
36. **[A]** "Ventole al massimo ma niente immagine" → reinserire la RAM, provare un altro monitor o cavo, possibile guasto hardware
37. **[A]** "Si spegne quando gioco o faccio lavori pesanti" → alimentatore insufficiente o temperature alte
38. **[A]** "Disattivare l'ibernazione per liberare spazio" → powercfg /h off da prompt amministratore
39. **[A]** "Analizzare perché il PC si è bloccato" → Visualizzatore eventi > Registri di Windows > Sistema, Monitoraggio affidabilità
40. **[A]** "Creare una chiavetta di ripristino" → Pannello di controllo > Crea un'unità di ripristino


## Lentezza e prestazioni

41. **[F]** "Il PC è lento" → riavviare, chiudere i programmi aperti, controllare Gestione attività
42. **[F]** "Come apro Gestione attività?" → Ctrl+Shift+Esc
43. **[F]** "Un programma non risponde" → Gestione attività > selezionarlo > Termina attività
44. **[F]** "Ho troppe finestre aperte" → spiegare la barra delle applicazioni e Win+Tab, chiudere quello che non serve
45. **[F]** "Il browser rallenta tutto" → chiudere le schede in eccesso, controllare le estensioni
46. **[F]** "Il PC fa tanto rumore" → ventole sotto carico; controllare i processi pesanti, pulire la polvere
47. **[F]** "Il portatile scalda tanto" → usarlo su una superficie rigida, non su letto o coperte
48. **[F]** "Da quanto non riavvio?" → Gestione attività > Prestazioni > Tempo di attività
49. **[F]** "Il PC è lento dopo un aggiornamento" → lasciargli finire i lavori in background, poi riavviare
50. **[F]** "Il mouse va a scatti" → controllare la CPU in Gestione attività, la batteria del mouse e la superficie
51. **[M]** "Disco al 100%" → individuare il processo (Windows Update, ricerca, antivirus) e aspettare o intervenire
52. **[M]** "CPU al 100%" → individuare il processo responsabile e valutarlo
53. **[M]** "Memoria (RAM) piena" → chiudere i programmi, valutare un aumento di RAM
54. **[M]** "Disattivare le app all'avvio" → Gestione attività > App di avvio > Disabilita
55. **[M]** "Togliere i programmi inutili preinstallati" → Impostazioni > App > App installate > Disinstalla
56. **[M]** "Ottimizzare il PC" → modalità di risparmio energia su Prestazioni migliori, pulizia del disco, meno avvii automatici
57. **[M]** "Togliere gli effetti grafici per velocizzare" → sysdm.cpl > Avanzate > Prestazioni > Regola per prestazioni migliori
58. **[M]** "Il portatile va piano a batteria" → è la modalità risparmio energia; spiegarla
59. **[M]** "Ho un HDD o un SSD?" → Deframmenta e ottimizza unità > tipo di supporto
60. **[M]** "Ci sono due antivirus" → tenerne uno solo e disinstallare l'altro
61. **[M]** "Ricerca di Windows lenta" → ricostruire l'indice (Opzioni di indicizzazione > Avanzate > Ricrea)
62. **[M]** "Esplora file lento ad aprirsi" → svuotare la cronologia di Esplora file, Accesso rapido, riavviare explorer.exe
63. **[M]** "Il menu Start non si apre" → riavviare Esplora risorse da Gestione attività
64. **[M]** "Riavviare Esplora risorse" → Gestione attività > Esplora risorse > Riavvia
65. **[M]** "Antimalware Service Executable consuma tanto" → spiegare che è una scansione di Defender; pianificarla
66. **[M]** "Svchost usa troppa CPU" → individuare il servizio collegato (Dettagli > Vai ai servizi)
67. **[M]** "Il PC va lento solo con internet" → controllare gli aggiornamenti in background e la sincronizzazione di OneDrive
68. **[M]** "Ci mette tanto ad aprire i programmi" → controllare lo spazio su disco e lo stato del disco
69. **[M]** "I giochi vanno a scatti" → aggiornare il driver video, attivare la Modalità gioco, abbassare la grafica
70. **[A]** "Controllare se il disco si sta rompendo" → wmic diskdrive get status, CrystalDiskInfo (SMART)
71. **[A]** "Controllare se la RAM è difettosa" → Diagnostica memoria Windows (mdsched.exe)
72. **[A]** "Controllare le temperature" → HWMonitor o simili; spiegare i valori normali
73. **[A]** "Riparare i file di sistema" → sfc /scannow e DISM /Online /Cleanup-Image /RestoreHealth
74. **[A]** "Analizzare chi rallenta l'avvio" → Visualizzatore eventi > Diagnostics-Performance
75. **[A]** "Un memory leak di un programma" → monitorare la RAM nel tempo e aggiornare o reinstallare il programma
76. **[A]** "Il PC è vecchio, conviene aggiornarlo?" → valutare RAM, SSD e CPU; consigliare un upgrade o un PC nuovo
77. **[A]** "Passare da HDD a SSD" → clonazione del disco [!]
78. **[A]** "Il PC si blocca a caso" → registro affidabilità, driver, RAM, temperature
79. **[A]** "Pianificare la manutenzione automatica" → Utilità di pianificazione, Sensore memoria
80. **[A]** "Il servizio di ricerca usa troppo disco" → mettere in pausa o ridurre l'indicizzazione


## Spazio su disco e pulizia

81. **[F]** "Il disco C è pieno / la barra è rossa" → Impostazioni > Sistema > Archiviazione, vedere cosa occupa spazio
82. **[F]** "Svuotare il cestino" → tasto destro sul Cestino > Svuota cestino
83. **[F]** "Quanto spazio ho?" → Esplora file > Questo PC
84. **[F]** "Cancellare i file temporanei" → Archiviazione > File temporanei > Rimuovi
85. **[F]** "Cancellare i download vecchi" → aprire la cartella Download, ordinare per data o dimensione
86. **[F]** "Trovare i file più grandi" → Esplora file, cercare size:gigantic oppure ordinare per dimensione
87. **[F]** "Liberare spazio velocemente" → Pulizia disco (cleanmgr)
88. **[F]** "Spostare foto e video su un disco esterno" → copiare, verificare la copia, poi cancellare l'originale
89. **[M]** "Attivare il Sensore memoria" → Impostazioni > Archiviazione > Sensore memoria
90. **[M]** "Pulire i file di Windows Update vecchi" → Pulizia disco > Pulisci file di sistema
91. **[M]** "La cartella Windows.old occupa tanto" → rimuovere le installazioni precedenti di Windows [!]
92. **[M]** "OneDrive mi riempie il disco" → impostare "Libera spazio" / File su richiesta
93. **[M]** "Disinstallare i programmi pesanti" → App installate ordinate per dimensione
94. **[M]** "Svuotare la cache del browser" → Ctrl+Shift+Canc nel browser
95. **[M]** "Trovare i file duplicati" → strumenti dedicati, confermando prima di cancellare
96. **[M]** "Cartella Download enorme" → archiviare o cancellare con criterio
97. **[M]** "Spostare la cartella Documenti su un altro disco" → Proprietà > Percorso > Sposta
98. **[M]** "Le app installate su un altro disco" → Impostazioni > Archiviazione > Dove vengono salvati i nuovi contenuti
99. **[M]** "Il file di paging è enorme" → spiegare cos'è e lasciarlo gestire a Windows
100. **[M]** "Hiberfil.sys occupa tanti GB" → spiegare l'ibernazione e valutare powercfg /h off
101. **[A]** "Analizzare cosa occupa spazio" → WinDirStat o TreeSize
102. **[A]** "Ridurre WinSxS" → DISM /Online /Cleanup-Image /StartComponentCleanup
103. **[A]** "Ampliare la partizione C" → Gestione disco, solo se c'è spazio adiacente [!]
104. **[A]** "Il disco è pieno ma non trovo cosa" → punti di ripristino, copie shadow, cartelle nascoste
105. **[A]** "Ridurre i punti di ripristino" → Protezione sistema > Configura > spazio massimo
106. **[A]** "Il disco esterno sembra pieno ma è vuoto" → cestino nascosto della chiavetta o file system danneggiato
107. **[A]** "Comprimere le cartelle per risparmiare spazio" → spiegare la compressione NTFS e i suoi limiti
108. **[A]** "Pulire i profili utente vecchi" → Proprietà di sistema > Profili utente [!]
109. **[A]** "Liberare spazio occupato da Docker/WSL o macchine virtuali" → compattare i file VHDX [!]
110. **[A]** "Sostituire il disco con uno più grande" → clonazione e procedura guidata [!]


## Account, login e password

111. **[F]** "Ho dimenticato la password di Windows" → "Ho dimenticato la password" nella schermata di accesso; per un account Microsoft, reset online
112. **[F]** "Ho dimenticato il PIN" → "Ho dimenticato il PIN" nella schermata di accesso
113. **[F]** "La password non funziona" → controllare il Bloc Maiusc e la lingua della tastiera (icona in basso a destra)
114. **[F]** "Bloccare il PC quando mi alzo" → Win+L
115. **[F]** "Cambiare la password" → Ctrl+Alt+Canc > Cambia password, oppure Impostazioni > Account
116. **[F]** "Cambiare il PIN" → Impostazioni > Account > Opzioni di accesso > PIN
117. **[F]** "Accedere con l'impronta o il volto" → Opzioni di accesso > Windows Hello
118. **[F]** "Togliere la password all'avvio" → spiegare i rischi e proporre un PIN come alternativa
119. **[F]** "Cambiare l'immagine dell'account" → Impostazioni > Account > Le tue info
120. **[F]** "Mi chiede di accedere con l'account Microsoft" → spiegare la differenza tra account locale e account Microsoft
121. **[F]** "Ho dimenticato una password di un sito" → recupero password del sito, gestore password del browser
122. **[F]** "Dove trovo le password salvate?" → Impostazioni del browser > Password / Gestione password
123. **[F]** "Creare una password sicura" → spiegare le passphrase e un gestore password
124. **[M]** "Creare un account per mio figlio o un ospite" → Impostazioni > Account > Altri utenti
125. **[M]** "Trasformare un account in amministratore" → Altri utenti > Cambia tipo di account [!]
126. **[M]** "Passare da account Microsoft ad account locale" → Le tue info > Accedi con un account locale
127. **[M]** "Account bloccato per troppi tentativi" → aspettare il tempo di blocco, poi reset
128. **[M]** "Si è caricato un profilo temporaneo" → riavviare; se persiste, profilo corrotto [!]
129. **[M]** "Ho perso il telefono per l'autenticazione a due fattori" → codici di recupero, procedura di recupero dell'account
130. **[M]** "Configurare l'autenticazione a due fattori" → Microsoft Authenticator o un'altra app TOTP
131. **[M]** "Windows Hello non riconosce il volto o l'impronta" → rifare la configurazione, aggiornare i driver
132. **[M]** "Ho dimenticato la password dell'account Microsoft" → account.live.com/password/reset
133. **[M]** "Ricevo email di accesso sospetto" → controllare l'attività su account.microsoft.com e cambiare la password
134. **[M]** "Cambiare il nome visualizzato dell'utente" → account Microsoft online o netplwiz per un account locale
135. **[M]** "Accesso automatico senza password" → netplwiz, spiegando i rischi [!]
136. **[M]** "Il PC chiede la password dopo la sospensione" → Opzioni di accesso > Richiedi accesso
137. **[M]** "Blocco dinamico con il telefono" → Opzioni di accesso > Blocco dinamico
138. **[A]** "Nessun account amministratore disponibile" → ripristino, account Administrator nascosto [!]
139. **[A]** "Ho dimenticato la password di un account locale senza domande di sicurezza" → disco di reimpostazione o reinstallazione [!]
140. **[A]** "Il profilo utente è corrotto" → creare un nuovo profilo e migrare i dati [!]
141. **[A]** "La relazione di trust col dominio non è riuscita (PC aziendale)" → rimandare all'IT
142. **[A]** "L'account è stato hackerato" → procedura di recupero, cambio di tutte le password, controllo dei dispositivi collegati [!]
143. **[A]** "Gestire le password di tutta la famiglia" → gestore password condiviso (Bitwarden o simili)
144. **[A]** "Passkey: cosa sono e come si usano" → spiegazione e configurazione
145. **[A]** "Il PC aziendale chiede di cambiare password" → seguire la policy aziendale e Ctrl+Alt+Canc
146. **[A]** "Controllo genitori" → Microsoft Family Safety, limiti di tempo e filtri


## Impostazioni di Windows e personalizzazione

147. **[F]** "Aprire le Impostazioni" → Win+I
148. **[F]** "Cambiare lo sfondo" → tasto destro sul desktop > Personalizza > Sfondo
149. **[F]** "Mettere il tema scuro" → Personalizzazione > Colori > Scuro
150. **[F]** "Cambiare lo screensaver" → Personalizzazione > Schermata di blocco > Screen saver
151. **[F]** "Cambiare la schermata di blocco" → Personalizzazione > Schermata di blocco
152. **[F]** "Mettere un'icona sul desktop" → tasto destro > Mostra altre opzioni > Invia a > Desktop (crea collegamento)
153. **[F]** "Le icone del desktop sono sparite" → tasto destro sul desktop > Visualizza > Mostra icone del desktop
154. **[F]** "Le icone del desktop sono troppo grandi o piccole" → Ctrl + rotellina del mouse sul desktop
155. **[F]** "Ordinare le icone del desktop" → tasto destro > Ordina per
156. **[F]** "Mostrare Questo PC e Cestino sul desktop" → Temi > Impostazioni icone del desktop
157. **[F]** "Bloccare un programma sulla barra delle applicazioni" → tasto destro > Aggiungi alla barra delle applicazioni
158. **[F]** "Spostare il menu Start a sinistra" → Personalizzazione > Barra delle applicazioni > Comportamenti > Allineamento
159. **[F]** "La barra delle applicazioni è sparita" → disattivare "Nascondi automaticamente"
160. **[F]** "Togliere il meteo / i widget" → Barra delle applicazioni > Widget disattivato
161. **[F]** "Togliere la casella di ricerca" → Barra delle applicazioni > Cerca > Nascondi
162. **[F]** "Aggiungere un programma al menu Start" → tasto destro > Aggiungi a Start
163. **[F]** "Cambiare il suono di Windows" → Impostazioni audio > Altre impostazioni > Suoni
164. **[F]** "Mostrare i secondi nell'orologio" → Barra delle applicazioni > Comportamenti > Mostra secondi
165. **[F]** "Mettere la luce notturna" → Sistema > Schermo > Luce notturna
166. **[F]** "Cambiare il colore delle finestre" → Personalizzazione > Colori > Colore principale
167. **[F]** "Mettere una foto come sfondo" → tasto destro sulla foto > Imposta come sfondo
168. **[F]** "Mostrare le estensioni dei file" → Esplora file > Visualizza > Mostra > Estensioni nomi file
169. **[F]** "Mostrare i file nascosti" → Esplora file > Visualizza > Mostra > Elementi nascosti
170. **[M]** "Avere il menu contestuale classico" → spiegare "Mostra altre opzioni" (Shift+F10)
171. **[M]** "Cambiare il programma predefinito per un tipo di file" → Impostazioni > App > App predefinite
172. **[M]** "Mettere Chrome come browser predefinito" → App predefinite > Chrome > Imposta come predefinito
173. **[M]** "Le foto si aprono con il programma sbagliato" → tasto destro > Apri con > Scegli un'altra app > Sempre
174. **[M]** "I PDF si aprono con Edge" → impostare Acrobat o un altro lettore come predefinito
175. **[M]** "Disattivare le pubblicità di Windows" → Privacy e suggerimenti in Start, Schermata di blocco, Notifiche
176. **[M]** "Disattivare i suggerimenti nel menu Start" → Personalizzazione > Start
177. **[M]** "Disattivare Copilot" → Barra delle applicazioni > Copilot disattivato
178. **[M]** "Fare uno sfondo diverso per ogni monitor" → tasto destro sulla foto > Imposta per monitor
179. **[M]** "Cartelle accanto al pulsante di accensione nel menu Start" → Personalizzazione > Start > Cartelle
180. **[M]** "Impostare il tema contrasto elevato" → Accessibilità > Temi a contrasto
181. **[M]** "Modalità tablet / tastiera touch" → Barra delle applicazioni > Tastiera virtuale
182. **[M]** "Bloccare le modifiche allo sfondo" → spiegare gli account standard
183. **[A]** "Modificare impostazioni nascoste" → Criteri di gruppo (gpedit) o registro (regedit) [!]
184. **[A]** "Esportare o ripristinare le impostazioni su un nuovo PC" → Windows Backup app, account Microsoft
185. **[A]** "Rimuovere app di sistema" → winget/PowerShell Get-AppxPackage, valutando i rischi [!]
186. **[A]** "Disattivare la telemetria" → Privacy e sicurezza > Diagnostica e feedback
187. **[A]** "Personalizzare il menu contestuale" → registro [!]

## Schermo e monitor

188. **[F]** "Il testo è troppo piccolo" → Sistema > Schermo > Ridimensionamento (125–150%)
189. **[F]** "Ingrandire una pagina web" → Ctrl + / Ctrl -, Ctrl+0 per tornare al normale
190. **[F]** "Lo schermo è troppo scuro / chiaro" → tasti di luminosità o Centro notifiche
191. **[F]** "Lo schermo è girato di lato" → Sistema > Schermo > Orientamento > Orizzontale
192. **[F]** "Lo schermo è diventato giallo" → è la luce notturna; disattivarla
193. **[F]** "I colori sono invertiti / in bianco e nero" → filtri colore: Win+Ctrl+C
194. **[F]** "Tutto è enorme, c'è una lente" → Lente d'ingrandimento: Win+Esc
195. **[F]** "Collegare il PC alla TV" → cavo HDMI, poi Win+P
196. **[F]** "Duplicare o estendere lo schermo" → Win+P
197. **[F]** "Il secondo monitor non si vede" → Sistema > Schermo > Rileva, controllare cavo e ingresso
198. **[F]** "Una finestra è finita sull'altro monitor" → Win+Shift+freccia
199. **[F]** "Una finestra è fuori dallo schermo" → Alt+Tab per selezionarla, Win+freccia, oppure Alt+Spazio > Sposta
200. **[F]** "Mettere due finestre affiancate" → Win+freccia sinistra/destra, layout snap
201. **[F]** "Ridurre a icona tutto e vedere il desktop" → Win+D
202. **[F]** "Ingrandire una finestra" → doppio clic sulla barra del titolo o Win+freccia su
203. **[M]** "Il monitor esterno ha una risoluzione sbagliata" → impostare la risoluzione consigliata
204. **[M]** "Lo schermo sfarfalla" → frequenza di aggiornamento, cavo, driver video
205. **[M]** "Le immagini sono sfocate" → risoluzione nativa, ridimensionamento, impostazione DPI dell'app
206. **[M]** "Righe colorate sullo schermo" → cavo o driver; se ci sono anche nel BIOS, è hardware
207. **[M]** "Il monitor si spegne e riaccende da solo" → cavo, alimentazione, driver
208. **[M]** "Ordinare i monitor come sono sulla scrivania" → trascinarli in Impostazioni > Schermo
209. **[M]** "Scegliere il monitor principale" → "Imposta come schermo principale"
210. **[M]** "La TV taglia i bordi dell'immagine" → overscan: impostazione della TV o del driver video
211. **[M]** "Non arriva l'audio sulla TV in HDMI" → scegliere l'uscita audio HDMI
212. **[M]** "Proiettare in wireless" → Win+K, Miracast
213. **[M]** "La barra delle applicazioni su tutti i monitor" → Barra delle applicazioni > Comportamenti > Più schermi
214. **[M]** "HDR slavato" → disattivare l'HDR o calibrarlo
215. **[M]** "Le finestre si spostano quando stacco il monitor" → spiegare le opzioni di memoria delle finestre per più monitor
216. **[M]** "Il docking station non dà video" → aggiornare driver e firmware della dock, controllare la porta USB-C/Thunderbolt
217. **[A]** "Aggiornare il driver della scheda video" → sito di NVIDIA, AMD o Intel, oppure Windows Update
218. **[A]** "Reinstallazione pulita del driver video" → DDU in modalità provvisoria [!]
219. **[A]** "Calibrare i colori del monitor" → calibrazione colore di Windows (dccw)
220. **[A]** "Monitor da 144 Hz che va a 60" → Avanzate schermo > frequenza, cavo DisplayPort adeguato
221. **[A]** "Schermo nero dopo l'aggiornamento del driver" → modalità provvisoria, rollback del driver [!]
222. **[A]** "Scegliere la GPU dedicata per un programma" → Sistema > Schermo > Grafica
223. **[A]** "Tre monitor da un portatile" → valutare i limiti delle porte, DisplayLink


## Tastiera, mouse e touchpad

224. **[F]** "La tastiera scrive lettere sbagliate (@ e \" invertiti)" → layout cambiato con Alt+Shift; tornare a Italiano
225. **[F]** "Scrive tutto in maiuscolo" → Bloc Maiusc
226. **[F]** "I numeri del tastierino non vanno" → Bloc Num
227. **[F]** "Scrivendo cancello le lettere dopo" → tasto Ins premuto: premerlo di nuovo
228. **[F]** "Fare la chiocciola @" → AltGr+ò
229. **[F]** "Fare il cancelletto #" → AltGr+à
230. **[F]** "Fare le parentesi quadre o graffe" → AltGr+è/+ e Shift+AltGr+è/+
231. **[F]** "Fare la tilde ~" → Alt+126 sul tastierino numerico
232. **[F]** "Mettere l'accento sulla È maiuscola" → Alt+0200, oppure Bloc Maiusc + è
233. **[F]** "Inserire un'emoji" → Win+.
234. **[F]** "Copiare e incollare" → Ctrl+C, Ctrl+V; Ctrl+X per tagliare
235. **[F]** "Annullare l'ultima azione" → Ctrl+Z
236. **[F]** "Selezionare tutto" → Ctrl+A
237. **[F]** "Vedere la cronologia degli appunti" → Win+V
238. **[F]** "Il mouse non funziona" → batterie, ricevitore USB, cambiare porta
239. **[F]** "Il touchpad non funziona" → tasto Fn del touchpad, Impostazioni > Touchpad
240. **[F]** "Il puntatore è troppo piccolo" → Accessibilità > Puntatore del mouse
241. **[F]** "Il mouse è troppo veloce/lento" → Bluetooth e dispositivi > Mouse > Velocità
242. **[F]** "Invertire i tasti del mouse (mancino)" → Mouse > Pulsante principale
243. **[F]** "Il doppio clic non funziona bene" → velocità del doppio clic in main.cpl
244. **[F]** "Esce una finestra se premo Shift tante volte" → Tasti permanenti: disattivarli
245. **[M]** "I tasti F fanno altre cose (volume, luminosità)" → tasto Fn Lock o impostazione nel BIOS
246. **[M]** "Aggiungere la tastiera di un'altra lingua" → Ora e lingua > Lingua > Aggiungi lingua
247. **[M]** "Togliere le lingue in più dalla tastiera" → rimuovere i layout non usati
248. **[M]** "Un tasto della tastiera non funziona" → tastiera virtuale per verificare, pulizia, driver
249. **[M]** "La tastiera digita da sola o ripete le lettere" → Tasti filtro, tasto incastrato
250. **[M]** "Il mouse Bluetooth si disconnette" → risparmio energia del Bluetooth, interferenze
251. **[M]** "Lo scroll del touchpad è al contrario" → Touchpad > Scorrimento > Direzione
252. **[M]** "Disattivare il touchpad quando collego il mouse" → opzione in Impostazioni > Touchpad
253. **[M]** "Gesti con tre dita sul touchpad" → Touchpad > Gesti con tre dita
254. **[M]** "Usare la tastiera virtuale" → Win+Ctrl+O
255. **[M]** "La tastiera del portatile non va, quella USB sì" → driver, Gestione dispositivi
256. **[M]** "Il cursore salta mentre scrivo" → sensibilità del touchpad, ritardo del tocco
257. **[M]** "Combinazione di tasti per un programma" → tasto di scelta rapida nelle proprietà del collegamento
258. **[A]** "Rimappare i tasti" → PowerToys Keyboard Manager
259. **[A]** "Macro e tasti speciali di mouse e tastiera gaming" → software del produttore
260. **[A]** "La tastiera non funziona nemmeno al login" → driver HID, BIOS, tastiera USB alternativa
261. **[A]** "Ritardo dell'input Bluetooth" → cambiare dongle, driver del chipset, interferenze a 2,4 GHz


## Audio

262. **[F]** "Non sento niente" → volume, muto, uscita audio scelta (icona dell'altoparlante)
263. **[F]** "L'audio esce dalle casse invece che dalle cuffie" → scegliere l'uscita nel menu dell'altoparlante
264. **[F]** "Alzare o abbassare il volume" → icona dell'altoparlante o tasti del volume
265. **[F]** "Un programma è muto ma gli altri no" → Mixer volume
266. **[F]** "Il microfono non funziona" → scegliere l'ingresso giusto, controllare il tasto di muto sulle cuffie
267. **[F]** "Gli altri non mi sentono in chiamata" → muto nell'app, microfono selezionato, permessi
268. **[F]** "I suoni di Windows sono fastidiosi" → schema audio "Nessun suono"
269. **[F]** "Le cuffie Bluetooth non si collegano" → modalità di associazione, rimuoverle e riassociarle
270. **[M]** "L'audio gracchia o scatta" → driver, formato audio, miglioramenti audio disattivati
271. **[M]** "Il microfono si sente basso" → livello del microfono e amplificazione nelle proprietà
272. **[M]** "Gli altri sentono un'eco" → usare le cuffie, cancellazione dell'eco nell'app
273. **[M]** "Le cuffie Bluetooth hanno un audio brutto in chiamata" → spiegare il profilo vivavoce e la qualità mono
274. **[M]** "Non c'è nessun dispositivo di output" → riavviare il servizio Audio di Windows, reinstallare il driver
275. **[M]** "Il volume si abbassa da solo in chiamata" → Pannello audio > Comunicazioni > Non fare nulla
276. **[M]** "Audio sulla TV o sul monitor HDMI" → uscita HDMI predefinita
277. **[M]** "Il jack frontale del PC non funziona" → impostazioni del pannello audio Realtek
278. **[M]** "Usare il telefono come altoparlante o microfono" → spiegare le opzioni disponibili
279. **[M]** "Registrare l'audio" → app Registratore di suoni
280. **[M]** "Si sente un ronzio" → messa a terra, cavi, porta USB diversa
281. **[A]** "Reinstallare il driver audio" → Gestione dispositivi > Disinstalla > Riavvia [!]
282. **[A]** "Audio desincronizzato con il video" → driver, accelerazione hardware del browser
283. **[A]** "Uscita audio su due dispositivi insieme" → Stereo Mix o software dedicato
284. **[A]** "Latenza audio per la musica" → driver ASIO
285. **[A]** "Dopo l'aggiornamento l'audio non va più" → rollback del driver, driver del produttore
286. **[A]** "Sound card USB non riconosciuta" → driver, porte, alimentazione


## Wi-Fi e Internet

287. **[F]** "Non c'è internet" → controllare l'icona Wi-Fi, la modalità aereo, il router acceso
288. **[F]** "Collegarsi a una rete Wi-Fi" → icona Wi-Fi in basso a destra > scegliere la rete > password
289. **[F]** "Non trovo la password del Wi-Fi" → etichetta sotto il router, oppure dal PC già collegato
290. **[F]** "Vedere la password del Wi-Fi a cui sono collegato" → Impostazioni > Rete > Wi-Fi > Visualizza la chiave di sicurezza Wi-Fi
291. **[F]** "La modalità aereo è attiva" → disattivarla dal Centro notifiche
292. **[F]** "Il Wi-Fi è lento" → avvicinarsi al router, riavviare il router, controllare chi sta scaricando
293. **[F]** "Riavviare il router" → staccarlo, aspettare 30 secondi, riattaccarlo
294. **[F]** "Connesso ma senza internet" → riavviare PC e router, risoluzione dei problemi di rete
295. **[F]** "Collegare il PC all'hotspot del telefono" → attivare l'hotspot sul telefono e collegarsi come a un Wi-Fi
296. **[F]** "Fare un test di velocità" → sito di speed test
297. **[F]** "Dimenticare una rete Wi-Fi" → Wi-Fi > Gestisci reti note > Rimuovi
298. **[M]** "La rete non compare nell'elenco" → banda a 5 GHz non supportata, SSID nascosto, driver
299. **[M]** "Il Wi-Fi si disconnette spesso" → risparmio energia della scheda, driver, canale del router
300. **[M]** "Reimpostare la rete" → Impostazioni > Rete e Internet > Impostazioni avanzate > Reimpostazione rete
301. **[M]** "Svuotare la cache DNS" → ipconfig /flushdns
302. **[M]** "Cambiare DNS (es. 1.1.1.1 o 8.8.8.8)" → proprietà della scheda > DNS
303. **[M]** "Errore 'DNS server not responding'" → flushdns, cambiare DNS, riavviare il router
304. **[M]** "Il PC prende un indirizzo 169.254" → il DHCP non risponde: riavviare il router, ipconfig /release /renew
305. **[M]** "Conflitto di indirizzi IP" → rinnovare l'IP, togliere l'IP statico
306. **[M]** "Il cavo di rete non funziona" → cambiare cavo o porta, controllare i LED
307. **[M]** "Rete pubblica o privata?" → spiegare le differenze e cambiarla
308. **[M]** "Un sito non si apre, gli altri sì" → cache, DNS, il sito potrebbe essere giù
309. **[M]** "Errore 'La tua connessione non è privata'" → data e ora, antivirus, Wi-Fi pubblico
310. **[M]** "Il Wi-Fi dell'hotel o del treno non apre la pagina di login" → aprire un sito http qualsiasi o neverssl.com
311. **[M]** "La VPN aziendale non si collega" → credenziali, rete di casa, rimandare all'IT
312. **[M]** "Internet funziona sul telefono ma non sul PC" → driver, proxy, DNS, reset di rete
313. **[M]** "C'è un proxy impostato" → Impostazioni > Rete > Proxy: disattivarlo se non è voluto
314. **[M]** "Condividere internet dal PC" → Hotspot mobile in Impostazioni
315. **[M]** "Il Wi-Fi non arriva in tutta la casa" → ripetitore, sistema mesh, powerline
316. **[M]** "Chi è collegato al mio Wi-Fi?" → pagina del router
317. **[A]** "Reset di Winsock e TCP/IP" → netsh winsock reset, netsh int ip reset [!]
318. **[A]** "La scheda di rete è sparita" → Gestione dispositivi, driver, BIOS
319. **[A]** "Entrare nel router" → 192.168.1.1 o l'indirizzo del gateway (ipconfig)
320. **[A]** "Cambiare la password del Wi-Fi" → pannello del router [!]
321. **[A]** "Aprire una porta sul router" → port forwarding, spiegando i rischi [!]
322. **[A]** "IP statico per una stampante o un PC" → prenotazione DHCP sul router
323. **[A]** "Ping alto o lag nei giochi" → cavo, QoS, canale Wi-Fi
324. **[A]** "Diagnosticare la rete" → ping, tracert, nslookup, spiegando l'output
325. **[A]** "Aggiornare il firmware del router" → pannello del router [!]
326. **[A]** "Rete Wi-Fi separata per gli ospiti" → impostazione del router
327. **[A]** "Separare le bande da 2,4 e 5 GHz" → impostazione del router
328. **[A]** "Canale Wi-Fi congestionato" → analizzatore Wi-Fi e cambio di canale


## Bluetooth

329. **[F]** "Attivare il Bluetooth" → Centro notifiche o Impostazioni > Bluetooth e dispositivi
330. **[F]** "Collegare le cuffie Bluetooth" → Aggiungi dispositivo, con le cuffie in modalità di associazione
331. **[F]** "Collegare un altoparlante Bluetooth" → associazione, poi sceglierlo come uscita audio
332. **[F]** "Collegare il telefono via Bluetooth" → associazione da entrambi i lati
333. **[F]** "Il dispositivo Bluetooth non si vede" → modalità di associazione, distanza, batteria
334. **[M]** "Il pulsante Bluetooth è sparito" → driver, Gestione dispositivi, servizio Supporto Bluetooth
335. **[M]** "Associato ma non si collega" → rimuovere il dispositivo e associarlo di nuovo
336. **[M]** "Le cuffie si collegano ad altri dispositivi" → disconnetterle dal telefono, multipoint
337. **[M]** "Inviare file via Bluetooth" → Invia o ricevi file tramite Bluetooth (fsquirt)
338. **[M]** "Il controller della console non si collega" → driver, Xbox Accessories
339. **[M]** "Interruzioni Bluetooth con il Wi-Fi a 2,4 GHz" → spiegare l'interferenza
340. **[A]** "Bluetooth non funziona dopo un aggiornamento" → reinstallare il driver, rollback
341. **[A]** "Il dongle Bluetooth USB non va" → driver specifico, chipset compatibile
342. **[A]** "Errore 'Rimozione dispositivo non riuscita'" → registro o Gestione dispositivi con i dispositivi nascosti [!]

## Stampanti e scanner

343. **[F]** "La stampante non stampa" → è accesa? c'è carta? ha errori sul display? è collegata?
344. **[F]** "La stampante è offline" → spegnerla e riaccenderla, controllare la Wi-Fi o il cavo
345. **[F]** "Stampare un documento" → Ctrl+P
346. **[F]** "Stampa sulla stampante sbagliata" → scegliere la stampante giusta nella finestra di stampa
347. **[F]** "Stampare in bianco e nero" → Ctrl+P > Colore > Bianco e nero
348. **[F]** "Stampare fronte/retro" → Ctrl+P > Fronte-retro
349. **[F]** "Stampare solo alcune pagine" → Ctrl+P > Pagine personalizzate (es. 2-5)
350. **[F]** "Stampare più copie" → Ctrl+P > Copie
351. **[F]** "La carta si inceppa" → seguire le istruzioni del display, togliere la carta piano
352. **[F]** "Inchiostro finito / stampa sbiadita" → sostituire la cartuccia, fare la pulizia delle testine
353. **[F]** "Stampare in PDF" → Ctrl+P > Microsoft Print to PDF
354. **[F]** "Stampare una pagina web senza pubblicità" → modalità lettura o anteprima di stampa
355. **[M]** "Impostare la stampante predefinita" → Impostazioni > Stampanti > disattivare "Consenti a Windows di gestire"
356. **[M]** "Aggiungere una stampante nuova" → Impostazioni > Stampanti e scanner > Aggiungi dispositivo
357. **[M]** "Collegare la stampante al Wi-Fi" → WPS o l'app del produttore
358. **[M]** "La coda di stampa è bloccata" → annullare tutti i documenti; se non si sbloccano, riavviare lo spooler
359. **[M]** "Riavviare lo spooler di stampa" → services.msc > Spooler di stampa > Riavvia
360. **[M]** "Stampa caratteri strani" → driver sbagliato: reinstallarlo
361. **[M]** "Stampa tagliata o in scala sbagliata" → formato A4, Adatta alla pagina
362. **[M]** "Fare una scansione" → app Scanner di Windows o software del produttore
363. **[M]** "Scansione in PDF di più pagine" → app del produttore o alimentatore automatico (ADF)
364. **[M]** "Lo scanner non viene rilevato" → driver, Windows Image Acquisition (servizio WIA)
365. **[M]** "Stampare da telefono" → Mopria, AirPrint, app del produttore
366. **[M]** "Stampare una foto" → app Foto > Stampa, tipo di carta fotografica
367. **[M]** "La stampante chiede di aggiornare il firmware" → spiegare il rischio di blocco delle cartucce compatibili
368. **[M]** "Condividere la stampante in casa" → stampante di rete o condivisione da PC
369. **[M]** "Stampare etichette o buste" → Word > Lettere > Etichette/Buste
370. **[M]** "Errore 'Driver non disponibile'" → reinstallare il driver
371. **[A]** "Rimuovere completamente un driver di stampa" → printmanagement.msc / Proprietà server di stampa [!]
372. **[A]** "La stampante di rete cambia IP" → prenotazione DHCP o IP statico
373. **[A]** "Errore 0x0000011b / 0x00000709" → aggiornamenti e registro, rimandare all'IT in azienda [!]
374. **[A]** "Scansione verso una cartella di rete" → condivisione SMB e credenziali [!]
375. **[A]** "Scansione verso email" → configurazione SMTP della multifunzione


## USB, chiavette e dischi esterni

376. **[F]** "La chiavetta non si vede" → cambiare porta, controllare in Esplora file > Questo PC
377. **[F]** "Rimuovere la chiavetta in sicurezza" → icona "Rimozione sicura dell'hardware"
378. **[F]** "Copiare file sulla chiavetta" → trascinare oppure tasto destro > Invia a
379. **[F]** "Non riesco a copiare un file grande sulla chiavetta" → limite di 4 GB del FAT32: formattarla in exFAT [!]
380. **[F]** "Il disco esterno non si accende" → cavo, alimentatore, porta USB
381. **[M]** "Formattare una chiavetta" → tasto destro > Formatta, scegliendo exFAT o NTFS [!]
382. **[M]** "Il PC chiede di formattare il disco" → NON formattare; controllare con chkdsk o strumenti di recupero [!]
383. **[M]** "La chiavetta è protetta da scrittura" → levetta fisica, diskpart attributes [!]
384. **[M]** "Il disco esterno è lento" → porta USB 2.0 contro 3.0, cavo
385. **[M]** "La chiavetta non ha una lettera di unità" → Gestione disco > Cambia lettera
386. **[M]** "Il disco esterno non compare in Esplora file" → Gestione disco > inizializzare o assegnare una lettera [!]
387. **[M]** "I file della chiavetta sono diventati collegamenti" → virus delle chiavette: scansione e recupero degli attributi [!]
388. **[M]** "Il disco esterno funziona sul Mac ma non su Windows" → formato APFS/HFS+: exFAT per entrambi
389. **[M]** "Le porte USB non funzionano" → driver USB, risparmio energia, hub
390. **[M]** "Messaggio 'Dispositivo USB non riconosciuto'" → altra porta, altro cavo, driver
391. **[M]** "Creare una chiavetta con Windows" → Media Creation Tool [!]
392. **[M]** "Scheda SD non letta" → lettore, adattatore, levetta di blocco
393. **[A]** "Recuperare file da un disco danneggiato" → Recuva, PhotoRec, servizi professionali [!]
394. **[A]** "Il disco esterno fa click" → guasto meccanico: smettere di usarlo e rivolgersi al recupero dati [!]
395. **[A]** "Crittografare la chiavetta" → BitLocker To Go
396. **[A]** "Partizione RAW" → chkdsk, TestDisk [!]
397. **[A]** "Bloccare l'uso delle chiavette" → criteri di gruppo [!]
398. **[A]** "Creare una chiavetta multiboot" → Ventoy, Rufus


## File, cartelle ed Esplora file

399. **[F]** "Aprire Esplora file" → Win+E
400. **[F]** "Non trovo un file" → ricerca in Esplora file, file recenti, cartella Download
401. **[F]** "Dove finiscono i file scaricati?" → cartella Download
402. **[F]** "Creare una cartella" → tasto destro > Nuovo > Cartella, oppure Ctrl+Shift+N
403. **[F]** "Rinominare un file" → selezionarlo e premere F2
404. **[F]** "Cancellare un file" → tasto Canc; finisce nel Cestino
405. **[F]** "Recuperare un file cancellato" → Cestino > Ripristina
406. **[F]** "Copiare o spostare un file" → Ctrl+C / Ctrl+X, poi Ctrl+V
407. **[F]** "Selezionare più file" → Ctrl+clic o Shift+clic
408. **[F]** "Ordinare i file per data" → Visualizza > Ordina per > Data modifica
409. **[F]** "Vedere le anteprime delle foto" → Visualizza > Icone grandi
410. **[F]** "Aprire un file ZIP" → doppio clic, oppure tasto destro > Estrai tutto
411. **[F]** "Comprimere file in uno ZIP" → tasto destro > Comprimi in file ZIP
412. **[F]** "Mettere una cartella nei preferiti" → Aggiungi ad Accesso rapido
413. **[F]** "Vedere quanto è grande una cartella" → tasto destro > Proprietà
414. **[F]** "Inviare un file per email" → tasto destro > Condividi, oppure allegarlo dalla mail
415. **[F]** "Aprire un file RAR o 7z" → Windows 11 recenti lo fanno da soli, altrimenti 7-Zip
416. **[F]** "Il file non si apre" → estensione sconosciuta: trovare il programma giusto
417. **[F]** "Salvare un file sul desktop" → nella finestra Salva con nome scegliere Desktop
418. **[M]** "Ho salvato un file e non so dove" → File recenti nell'app, ricerca per nome e data
419. **[M]** "Recuperare una versione precedente di un file" → Proprietà > Versioni precedenti, oppure cronologia OneDrive
420. **[M]** "Il file è stato cancellato dal Cestino" → Windows File Recovery, Recuva [!]
421. **[M]** "Errore 'Accesso negato'" → permessi, file in uso, proprietario [!]
422. **[M]** "Errore 'Il file è aperto in un altro programma'" → chiudere il programma o riavviare
423. **[M]** "Il nome o il percorso è troppo lungo" → accorciare la cartella, abilitare i percorsi lunghi
424. **[M]** "Rinominare tanti file insieme" → selezionare e premere F2, oppure PowerToys PowerRename
425. **[M]** "Cercare dentro il contenuto dei file" → opzioni di ricerca, indicizzazione del contenuto
426. **[M]** "Convertire un file (es. HEIC in JPG)" → app Foto, estensione HEIF o convertitore
427. **[M]** "Collegare una cartella di rete" → Mappa unità di rete
428. **[M]** "Condividere una cartella con un altro PC di casa" → condivisione avanzata [!]
429. **[M]** "Cambiare l'icona di una cartella" → Proprietà > Personalizza
430. **[M]** "Proteggere una cartella con password" → ZIP con password (7-Zip) o BitLocker
431. **[M]** "File con estensione doppia (.pdf.exe)" → possibile malware: non aprirlo [!]
432. **[M]** "Organizzare foto e documenti" → struttura di cartelle per anno o argomento
433. **[M]** "Esplora file si blocca" → svuotare la cronologia, controllare le estensioni della shell
434. **[M]** "Le anteprime non si vedono" → opzioni cartella, cache delle miniature
435. **[M]** "Il nome del file ha caratteri strani" → caratteri non validi o encoding
436. **[A]** "Prendere possesso di una cartella" → Proprietà > Sicurezza > Avanzate > Proprietario [!]
437. **[A]** "Errore di CRC durante la copia" → disco danneggiato, chkdsk [!]
438. **[A]** "Sincronizzare due cartelle" → robocopy /MIR, spiegando i rischi [!]
439. **[A]** "Copiare tanti file in modo affidabile" → robocopy
440. **[A]** "Trovare cosa tiene bloccato un file" → Resource Monitor o Process Explorer
441. **[A]** "Cancellare un file in modo sicuro" → cipher /w, SDelete [!]
442. **[A]** "Calcolare l'hash di un file" → Get-FileHash in PowerShell
443. **[A]** "Recuperare file da un PC che non si avvia" → chiavetta live o smontaggio del disco [!]


## OneDrive, cloud e backup

444. **[F]** "Cos'è OneDrive?" → spiegare il cloud in modo semplice
445. **[F]** "Le mie foto sono sul cloud?" → controllare le icone di stato (nuvola, spunta verde)
446. **[F]** "Accedere a OneDrive dal browser" → onedrive.live.com
447. **[F]** "Condividere un file con un link" → tasto destro > Condividi > Copia collegamento
448. **[F]** "OneDrive mi dice che lo spazio è pieno" → piano da 5 GB: liberare spazio o abbonarsi
449. **[M]** "OneDrive non sincronizza" → mettere in pausa e riprendere, riavviare, nomi di file non validi
450. **[M]** "Ho cancellato un file da OneDrive" → Cestino di OneDrive online
451. **[M]** "Smettere di sincronizzare Desktop e Documenti" → OneDrive > Impostazioni > Gestisci backup [!]
452. **[M]** "I file sono spariti dal Desktop" → controllare la cartella OneDrive\Desktop
453. **[M]** "Conflitto di file (copia con il nome del PC)" → spiegare e unire le versioni
454. **[M]** "File sempre disponibile offline" → tasto destro > Mantieni sempre su questo dispositivo
455. **[M]** "Sincronizzare Google Drive" → app Google Drive per desktop
456. **[M]** "Fare un backup su un disco esterno" → Cronologia file o copia manuale
457. **[M]** "Attivare la Cronologia file" → Pannello di controllo > Cronologia file
458. **[M]** "Fare il backup delle foto del telefono" → Google Foto, iCloud, OneDrive per il telefono
459. **[M]** "Trasferire i file su un PC nuovo" → disco esterno, OneDrive, app Windows Backup
460. **[M]** "Regola del backup 3-2-1" → spiegare 3 copie, 2 supporti, 1 fuori casa
461. **[M]** "Scollegare OneDrive senza perdere file" → procedura sicura [!]
462. **[A]** "Fare un'immagine completa del sistema" → Macrium Reflect o Veeam Agent
463. **[A]** "Ripristinare da un backup" → procedura guidata [!]
464. **[A]** "Il backup automatico non parte" → Utilità di pianificazione, log
465. **[A]** "Backup su NAS" → condivisione di rete, credenziali, pianificazione
466. **[A]** "Togliere completamente OneDrive" → disinstallare e ripristinare i percorsi delle cartelle [!]
467. **[A]** "Controllare che il backup funzioni davvero" → test di ripristino
468. **[A]** "Ripristinare OneDrive" → onedrive.exe /reset


## Windows Update

469. **[F]** "Aggiornare Windows" → Impostazioni > Windows Update > Verifica disponibilità aggiornamenti
470. **[F]** "Mi chiede di riavviare per aggiornare" → salvare il lavoro e riavviare
471. **[F]** "Gli aggiornamenti partono mentre lavoro" → impostare l'orario di attività
472. **[F]** "Rimandare un aggiornamento" → Sospendi aggiornamenti
473. **[F]** "Quale versione di Windows ho?" → Win+R > winver
474. **[M]** "L'aggiornamento è bloccato a una percentuale" → aspettare, poi risoluzione problemi di Windows Update
475. **[M]** "L'aggiornamento non si installa (errore 0x8...)" → cercare il codice, risoluzione problemi, spazio libero
476. **[M]** "Disinstallare un aggiornamento che ha creato problemi" → Cronologia aggiornamenti > Disinstalla aggiornamenti [!]
477. **[M]** "Windows 10 non è più supportato, cosa faccio?" → spiegare la fine del supporto (ottobre 2025), il passaggio a Windows 11, gli ESU
478. **[M]** "Il PC non è compatibile con Windows 11" → app Controllo integrità PC, TPM e CPU
479. **[M]** "Aggiornamenti dei driver opzionali" → Windows Update > Opzioni avanzate > Aggiornamenti facoltativi
480. **[M]** "Spazio insufficiente per aggiornare" → liberare spazio o usare un disco esterno temporaneo
481. **[M]** "Aggiornare tutti i programmi" → winget upgrade --all
482. **[A]** "Reset dei componenti di Windows Update" → fermare i servizi, rinominare SoftwareDistribution e catroot2 [!]
483. **[A]** "Installare un aggiornamento manualmente" → Microsoft Update Catalog
484. **[A]** "Aggiornamento in place per riparare Windows" → setup dalla ISO, mantenendo file e app [!]
485. **[A]** "Bloccare un aggiornamento di un driver" → criteri di gruppo, wushowhide [!]
486. **[A]** "Attivare il TPM o il Secure Boot per Windows 11" → BIOS [!]
487. **[A]** "Leggere il log di Windows Update" → Get-WindowsUpdateLog


## Installare e disinstallare programmi

488. **[F]** "Installare un programma" → scaricarlo dal sito ufficiale o dal Microsoft Store
489. **[F]** "Disinstallare un programma" → Impostazioni > App > App installate > Disinstalla
490. **[F]** "Aprire il Microsoft Store" → cercare "Store" nel menu Start
491. **[F]** "Trovare un programma installato" → menu Start > Tutte le app, oppure la ricerca
492. **[F]** "Installare WhatsApp sul PC" → Microsoft Store
493. **[F]** "Installare Chrome / Firefox" → sito ufficiale
494. **[F]** "Installare un lettore PDF" → Edge legge già i PDF; in alternativa Acrobat Reader
495. **[F]** "Installare VLC per i video" → videolan.org o Store
496. **[F]** "Installare Zoom/Teams" → sito ufficiale
497. **[F]** "Ho scaricato un programma ma non so aprirlo" → cartella Download, doppio clic sul file .exe o .msi
498. **[M]** "Mi chiede la password di amministratore" → spiegare il controllo account utente (UAC)
499. **[M]** "Errore 'Questa app non può essere eseguita nel PC'" → versione a 32/64 bit o ARM sbagliata
500. **[M]** "SmartScreen blocca il programma" → verificare la fonte prima di "Esegui comunque" [!]
501. **[M]** "Il programma non si disinstalla" → programma di disinstallazione del produttore, risoluzione problemi Microsoft
502. **[M]** "Il programma vecchio non funziona su Windows 11" → modalità compatibilità
503. **[M]** "Installato insieme ad altri programmi indesiderati" → disinstallarli, attenzione alle caselle preselezionate
504. **[M]** "Il Microsoft Store non scarica" → wsreset.exe, data e ora, account
505. **[M]** "Manca una DLL (MSVCP140.dll, VCRUNTIME)" → installare i Visual C++ Redistributable
506. **[M]** "Manca .NET Framework" → Funzionalità di Windows o il sito Microsoft
507. **[M]** "Installare con winget" → winget search / winget install
508. **[M]** "Un'app dello Store non si apre" → Impostazioni app > Ripristina / Reimposta
509. **[M]** "Un programma parte all'avvio e non lo voglio" → App di avvio
510. **[M]** "Riparare Office" → App > Microsoft 365 > Modifica > Ripristino rapido o online
511. **[A]** "Installare programmi senza diritti di amministratore" → versioni portable, rimandare all'IT
512. **[A]** "Il programma crasha subito" → Visualizzatore eventi, reinstallazione pulita, dipendenze
513. **[A]** "Rimuovere residui di programmi" → cartelle AppData e ProgramData, registro [!]
514. **[A]** "Eseguire un programma in sandbox" → Windows Sandbox
515. **[A]** "Usare app Android o Linux" → WSL; spiegare che il sottosistema Android è stato dismesso
516. **[A]** "Macchina virtuale" → Hyper-V o VirtualBox
517. **[A]** "Programma con licenza da trasferire su un PC nuovo" → disattivare la licenza sul vecchio PC

## Browser e navigazione

518. **[F]** "Aprire una nuova scheda" → Ctrl+T
519. **[F]** "Riaprire la scheda chiusa per sbaglio" → Ctrl+Shift+T
520. **[F]** "Salvare un sito nei preferiti" → Ctrl+D
521. **[F]** "Trovare una parola nella pagina" → Ctrl+F
522. **[F]** "Tornare indietro" → Alt+freccia sinistra
523. **[F]** "Ricaricare la pagina" → F5; Ctrl+F5 per forzare
524. **[F]** "Navigare in incognito" → Ctrl+Shift+N (Chrome/Edge)
525. **[F]** "Cambiare la pagina iniziale" → Impostazioni del browser > All'avvio
526. **[F]** "Scaricare un file da un sito" → pulsante di download, Ctrl+J per vedere i download
527. **[F]** "Dove sono finiti i download?" → Ctrl+J
528. **[F]** "Mettere a schermo intero" → F11
529. **[F]** "Tradurre una pagina" → tasto destro > Traduci
530. **[F]** "Leggere ad alta voce una pagina" → Edge > Leggi ad alta voce
531. **[F]** "Bloccare le notifiche dei siti" → Impostazioni sito > Notifiche > Blocca
532. **[F]** "Cancellare la cronologia" → Ctrl+Shift+Canc
533. **[F]** "Il sito chiede i cookie" → spiegare il banner dei cookie
534. **[M]** "Il motore di ricerca è cambiato da solo" → adware o estensione: ripristinare le impostazioni del browser
535. **[M]** "Si aprono pagine pubblicitarie da sole" → estensioni malevole, notifiche consentite, scansione
536. **[M]** "Notifiche di virus finti nell'angolo dello schermo" → revocare il permesso di notifica al sito
537. **[M]** "Il browser è lentissimo" → estensioni, cache, accelerazione hardware
538. **[M]** "Gestire le estensioni" → chrome://extensions o edge://extensions
539. **[M]** "Importare i preferiti da un altro browser" → Impostazioni > Importa dati
540. **[M]** "Sincronizzare il browser tra PC e telefono" → accesso con l'account Google o Microsoft
541. **[M]** "Esportare le password salvate" → Gestione password > Esporta [!]
542. **[M]** "Errore 'ERR_CONNECTION_REFUSED/TIMED_OUT'" → rete, proxy, firewall
543. **[M]** "Il video non parte" → aggiornare il browser, accelerazione hardware, estensioni
544. **[M]** "Il sito della banca non funziona" → browser aggiornato, blocchi popup, cache
545. **[M]** "Consentire i popup per un sito" → impostazioni del sito
546. **[M]** "Fare uno screenshot di una pagina intera" → Edge: Acquisizione web; Chrome: strumenti per sviluppatori
547. **[M]** "Salvare una pagina come PDF" → Ctrl+P > Salva come PDF
548. **[M]** "Sito accessibile solo con Internet Explorer" → Edge in modalità IE
549. **[M]** "Togliere la barra di ricerca di altri siti" → disinstallare la toolbar
550. **[M]** "Bloccare la pubblicità" → uBlock Origin o simili
551. **[M]** "Profili diversi per lavoro e personale" → profili del browser
552. **[M]** "Il browser non salva le password" → impostazioni di Gestione password
553. **[M]** "Svuotare la cache di un solo sito" → icona del lucchetto > Impostazioni sito > Cancella dati
554. **[A]** "Reset completo del browser" → Impostazioni > Ripristina impostazioni [!]
555. **[A]** "Il browser è gestito dalla tua organizzazione (su un PC di casa)" → policy nel registro, possibile adware [!]
556. **[A]** "Errore di certificato su tutti i siti" → antivirus con ispezione HTTPS, proxy, malware [!]
557. **[A]** "Consumo di RAM del browser" → Gestione attività del browser (Shift+Esc)


## Email e Outlook

558. **[F]** "Scrivere una nuova mail" → pulsante Nuova mail
559. **[F]** "Allegare un file" → icona della graffetta o trascinamento
560. **[F]** "Rispondere a tutti" → Rispondi a tutti
561. **[F]** "Inoltrare una mail" → Inoltra
562. **[F]** "Cercare una mail" → barra di ricerca (mittente, parola, data)
563. **[F]** "Una mail è finita nello spam" → cartella Posta indesiderata > Non è posta indesiderata
564. **[F]** "Cancellare tante mail insieme" → Ctrl+A o Shift+clic, poi Canc
565. **[F]** "Aprire un allegato" → doppio clic; attenzione agli allegati sospetti
566. **[F]** "Salvare un allegato" → Salva con nome
567. **[F]** "Aggiungere una firma" → Impostazioni > Firme
568. **[F]** "Segnare come letta o non letta" → tasto destro > Segna come letto
569. **[F]** "Mettere una mail tra i contrassegnati" → icona della bandierina
570. **[M]** "Outlook chiede sempre la password" → Gestione credenziali, autenticazione moderna, profilo
571. **[M]** "Outlook non riceve le mail" → modalità offline, connessione, regole, cartelle
572. **[M]** "Le mail restano nella Posta in uscita" → allegato troppo grande, connessione, SMTP
573. **[M]** "L'allegato è troppo grande" → link di OneDrive o WeTransfer
574. **[M]** "La casella è piena" → svuotare Posta eliminata, allegati grandi, archivio
575. **[M]** "Risposta automatica per le ferie" → File > Risposte automatiche
576. **[M]** "Creare una regola per spostare le mail" → Regole > Crea regola
577. **[M]** "Configurare la mail Gmail o Libero in Outlook" → aggiunta account, password per app se serve
578. **[M]** "Nuovo Outlook contro Outlook classico" → spiegare le differenze e come passare dall'uno all'altro
579. **[M]** "Ripristinare una mail cancellata" → Posta eliminata, poi Ripristina elementi eliminati
580. **[M]** "Condividere il calendario" → Calendario > Condividi
581. **[M]** "Creare un appuntamento o una riunione" → Calendario > Nuovo evento
582. **[M]** "La ricerca in Outlook non trova niente" → ricostruire l'indice
583. **[M]** "Le mail arrivano ma non le notifiche" → notifiche di Windows e di Outlook
584. **[M]** "Allegato winmail.dat" → formato RTF di Outlook: impostare l'HTML
585. **[M]** "Mail da un mittente sconosciuto con un allegato" → non aprirlo, verificarlo [!]
586. **[M]** "Bloccare un mittente" → Posta indesiderata > Blocca mittente
587. **[M]** "Salvare una mail in PDF" → Stampa > Microsoft Print to PDF
588. **[M]** "Il PEC non funziona" → impostazioni IMAP/SMTP del provider PEC
589. **[A]** "Il file PST è corrotto" → scanpst.exe [!]
590. **[A]** "Il file OST è enorme o corrotto" → ricrearlo [!]
591. **[A]** "Ricreare il profilo di Outlook" → Pannello di controllo > Posta > Mostra profili [!]
592. **[A]** "Outlook si apre solo in modalità provvisoria" → outlook.exe /safe, disattivare i componenti aggiuntivi
593. **[A]** "Importare o esportare un PST" → File > Apri ed esporta > Importa/Esporta
594. **[A]** "Leggere le intestazioni per capire se una mail è phishing" → Proprietà > Intestazioni Internet
595. **[A]** "Migrare la posta su un nuovo PC" → PST, IMAP, account Exchange
596. **[A]** "Una casella condivisa non compare" → automapping, rimandare all'IT


## Word

597. **[F]** "Salvare un documento" → Ctrl+S
598. **[F]** "Salvare con un altro nome" → F12
599. **[F]** "Mettere il grassetto" → Ctrl+B (Ctrl+G in italiano su alcune versioni)
600. **[F]** "Cambiare il carattere o la dimensione" → scheda Home
601. **[F]** "Centrare il testo" → Ctrl+E
602. **[F]** "Inserire un'immagine" → Inserisci > Immagini
603. **[F]** "Fare un elenco puntato" → Home > Elenchi puntati
604. **[F]** "Controllare l'ortografia" → F7
605. **[F]** "Contare le parole" → barra di stato o Revisione > Conteggio parole
606. **[F]** "Salvare in PDF" → File > Salva con nome > PDF
607. **[F]** "Inserire una tabella" → Inserisci > Tabella
608. **[F]** "Andare a pagina nuova" → Ctrl+Invio
609. **[F]** "Mettere i numeri di pagina" → Inserisci > Numero di pagina
610. **[F]** "Il documento è in sola lettura" → Abilita modifica, file scaricato da internet, permessi
611. **[M]** "Ho chiuso senza salvare" → File > Informazioni > Gestisci documento > Recupera documenti non salvati
612. **[M]** "Attivare il salvataggio automatico" → salvare su OneDrive e attivare l'interruttore
613. **[M]** "La formattazione si sballa" → mostrare i caratteri nascosti (Ctrl+Shift+8), usare gli stili
614. **[M]** "Fare un indice automatico" → stili Titolo 1/2 > Riferimenti > Sommario
615. **[M]** "Intestazione diversa sulla prima pagina" → Prima pagina diversa
616. **[M]** "Orientamento orizzontale per una sola pagina" → interruzioni di sezione
617. **[M]** "Togliere una pagina bianca alla fine" → cancellare il paragrafo vuoto o ridurne la dimensione
618. **[M]** "Tracciare le modifiche" → Revisione > Revisioni
619. **[M]** "Fare una stampa unione" → Lettere > Stampa unione
620. **[M]** "Convertire un PDF in Word" → aprire il PDF con Word
621. **[M]** "Le immagini si spostano da sole" → disposizione del testo, ancoraggio
622. **[M]** "Inserire caratteri speciali" → Inserisci > Simbolo
623. **[M]** "Dettare il testo" → Home > Detta, oppure Win+H
624. **[M]** "Interlinea troppo grande" → Paragrafo > Interlinea e spaziatura
625. **[A]** "Word si blocca all'apertura" → winword /safe, componenti aggiuntivi, ripristino di Office
626. **[A]** "Recuperare un documento corrotto" → Apri e ripristina [!]
627. **[A]** "Macro e documenti .docm" → spiegare i rischi delle macro [!]
628. **[A]** "Bibliografia e citazioni" → Riferimenti > Citazioni
629. **[A]** "Proteggere il documento con una password" → File > Informazioni > Proteggi documento


## Excel

630. **[F]** "Fare una somma" → =SOMMA(A1:A10) oppure Somma automatica (Alt+=)
631. **[F]** "Allargare una colonna" → doppio clic sul bordo dell'intestazione
632. **[F]** "Bloccare la prima riga" → Visualizza > Blocca riquadri > Blocca riga superiore
633. **[F]** "Ordinare i dati" → Dati > Ordina
634. **[F]** "Mettere i filtri" → Ctrl+Shift+L
635. **[F]** "Formattare come euro" → Home > Formato numero > Valuta
636. **[F]** "Vedo ##### nella cella" → colonna troppo stretta
637. **[F]** "Fare un grafico" → selezionare i dati > Inserisci > Grafico
638. **[F]** "Aggiungere un foglio" → il + in basso
639. **[F]** "Andare a capo dentro una cella" → Alt+Invio
640. **[F]** "Stampare il foglio in una pagina" → Layout di pagina > Adatta a 1 pagina
641. **[M]** "La formula non si aggiorna" → Formule > Opzioni di calcolo > Automatico
642. **[M]** "La formula appare come testo" → cella formattata come testo, apostrofo davanti
643. **[M]** "Errore #DIV/0!, #N/D, #VALORE!" → spiegare l'errore e usare SE.ERRORE
644. **[M]** "Usare CERCA.VERT / CERCA.X" → spiegazione con un esempio
645. **[M]** "Le date sono sbagliate (giorno e mese invertiti)" → impostazioni internazionali, Testo in colonne
646. **[M]** "Importare un CSV con le colonne giuste" → Dati > Da testo/CSV, scegliendo il separatore
647. **[M]** "Togliere i duplicati" → Dati > Rimuovi duplicati
648. **[M]** "Formattazione condizionale" → Home > Formattazione condizionale
649. **[M]** "Tabella pivot" → Inserisci > Tabella pivot
650. **[M]** "Proteggere un foglio" → Revisione > Proteggi foglio
651. **[M]** "Unire due celle" → Unisci e allinea al centro, oppure CONCAT per unire il testo
652. **[M]** "Riferimenti assoluti con il $" → spiegare F4
653. **[M]** "Calcolare la percentuale" → =A1/B1 con formato percentuale
654. **[M]** "Contare le celle con un valore" → CONTA.SE
655. **[M]** "Dividere nome e cognome" → Testo in colonne o Anteprima suggerimenti (Ctrl+E)
656. **[M]** "Il file è lentissimo" → formule volatili, formattazione su righe infinite
657. **[M]** "Elenco a discesa in una cella" → Dati > Convalida dati > Elenco
658. **[A]** "Macro e VBA" → registrazione di macro, spiegando i rischi [!]
659. **[A]** "Collegamenti esterni rotti" → Dati > Modifica collegamenti
660. **[A]** "Power Query per unire più file" → Dati > Recupera dati > Da cartella
661. **[A]** "Formule matriciali dinamiche (FILTRO, UNICI)" → spiegazione con esempi
662. **[A]** "Recuperare un file Excel corrotto" → Apri e ripristina [!]
663. **[A]** "Riferimento circolare" → Formule > Controllo errori > Riferimenti circolari


## PowerPoint, PDF e altri documenti

664. **[F]** "Fare una presentazione" → PowerPoint > Nuova presentazione
665. **[F]** "Avviare la presentazione" → F5
666. **[F]** "Aggiungere una slide" → Ctrl+M
667. **[F]** "Aprire un PDF" → doppio clic (Edge o Acrobat)
668. **[F]** "Firmare un PDF" → Edge > Disegna, oppure Acrobat > Compila e firma
669. **[F]** "Compilare un modulo PDF" → Edge o Acrobat Reader
670. **[M]** "Unire più PDF" → Acrobat, PDF24 (locale), Stampa in PDF
671. **[M]** "Dividere un PDF" → Stampa in PDF con un intervallo di pagine
672. **[M]** "Comprimere un PDF troppo grande" → PDF24, esportazione con qualità ridotta
673. **[M]** "Modificare il testo di un PDF" → Word o un editor PDF
674. **[M]** "Convertire una foto in PDF" → Stampa > Microsoft Print to PDF
675. **[M]** "Ruotare le pagine di un PDF" → Edge o Acrobat > Ruota
676. **[M]** "Esportare un PowerPoint in video o PDF" → File > Esporta
677. **[M]** "Aprire un file .odt o .ods" → Word/Excel o LibreOffice
678. **[M]** "Aprire un file .p7m (firma digitale)" → software di firma (es. Dike, ArubaSign)
679. **[M]** "Aprire un file .eml o .msg" → Outlook o un visualizzatore
680. **[M]** "Leggere un PDF scansionato (OCR)" → Word, OneNote o OCR di PDF24
681. **[A]** "Togliere la password da un PDF di cui ho il diritto" → strumento con password nota [!]
682. **[A]** "Firma digitale con smart card o CNS" → lettore, driver e software di firma


## Videochiamate e comunicazione

683. **[F]** "Partecipare a una riunione Teams/Zoom/Meet" → aprire il link dell'invito
684. **[F]** "Attivare o disattivare il microfono" → icona del microfono (Ctrl+Shift+M in Teams)
685. **[F]** "Accendere la webcam" → icona della videocamera
686. **[F]** "Condividere lo schermo" → pulsante Condividi
687. **[F]** "Sfocare lo sfondo" → effetti di sfondo
688. **[F]** "La webcam è nera" → coperchio fisico, tasto webcam della tastiera, un'altra app la sta usando
689. **[F]** "Usare WhatsApp sul PC" → WhatsApp Desktop, collegamento con il QR code
690. **[M]** "Teams non vede il microfono o la webcam" → Impostazioni dispositivi, permessi di privacy di Windows
691. **[M]** "Consentire alle app di usare la fotocamera" → Privacy e sicurezza > Fotocamera
692. **[M]** "Condivido lo schermo ma gli altri vedono nero" → condividere una finestra invece dello schermo intero, accelerazione hardware
693. **[M]** "Si sente l'audio del PC quando condivido lo schermo" → opzione Includi audio del computer
694. **[M]** "Audio o video a scatti in chiamata" → rete, chiudere i download, disattivare il video
695. **[M]** "Svuotare la cache di Teams" → chiudere Teams e cancellare la cartella cache
696. **[M]** "Registrare una riunione" → funzione Registra (con permessi e consenso)
697. **[M]** "Videochiamata dalla TV" → collegare il PC alla TV
698. **[M]** "Usare il telefono come webcam" → Collegamento al telefono / Fotocamera di Phone Link
699. **[A]** "Webcam non rilevata in Gestione dispositivi" → driver, BIOS, privacy hardware
700. **[A]** "Teams non si avvia" → reinstallazione pulita, cache, account
701. **[A]** "Bandwidth insufficiente per le videochiamate" → QoS sul router, cavo


## Telefono e PC

702. **[F]** "Passare le foto dal telefono al PC" → cavo USB > Trasferimento file, oppure app Foto > Importa
703. **[F]** "Il PC non vede il telefono via cavo" → sbloccare il telefono, scegliere Trasferimento file, cambiare cavo
704. **[F]** "Inviare un file dal PC al telefono" → WhatsApp a se stessi, Condivisione nelle vicinanze, Phone Link
705. **[M]** "Collegare il telefono a Windows (Collegamento al telefono)" → app Collegamento al telefono
706. **[M]** "Leggere gli SMS dal PC" → Collegamento al telefono
707. **[M]** "iPhone collegato al PC: trasferire le foto" → app Foto, autorizzare il PC sul telefono
708. **[M]** "Le foto dell'iPhone sono in HEIC" → estensione HEIF o impostazione "Più compatibile" sull'iPhone
709. **[M]** "Fare il backup dell'iPhone sul PC" → app Dispositivi Apple / iTunes
710. **[M]** "Condivisione nelle vicinanze" → Impostazioni > Sistema > Condivisione nelle vicinanze
711. **[M]** "Caricare il telefono dal PC" → porte USB, ricarica lenta
712. **[A]** "Il telefono Android non compare come dispositivo MTP" → driver MTP, debug USB
713. **[A]** "Trasferire tante foto mantenendo la data" → strumenti che mantengono i metadati EXIF


## Foto, video e multimedia

714. **[F]** "Aprire le foto" → app Foto
715. **[F]** "Ritagliare una foto" → Foto > Modifica > Ritaglia
716. **[F]** "Ruotare una foto" → Ctrl+R in Foto
717. **[F]** "Guardare un video che non si apre" → VLC
718. **[F]** "Fare uno screenshot" → Win+Shift+S, oppure Stamp
719. **[F]** "Dove finiscono gli screenshot?" → Immagini\Screenshot
720. **[F]** "Registrare lo schermo" → Strumento di cattura > Registra
721. **[F]** "Ridimensionare una foto per mandarla via mail" → Foto > Ridimensiona, oppure PowerToys
722. **[M]** "Montare un video semplice" → Clipchamp
723. **[M]** "Comprimere un video" → HandBrake, Clipchamp
724. **[M]** "Convertire un video" → HandBrake, VLC
725. **[M]** "Togliere lo sfondo da una foto" → Paint (Rimuovi sfondo), Foto
726. **[M]** "Masterizzare un CD/DVD" → Esplora file o ImgBurn
727. **[M]** "Ascoltare la radio o la musica sul PC" → app o browser
728. **[M]** "Le foto sono ordinate male per data" → data di acquisizione contro data del file
729. **[M]** "Fare una presentazione di foto" → Clipchamp o Foto
730. **[M]** "Codec mancante (HEVC)" → estensione dallo Store
731. **[A]** "Il video non si sente (codec audio)" → VLC, codec AC3/DTS
732. **[A]** "Recuperare foto cancellate dalla scheda SD" → PhotoRec [!]
733. **[A]** "Ridurre il rumore nelle registrazioni" → Audacity

## Sicurezza, truffe e antivirus

734. **[F]** "Mi è arrivata una mail strana, è una truffa?" → mittente, link, urgenza, errori, richieste di dati
735. **[F]** "SMS della banca o del corriere con un link" → non cliccare, verificare sull'app ufficiale [!]
736. **[F]** "Una pagina dice che ho un virus e di chiamare un numero" → è una truffa: chiudere il browser (Alt+F4 o Gestione attività) e non chiamare [!]
737. **[F]** "Mi ha chiamato 'Microsoft' per un problema al PC" → è una truffa: riattaccare [!]
738. **[F]** "È sicuro questo sito?" → dominio, recensioni, HTTPS non basta
739. **[F]** "Fare una scansione antivirus" → Sicurezza di Windows > Protezione da virus e minacce > Analisi veloce
740. **[F]** "Ho un antivirus?" → Sicurezza di Windows: Defender è incluso
741. **[F]** "Non cliccare sui link sospetti" → spiegare come passare sopra il link per vedere l'indirizzo vero
742. **[F]** "Ho cliccato su un link sospetto" → chiudere la pagina, non inserire dati, fare una scansione, cambiare le password se li ho inseriti [!]
743. **[M]** "Ho dato i dati della carta su un sito falso" → chiamare subito la banca per bloccare la carta [!]
744. **[M]** "Ho dato l'accesso remoto a uno sconosciuto" → staccare internet, disinstallare AnyDesk/TeamViewer, cambiare le password da un altro dispositivo, chiamare la banca [!]
745. **[M]** "Ho inserito la password su un sito falso" → cambiarla subito ovunque sia riutilizzata, attivare la 2FA [!]
746. **[M]** "Il mio account social manda messaggi strani" → cambiare la password, chiudere le sessioni attive
747. **[M]** "Controllare se la mia mail è finita in un data breach" → haveibeenpwned.com
748. **[M]** "Scansione offline di Microsoft Defender" → Opzioni di analisi > Analisi offline
749. **[M]** "Il PC ha popup pubblicitari dappertutto" → disinstallare i programmi sospetti, Malwarebytes
750. **[M]** "Togliere un programma sospetto" → App installate, ordinate per data di installazione
751. **[M]** "Attivare il firewall" → Sicurezza di Windows > Firewall
752. **[M]** "Il firewall blocca un programma" → consentire l'app attraverso il firewall [!]
753. **[M]** "Messaggio 'Defender ha messo in quarantena un file'" → valutare se è un falso positivo [!]
754. **[M]** "Riconoscere un finto aggiornamento" → gli aggiornamenti arrivano solo da Windows Update e dai siti ufficiali
755. **[M]** "Riconoscere un QR code truffa" → controllare il link prima di aprirlo
756. **[M]** "Fare acquisti online in sicurezza" → carte prepagate o virtuali, siti affidabili
757. **[M]** "Usare il Wi-Fi pubblico in sicurezza" → evitare la banca, usare l'hotspot del telefono o una VPN
758. **[M]** "Webcam e microfono: chi li usa?" → Privacy > Fotocamera > attività recente
759. **[M]** "Programmi crackati o attivatori KMS" → spiegare i rischi di malware [!]
760. **[M]** "Controllo dell'account utente (UAC): cosa significa" → spiegare quando dire sì
761. **[M]** "Attivare la protezione dal ransomware" → Accesso alle cartelle controllato
762. **[A]** "Il PC è stato infettato da un ransomware" → scollegare la rete, non pagare, valutare i backup, rimandare a un professionista [!]
763. **[A]** "Controllare i processi sospetti" → Autoruns, Process Explorer, controllo delle firme
764. **[A]** "Controllare le attività pianificate sospette" → Utilità di pianificazione [!]
765. **[A]** "Controllare il file hosts" → C:\Windows\System32\drivers\etc\hosts
766. **[A]** "Attivare BitLocker" → salvare prima la chiave di ripristino [!]
767. **[A]** "Un account amministratore sconosciuto sul PC" → possibile compromissione [!]
768. **[A]** "Bonificare il PC da un malware ostinato" → scansioni offline, reinstallazione pulita [!]
769. **[A]** "Attivare l'isolamento core / integrità della memoria" → Sicurezza dispositivo [!]
770. **[A]** "Leggere gli avvisi di sicurezza di Defender" → cronologia delle protezioni
771. **[A]** "Bloccare l'esecuzione da Download/AppData" → policy di Smart App Control / AppLocker [!]


## Portatili e batteria

772. **[F]** "Quanta batteria ho?" → icona della batteria
773. **[F]** "Il portatile non carica" → presa, alimentatore, connettore, LED di ricarica
774. **[F]** "Allungare la durata della batteria" → risparmio energia, luminosità più bassa
775. **[F]** "Attivare il risparmio energia" → Centro notifiche
776. **[F]** "Cosa succede se chiudo il coperchio?" → Pannello di controllo > Opzioni risparmio energia
777. **[M]** "Il portatile resta acceso con il coperchio chiuso" → impostare "Sospendi" o "Non fare nulla"
778. **[M]** "Collegare il portatile a monitor, tastiera e mouse esterni" → dock o hub USB-C
779. **[M]** "La batteria si scarica anche da spento" → disattivare l'avvio rapido, Modern Standby
780. **[M]** "La percentuale della batteria salta" → calibrazione
781. **[M]** "Limitare la carica all'80% per allungare la vita della batteria" → software del produttore
782. **[M]** "Ricarica tramite USB-C" → potenza dell'alimentatore (W), porta compatibile con PD
783. **[M]** "Le ventole girano forte sul portatile" → profilo di prestazioni, polvere
784. **[A]** "Controllare la salute della batteria" → powercfg /batteryreport
785. **[A]** "La batteria è gonfia" → smettere di usarlo e farla sostituire subito [!]
786. **[A]** "Il portatile si spegne al 30%" → batteria degradata: sostituirla
787. **[A]** "Analizzare chi consuma la batteria" → powercfg /sleepstudy, utilizzo della batteria per app


## Data, ora, lingua e regione

788. **[F]** "L'ora è sbagliata" → Impostazioni > Ora e lingua > Imposta ora automaticamente
789. **[F]** "Il fuso orario è sbagliato" → Fuso orario automatico o manuale
790. **[F]** "Cambiare la lingua di Windows" → Ora e lingua > Lingua di visualizzazione
791. **[F]** "Mettere l'ora legale" → automatica con il fuso orario giusto
792. **[M]** "Il formato della data è all'americana" → Area geografica > Formato internazionale
793. **[M]** "Il separatore decimale è il punto invece della virgola" → formato regionale
794. **[M]** "Windows parla in un'altra lingua dopo l'installazione" → language pack
795. **[M]** "Correzione automatica in un'altra lingua" → lingua di input
796. **[A]** "L'ora non si sincronizza" → servizio Ora di Windows, w32tm /resync


## Notifiche, Start e barra delle applicazioni

797. **[F]** "Troppe notifiche" → Impostazioni > Sistema > Notifiche, disattivarle per app
798. **[F]** "Attivare 'Non disturbare'" → Centro notifiche
799. **[F]** "Vedere le notifiche perse" → clic su data e ora
800. **[F]** "Cercare un programma" → tasto Windows e scriverne il nome
801. **[F]** "Passare da una finestra all'altra" → Alt+Tab
802. **[F]** "Chiudere una finestra" → Alt+F4
803. **[F]** "Aprire il calendario dalla barra" → clic su data e ora
804. **[M]** "Il menu Start non si apre" → riavviare Esplora risorse, sfc
805. **[M]** "La ricerca del menu Start non trova le app" → ricostruire l'indice, riavviare il servizio di ricerca
806. **[M]** "Le icone nella barra delle applicazioni sono bianche o sbagliate" → ricostruire la cache delle icone
807. **[M]** "Usare i desktop virtuali" → Win+Tab > Nuovo desktop, Win+Ctrl+frecce
808. **[M]** "Nascondere le icone dell'area di notifica" → Barra delle applicazioni > Altre icone
809. **[M]** "Togliere le app consigliate dal menu Start" → Personalizzazione > Start
810. **[A]** "La barra delle applicazioni non risponde" → riavvio di Explorer, profilo, DISM/SFC


## Accessibilità

811. **[F]** "Ingrandire tutto per chi vede poco" → Ridimensionamento, dimensione del testo, Lente d'ingrandimento
812. **[F]** "Far leggere il testo al PC" → Assistente vocale (Win+Ctrl+Invio), Leggi ad alta voce
813. **[F]** "Dettare invece di scrivere" → Win+H
814. **[F]** "Sottotitoli in diretta" → Win+Ctrl+L
815. **[F]** "Puntatore del mouse più grande e colorato" → Accessibilità > Puntatore
816. **[M]** "Si è attivato l'Assistente vocale e parla" → Win+Ctrl+Invio per disattivarlo
817. **[M]** "Tasti permanenti per chi usa una mano sola" → Accessibilità > Tastiera
818. **[M]** "Contrasto elevato per daltonici o ipovedenti" → filtri colore, temi a contrasto
819. **[M]** "Controllo vocale di Windows" → Accesso vocale
820. **[M]** "Tempo delle notifiche più lungo" → Accessibilità > Effetti visivi
821. **[A]** "Controllo con lo sguardo" → Eye Control con un dispositivo compatibile


## Uso base del PC (come si fa)

822. **[F]** "Cos'è il tasto destro?" → spiegare il menu contestuale
823. **[F]** "Fare doppio clic" → spiegare e regolare la velocità
824. **[F]** "Cos'è una cartella e cos'è un file?" → spiegazione con un'analogia
825. **[F]** "Cos'è il desktop?" → spiegazione
826. **[F]** "Come scrivo un indirizzo web?" → barra degli indirizzi del browser
827. **[F]** "Differenza tra internet, browser e Google" → spiegazione semplice
828. **[F]** "Cos'è un aggiornamento?" → spiegazione
829. **[F]** "Cos'è il cloud?" → spiegazione
830. **[F]** "Cos'è un'estensione del file?" → .pdf, .docx, .jpg, .exe
831. **[F]** "Fare uno screenshot di una parte dello schermo" → Win+Shift+S
832. **[F]** "Cercare su Google" → scrivere nella barra e premere Invio
833. **[F]** "Scrivere una lettera" → Word, modelli
834. **[F]** "Stampare una foto" → app Foto > Stampa
835. **[F]** "Usare la calcolatrice" → app Calcolatrice
836. **[F]** "Aprire il Blocco note" → menu Start > Blocco note
837. **[F]** "Spegnere lo schermo senza spegnere il PC" → Win+L, poi aspettare, oppure il tasto del monitor
838. **[F]** "Mettere il PC in pausa" → Sospendi
839. **[F]** "Scorciatoie utili" → Ctrl+C/V/Z/S/P/F, Win+D/E/L/I/V
840. **[M]** "Creare un account email nuovo" → Outlook.com o Gmail
841. **[M]** "Usare SPID" → app del provider SPID, livelli di sicurezza
842. **[M]** "Usare la CIE per accedere ai servizi" → app CieID
843. **[M]** "Pagare un bollettino o PagoPA" → app della banca, sito PagoPA
844. **[M]** "Scaricare il 730 o i documenti dell'INPS" → accesso con SPID/CIE
845. **[M]** "Prenotare una visita online" → portale della regione con SPID
846. **[M]** "Leggere il fascicolo sanitario" → portale con SPID/CIE
847. **[M]** "Usare la PEC" → webmail del provider PEC
848. **[M]** "Firmare digitalmente un documento" → firma remota o con smart card
849. **[M]** "Organizzare il desktop" → cartelle, collegamenti


## Errori di sistema e riparazione avanzata

850. **[M]** "Errore 'Windows non è attivato'" → controllare la licenza, Risoluzione dei problemi di attivazione
851. **[M]** "Errore 'Memoria virtuale insufficiente'" → RAM, file di paging
852. **[M]** "Errore 'Windows ha protetto il PC'" → SmartScreen: valutare l'origine del file [!]
853. **[M]** "Un programma dice 'Non risponde'" → aspettare o terminarlo
854. **[M]** "Errore 'Nome di file non valido'" → caratteri vietati: \ / : * ? \" < > |
855. **[A]** "sfc trova errori che non riesce a riparare" → DISM /RestoreHealth, poi di nuovo sfc
856. **[A]** "chkdsk trova settori danneggiati" → backup immediato, sostituzione del disco [!]
857. **[A]** "Errore 'Servizio non avviato'" → services.msc, dipendenze
858. **[A]** "Leggere un minidump di una schermata blu" → WinDbg o BlueScreenView
859. **[A]** "Driver che causa la schermata blu" → Verifica driver (verifier) [!]
860. **[A]** "Il registro di sistema è danneggiato" → ripristino o riparazione [!]
861. **[A]** "Windows Installer non funziona" → servizio msiserver, re-registrazione [!]
862. **[A]** "WMI corrotto" → winmgmt /verifyrepository [!]
863. **[A]** "Esportare o ripristinare una chiave di registro" → regedit > Esporta [!]
864. **[A]** "Leggere il Visualizzatore eventi" → filtrare per errori critici, spiegando cosa contano
865. **[A]** "Errore 0xc000007b all'avvio di un programma" → runtime a 32/64 bit, DirectX, Visual C++
866. **[A]** "Il servizio Spooler si blocca di continuo" → driver di stampa corrotto [!]
867. **[A]** "Reinstallazione pulita di Windows" → backup, chiavetta, licenza [!]
868. **[A]** "Attivare Windows dopo aver cambiato hardware" → risoluzione dei problemi di attivazione, account Microsoft


## Rete di casa e condivisione

869. **[M]** "Vedere gli altri PC di casa in rete" → individuazione rete, profilo Privato
870. **[M]** "Condividere file tra due PC" → Condivisione nelle vicinanze o cartella condivisa
871. **[M]** "Collegare un NAS" → mappare l'unità di rete
872. **[M]** "La Smart TV non vede il PC (DLNA)" → condivisione multimediale
873. **[A]** "Errore SMB 0x80070035 'Percorso di rete non trovato'" → servizi, SMB, credenziali [!]
874. **[A]** "Accesso remoto al PC di casa" → Desktop remoto, VPN, Tailscale [!]
875. **[A]** "Desktop remoto non si collega" → RDP abilitato, firewall, edizione Pro [!]
876. **[A]** "Assistenza remota a un familiare" → Assistenza rapida (Quick Assist), solo con persone fidate [!]
877. **[A]** "Wake on LAN" → BIOS, scheda di rete, router


## Hardware e manutenzione

878. **[F]** "Pulire lo schermo" → panno in microfibra asciutto o leggermente umido
879. **[F]** "Pulire la tastiera" → capovolgerla, aria compressa
880. **[F]** "Che PC ho? (modello, RAM, processore)" → Impostazioni > Sistema > Informazioni
881. **[F]** "Quanta RAM ho?" → Gestione attività > Prestazioni
882. **[M]** "Ho una scheda video dedicata?" → Gestione attività > Prestazioni > GPU
883. **[M]** "Trovare il numero di serie del PC" → wmic bios get serialnumber
884. **[M]** "Aggiornare i driver" → Windows Update e sito del produttore (strumenti come Lenovo Vantage o HP Support Assistant)
885. **[M]** "Gestione dispositivi: punto esclamativo giallo" → driver mancante
886. **[M]** "Il PC fa rumori strani" → ventola, disco, coil whine: diagnosi per tipo di rumore
887. **[M]** "Pulire la polvere dal PC fisso" → spento e staccato, aria compressa [!]
888. **[M]** "Quale PC comprare per la famiglia?" → requisiti in base all'uso (SSD, almeno 16 GB di RAM)
889. **[M]** "Posso aggiungere RAM al mio portatile?" → controllare se è saldata, slot liberi
890. **[A]** "Aggiornare il BIOS" → solo se serve, dal sito del produttore, senza mai staccare la corrente [!]
891. **[A]** "Cambiare la pasta termica" → procedura guidata [!]
892. **[A]** "Montare un SSD nuovo" → compatibilità M.2/SATA, clonazione [!]
893. **[A]** "Sostituire la batteria tampone CMOS" → CR2032 [!]
894. **[A]** "Diagnostica hardware del produttore" → Dell SupportAssist, HP PC Hardware Diagnostics, Lenovo Diagnostics
895. **[A]** "Controllare le tensioni dell'alimentatore" → HWiNFO, segni di un alimentatore guasto
896. **[A]** "Il PC si è bagnato" → spegnerlo subito, staccare la batteria, non asciugarlo con il phon [!]


## Giochi e svago

897. **[F]** "Installare Steam" → store.steampowered.com
898. **[F]** "Attivare la Modalità gioco" → Impostazioni > Giochi
899. **[M]** "Il gioco non parte" → driver video, DirectX, verificare l'integrità dei file
900. **[M]** "Collegare un controller" → USB, Bluetooth, Steam Input
901. **[M]** "Registrare una partita" → Xbox Game Bar (Win+G)
902. **[M]** "Mostrare gli FPS" → Game Bar o overlay di Steam
903. **[A]** "Il gioco crasha" → overclock, temperature, file corrotti
904. **[A]** "L'anti-cheat blocca il gioco" → Secure Boot, TPM, software in conflitto


## Privacy

905. **[F]** "Chi può vedere la mia posizione?" → Privacy > Posizione
906. **[F]** "Togliere i permessi a un'app" → Privacy e sicurezza > autorizzazioni per tipo
907. **[M]** "Cancellare l'attività recente" → cronologia attività, cronologia del browser
908. **[M]** "Disattivare l'ID pubblicità" → Privacy > Generale
909. **[M]** "Disattivare Recall o gli screenshot dell'IA" → Privacy e sicurezza > Recall e snapshot
910. **[M]** "Togliere i file recenti da Esplora file" → Opzioni cartella > Privacy
911. **[A]** "Scaricare i dati che Microsoft ha su di me" → account.microsoft.com/privacy
912. **[A]** "Anonimizzare il PC prima di venderlo" → Reimposta il PC > Rimuovi tutto > Pulisci l'unità [!]

## Microsoft 365, licenze e account Office

913. **[F]** "Office mi chiede di accedere" → accedere con l'account che ha la licenza
914. **[F]** "Usare Office gratis" → Office sul web (office.com), app Microsoft 365 gratuita
915. **[M]** "Messaggio 'Prodotto senza licenza'" → account giusto, abbonamento attivo, disconnettersi e riconnettersi
916. **[M]** "Condividere l'abbonamento Microsoft 365 Family" → account.microsoft.com > Condivisione
917. **[M]** "Su quanti PC posso installare Office?" → spiegare i limiti dell'abbonamento
918. **[M]** "Installare Office su un PC nuovo" → account.microsoft.com > Servizi e abbonamenti
919. **[M]** "Disdire o rinnovare l'abbonamento" → account.microsoft.com
920. **[M]** "Avere Office in italiano" → Opzioni > Lingua, oppure il language pack
921. **[M]** "Le app di Office si chiudono da sole" → ripristino di Office, componenti aggiuntivi
922. **[A]** "Office chiede l'attivazione di continuo" → cancellare le credenziali in cache, Support and Recovery Assistant
923. **[A]** "Due versioni di Office installate insieme" → disinstallarne una con lo strumento di rimozione [!]
924. **[A]** "Office aziendale sul PC di casa" → policy dell'azienda, rimandare all'IT


## OneNote, Calendario, Sticky Notes e altre app utili

925. **[F]** "Prendere appunti veloci" → Sticky Notes o Blocco note
926. **[F]** "Aggiungere un promemoria" → Microsoft To Do, Calendario o Outlook
927. **[F]** "Usare la sveglia o il timer sul PC" → app Orologio
928. **[F]** "Vedere il meteo" → app Meteo o widget
929. **[F]** "Fare un conto con la calcolatrice scientifica" → Calcolatrice > Scientifica
930. **[F]** "Convertire unità (euro, metri, ecc.)" → Calcolatrice > Convertitore
931. **[M]** "Sincronizzare il calendario con il telefono" → stesso account Google o Microsoft
932. **[M]** "Condividere un blocco appunti OneNote" → Condividi > invita
933. **[M]** "Recuperare una nota cancellata" → OneNote > Cestino del blocco appunti
934. **[M]** "Scrivere a mano sul PC" → app con penna, Whiteboard
935. **[M]** "Usare le Sticky Notes anche sul telefono" → sincronizzazione con OneNote
936. **[M]** "Strumenti utili di PowerToys" → Color Picker, FancyZones, Text Extractor
937. **[M]** "Copiare il testo da un'immagine" → Strumento di cattura > Azioni testo, PowerToys Text Extractor
938. **[A]** "Automatizzare compiti ripetitivi" → Power Automate Desktop


## Assistenti IA e Copilot

939. **[F]** "Cos'è Copilot?" → spiegazione semplice
940. **[M]** "Disattivare Copilot nella barra delle applicazioni" → Personalizzazione > Barra delle applicazioni
941. **[M]** "Togliere il tasto Copilot o rimapparlo" → impostazioni della tastiera, PowerToys
942. **[M]** "Usare l'IA per scrivere una mail" → spiegare l'uso sicuro, senza dati sensibili
943. **[M]** "Riconoscere testi o immagini fatti dall'IA nelle truffe" → spiegare i segnali tipici
944. **[A]** "IA locale sul PC" → requisiti hardware (RAM, GPU/NPU), strumenti adatti


## Scuola e studio in famiglia

945. **[F]** "Accedere al registro elettronico" → sito o app della scuola, credenziali
946. **[F]** "Fare una ricerca per la scuola" → motori di ricerca, verificare le fonti
947. **[F]** "Scrivere una tesina" → Word con stili, indice e bibliografia
948. **[M]** "Usare Google Classroom" → accesso con l'account della scuola
949. **[M]** "Usare Teams per la scuola" → account della scuola, compiti
950. **[M]** "Consegnare un compito in PDF" → salvare in PDF e caricarlo
951. **[M]** "Limitare il tempo davanti al PC per i figli" → Microsoft Family Safety
952. **[M]** "Bloccare siti inadatti ai bambini" → Family Safety, DNS per famiglie
953. **[M]** "Account separato per i bambini" → account figlio in Family Safety
954. **[A]** "Controllare cosa fanno i figli online" → Family Safety, rispettando la loro privacy


## Acquisti, banca e servizi online

955. **[F]** "Accedere all'home banking" → solo dal sito ufficiale o dall'app, mai da un link
956. **[F]** "Comprare online in sicurezza" → siti noti, pagamento protetto
957. **[F]** "Riconoscere un sito di e-commerce falso" → prezzi troppo bassi, dominio strano, nessun contatto
958. **[M]** "Fare un bonifico online" → app o sito della banca, conferma con OTP
959. **[M]** "Annullare un abbonamento non voluto" → impostazioni del servizio o dello store
960. **[M]** "Cambiare l'email di un account" → impostazioni dell'account del servizio
961. **[M]** "Recuperare l'accesso a un account social" → procedura ufficiale di recupero
962. **[M]** "Rendere privato il profilo social" → impostazioni sulla privacy
963. **[A]** "Mi hanno rubato l'identità online" → denuncia, segnalazione alla piattaforma, banca [!]


## Situazioni d'emergenza

964. **[F]** "Il PC fa fumo o odore di bruciato" → staccare subito la corrente e non riaccenderlo [!]
965. **[F]** "Ho rovesciato acqua o caffè sulla tastiera" → spegnere, staccare, capovolgere, non riaccendere per 48 ore [!]
966. **[F]** "È caduto il portatile" → controllare schermo e disco, fare subito un backup
967. **[M]** "Devo consegnare un file urgente e il PC non va" → usare OneDrive dal telefono o da un altro PC
968. **[M]** "Il PC è stato rubato" → cambiare le password, Trova il mio dispositivo, denuncia [!]
969. **[M]** "Ritrovare il portatile perso" → Impostazioni > Privacy > Trova il mio dispositivo
970. **[A]** "Bloccare o cancellare a distanza il PC rubato" → account.microsoft.com/devices [!]
971. **[A]** "Tutto è perso e non ho un backup" → valutare il recupero dati professionale [!]


## Varie e richieste frequenti

972. **[F]** "Mettere il PC più silenzioso" → profilo energetico Silenzioso o Bilanciato
973. **[F]** "Vedere che ore sono in un'altra città" → app Orologio > Orologio mondiale
974. **[F]** "Aprire più di un programma insieme" → Alt+Tab, Win+frecce
975. **[F]** "Chiudere tutti i programmi" → salvare e chiudere uno per uno, oppure riavviare
976. **[F]** "Ritrovare un sito visitato ieri" → Ctrl+H, cronologia
977. **[F]** "Mettere un collegamento a un sito sul desktop" → trascinare il lucchetto dell'indirizzo sul desktop
978. **[F]** "Copiare un testo da un sito" → selezionare, poi Ctrl+C e Ctrl+V
979. **[F]** "Incollare senza formattazione" → Ctrl+Shift+V
980. **[F]** "Stampare l'email" → Ctrl+P
981. **[F]** "Fare uno screenshot e mandarlo su WhatsApp" → Win+Shift+S, poi Ctrl+V in WhatsApp
982. **[M]** "Come si chiama il mio PC in rete?" → Impostazioni > Sistema > Informazioni > Nome dispositivo
983. **[M]** "Rinominare il PC" → Informazioni > Rinomina questo PC
984. **[M]** "Programmare lo spegnimento automatico" → shutdown /s /t 3600
985. **[M]** "Annullare lo spegnimento programmato" → shutdown /a
986. **[M]** "Aprire il prompt dei comandi come amministratore" → Win+X > Terminale (amministratore)
987. **[M]** "Cos'è PowerShell e quando usarlo" → spiegazione semplice
988. **[M]** "Trovare l'indirizzo IP del PC" → ipconfig
989. **[M]** "Trovare il mio IP pubblico" → sito che lo mostra
990. **[M]** "Scaricare un video di cui ho i diritti" → spiegare i limiti legali
991. **[M]** "Trasferire tutto su un PC nuovo" → app Windows Backup, OneDrive, disco esterno
992. **[M]** "Vendere o regalare il vecchio PC" → backup, uscita dagli account, reset con pulizia [!]
993. **[A]** "Il PC è lento da anni: conviene reinstallare?" → valutare costi e benefici, backup, reinstallazione pulita [!]
994. **[A]** "Passare a Linux un PC vecchio" → spiegare vantaggi e limiti, prova da chiavetta live
995. **[A]** "Dual boot Windows/Linux" → partizioni, BitLocker, bootloader [!]
996. **[A]** "Script per automatizzare il backup" → robocopy più l'Utilità di pianificazione
997. **[A]** "Monitorare lo stato di tutti i PC di famiglia" → strumenti di gestione remota, spiegando i rischi per la privacy
998. **[F]** "Bloccare lo schermo con la password quando lascio il PC ai bambini" → Win+L, account separato
999. **[F]** "Cambiare il nome di un file sul desktop" → clic sul file, F2
1000. **[M]** "Aprire due finestre dello stesso programma" → Shift+clic sull'icona della barra delle applicazioni
1001. **[M]** "Fare un collegamento a una cartella usata spesso" → Aggiungi ad Accesso rapido o Invia a desktop
1002. **[A]** "Creare un punto di ripristino prima di modifiche rischiose" → Protezione sistema > Crea
