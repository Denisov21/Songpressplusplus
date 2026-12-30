# Guida ai comandi di Songpress++

Songpress++ utilizza il formato **ChordPro** esteso. I comandi sono racchiusi tra parentesi graffe `{...}` e possono accettare un valore separato dai due punti `{comando: valore}`. Gli accordi si inseriscono tra parentesi quadre `[Accordo]` nel mezzo del testo. Le righe che iniziano con `#` sono commenti e vengono ignorate.

---

## Indice

1. [Struttura della canzone](#1-struttura-della-canzone)
   - [title / t](#title--t)
   - [subtitle / st](#subtitle--st)
   - [start_of_verse / end_of_verse](#start_of_verse--end_of_verse)
   - [start_verse / end_verse](#start_verse--end_verse)
   - [start_verse_num / end_verse_num](#start_verse_num--end_verse_num)
   - [start_of_chorus / end_of_chorus](#start_of_chorus--end_of_chorus)
   - [start_chorus / end_chorus](#start_chorus--end_chorus)
   - [start_of_bridge / end_of_bridge](#start_of_bridge--end_of_bridge)
   - [start_bridge / end_bridge](#start_bridge--end_bridge)
   - [start_chord / end_chord](#start_chord--end_chord)
   - [start_of_part / end_of_part](#start_of_part--end_of_part)
   - [verse](#verse)
   - [row / r](#row--r)
   - [new_song](#new_song)
2. [Tab e griglia accordi](#2-tab-e-griglia-accordi)
   - [start_of_tab / end_of_tab](#start_of_tab--end_of_tab)
   - [start_of_grid / end_of_grid](#start_of_grid--end_of_grid)
3. [Commenti e annotazioni](#3-commenti-e-annotazioni)
   - [comment / c](#comment--c)
   - [comment_italic / ci](#comment_italic--ci)
   - [comment_box / cb](#comment_box--cb)
4. [Metadati](#4-metadati)
   - [artist](#artist)
   - [composer](#composer)
   - [lyricist](#lyricist)
   - [arranger](#arranger)
   - [album](#album)
   - [year](#year)
   - [duration](#duration)
   - [ccli](#ccli)
   - [copyright](#copyright)
   - [key](#key)
   - [capo](#capo)
   - [watermark](#watermark)
   - [meta](#meta)
5. [Impaginazione](#5-impaginazione)
   - [new_page / np](#new_page--np)
   - [column_break / colb](#column_break--colb)
6. [Indicazioni musicali](#6-indicazioni-musicali)
   - [tempo](#tempo)
   - [tempo_m](#tempo_m)
   - [tempo_mp](#tempo_mp)
   - [tempo_s](#tempo_s)
   - [tempo_c](#tempo_c)
   - [tempo_sp](#tempo_sp)
   - [tempo_cp](#tempo_cp)
   - [tempo_label](#tempo_label)
   - [time](#time)
   - [beats_time](#beats_time)
   - [voicing](#voicing)
7. [Formattazione del testo](#7-formattazione-del-testo)
   - [textsize](#textsize)
   - [textfont](#textfont)
   - [textcolour / textcolor](#textcolour--textcolor)
   - [linespacing](#linespacing)
8. [Formattazione degli accordi](#8-formattazione-degli-accordi)
   - [chordsize](#chordsize)
   - [chordfont](#chordfont)
   - [chordcolour / chordcolor](#chordcolour--chordcolor)
   - [chordtopspacing](#chordtopspacing)
9. [Diagrammi e immagini](#9-diagrammi-e-immagini)
   - [define](#define)
   - [taste](#taste)
   - [fingering](#fingering)
   - [image](#image)
10. [Accordi inline](#10-accordi-inline)
11. [Commenti di riga](#11-commenti-di-riga)
12. [Preferenze dell'applicazione](#12-preferenze-dellapplicazione)
    - [Scheda Generale](#scheda-generale)
    - [Scheda Correz. automatiche (AutoAdjust)](#scheda-correz-automatiche-autoadjust)
    - [Scheda Formato (Format)](#scheda-formato-format)
    - [Scheda Anteprima (Songpress++ Preview)](#scheda-anteprima-songpress-preview)
    - [Scheda Guida rapida (Quick guide)](#scheda-guida-rapida-quick-guide)
    - [Scheda Menu contestuale (Context menu)](#scheda-menu-contestuale-context-menu)
    - [Scheda Associazioni file (File associations)](#scheda-associazioni-file-file-associations)
    - [Impostazioni dal menu Formato](#impostazioni-dal-menu-formato)
13. [Sommario finale](#13-sommario-finale)
14. [Sviluppo](#14-sviluppo)
   - [Icone della toolbar](#icone-della-toolbar-cartelle-img-img32-e-imgvector)

---

## 1. Struttura della canzone

### `title` / `t`

**Sintassi:** `{title: Titolo della canzone}` oppure `{t: Titolo}`

Imposta il titolo della canzone. Viene visualizzato in testa alla pagina con lo stile tipografico del titolo (font più grande, eventuale linea decorativa). È obbligatorio fornire un valore.

```chordpro
{title: Amazing Grace}
```

---

### `subtitle` / `st`

**Sintassi:** `{subtitle: Sottotitolo}` oppure `{st: Sottotitolo}`

Imposta il sottotitolo della canzone, visualizzato sotto il titolo con uno stile ridotto. Utile per indicare artista, tonalità originale o altre informazioni secondarie.

```chordpro
{subtitle: Traditional}
```

---

### `start_of_verse` / `end_of_verse`

**Sintassi:**
```chordpro
{start_of_verse: Etichetta}
...testo...
{end_of_verse}
```

Delimita una strofa. L'etichetta è opzionale: se omessa, la strofa riceve automaticamente un numero progressivo (1., 2., ecc.) in base all'impostazione "mostra etichette" di Songpress++. Le abbreviazioni sono `{sov}` e `{eov}`.

```chordpro
{sov: Strofa 1}
[C]Testo della [G]prima strofa
[Am]ancora testo [F]qui
{eov}
```

---

### `start_verse` / `end_verse`

**Sintassi:**
```chordpro
{start_verse: Etichetta opzionale}
...testo...
{end_verse}
```

Variante alternativa di `start_of_verse` / `end_of_verse`, introdotta come estensione Songpress++. Il comportamento è identico. Utile se si preferisce una sintassi più compatta.

---

### `start_verse_num` / `end_verse_num`

**Sintassi:**
```chordpro
{start_verse_num: Etichetta}
...testo...
{end_verse_num}
```

Come `start_verse`, ma **forza** la numerazione automatica anche se viene specificata un'etichetta. Se l'etichetta è vuota o assente, viene assegnato comunque il numero progressivo. Utilizzare quando si vuole garantire la numerazione indipendentemente dall'etichetta.

---

### `start_of_chorus` / `end_of_chorus`

**Sintassi:**
```chordpro
{start_of_chorus: Etichetta opzionale}
...testo del ritornello...
{end_of_chorus}
```

Delimita un ritornello. Il ritornello viene visualizzato con uno stile visivo distinto (riquadro, sfondo, etichetta configurabile tramite le preferenze di Songpress++). Le abbreviazioni sono `{soc}` e `{eoc}`.

```chordpro
{soc}
[G]Rit: testo del [D]ritornello
{eoc}
```

---

### `start_chorus` / `end_chorus`

**Sintassi:**
```chordpro
{start_chorus}
...testo...
{end_chorus}
```

Variante alternativa di `start_of_chorus` / `end_of_chorus`. Comportamento identico.

---

### `start_of_bridge` / `end_of_bridge`

**Sintassi:**
```chordpro
{start_of_bridge: Etichetta opzionale}
...testo del bridge...
{end_of_bridge}
```

Delimita un bridge. Viene trattato come una strofa speciale, con numerazione autonoma separata dalle strofe ordinarie. Le abbreviazioni sono `{sob}` e `{eob}`.

---

### `start_bridge` / `end_bridge`

**Sintassi:**
```chordpro
{start_bridge: Etichetta opzionale}
...testo...
{end_bridge}
```

Variante alternativa di `start_of_bridge` / `end_of_bridge`. Comportamento identico.

---

### `start_chord` / `end_chord`

**Sintassi:**
```chordpro
{start_chord: Etichetta opzionale}
...blocco...
{end_chord}
```

Crea un blocco generico di tipo strofa, con etichetta personalizzata. Utile per sezioni che non rientrano nelle categorie standard (es. intro, coda, assolo).

```chordpro
{start_chord: Intro}
[C] / / / | [G] / / /
{end_chord}
```

---

### `start_of_part` / `end_of_part`

**Sintassi:**
```chordpro
{start_of_part: Etichetta opzionale}
...testo...
{end_of_part}
```

Sezione generica conforme a **ChordPro 6**. Trattata esattamente come `start_chord` / `end_chord`: crea un blocco strofa con l'etichetta indicata, non numerato automaticamente. Se l'etichetta è omessa, viene usata l'etichetta predefinita `Part`. Le abbreviazioni sono `{sop}` e `{eop}`.

```chordpro
{sop: Outro}
[Em]Testo della sezione finale
{eop}
```

---

### `verse`

**Sintassi:** `{verse: Etichetta}`

Aggiunge un riferimento a una strofa già definita. In Songpress++ viene trattato come l'apertura di un nuovo blocco strofa con l'etichetta indicata. Usato raramente: preferire `start_of_verse`.

---

### `row` / `r`

**Sintassi:** `{row}` oppure `{r}`

Inserisce una **riga separatrice vuota** tra sezioni, senza creare un nuovo blocco. Aggiunge spazio visivo verticale di mezza riga. Può essere usato anche **all'interno di un blocco `{start_of_grid}`** per separare gruppi di righe della griglia.

```chordpro
{sov}
Testo prima parte
{row}
Testo seconda parte
{eov}
```

---

### `new_song`

**Sintassi:** `{new_song}`

Reimposta completamente lo stato del renderer: azzera i contatori di strofe, ritornelli e etichette, e ripristina i font e i colori ai valori predefiniti. Utile quando si concatenano più canzoni in un unico file ChordPro o si usa `{start_of_grid}` su documenti multi-canzone.

---

## 2. Tab e griglia accordi

### `start_of_tab` / `end_of_tab`

**Sintassi:**
```chordpro
{start_of_tab: Etichetta opzionale}
...testo ASCII...
{end_of_tab}
```

Delimita un blocco di tablatura ASCII. All'interno del blocco:
- Viene usato automaticamente un **font monospace** (es. Courier New).
- Gli accordi tra `[...]` vengono **soppressi**: il blocco è già notazione completa.
- Il testo viene visualizzato esattamente così com'è, preservando spazi e allineamento.
- Le abbreviazioni sono `{sot}` e `{eot}`.

```chordpro
{sot: Fingerpicking}
e|---0---2---3---|
B|---1---3---0---|
G|---0---2---0---|
{eot}
```

---

### `start_of_grid` / `end_of_grid`

**Sintassi:**
```chordpro
{start_of_grid: Etichetta [size=N] [chordtopspacing=N] [linespacing=N] [nolabel]}
...righe di accordi...
{end_of_grid}
```

Delimita un blocco **griglia accordi** (schema armonico per battute). Le abbreviazioni sono `{sog}` / `{eog}` e anche il solo `{grid}` apre il blocco.

**Parametri opzionali nella direttiva di apertura:**

| Parametro | Descrizione | Esempio |
|---|---|---|
| `size=N` | Moltiplicatore dimensione celle (default: 1). Accetta decimali. | `size=2` |
| `sizedir=horizontal\|vertical\|both` | Direzione a cui si applica `size=`: orizzontale, verticale o entrambe (default: valore dalle preferenze, solitamente `both`) | `sizedir=horizontal` |
| `chordtopspacing=N` | Spazio extra in pixel sopra ogni riga della griglia | `chordtopspacing=10` |
| `linespacing=N` | Spazio extra in pixel sotto ogni riga della griglia | `linespacing=8` |
| Etichetta libera | Testo dell'etichetta del blocco (dopo i parametri key=value) | `size=2 Ritornello` |
| `nolabel` | Griglia **senza etichetta**: non viene disegnato il riquadro grigio sopra la griglia (nessuna scritta «Grid»/«Griglia»). Parola da sola, senza `=`; ha la precedenza su qualsiasi testo di etichetta | `nolabel` |

```chordpro
{sog: nolabel}
| C | G | Am | F |
{eog}
```

**Formato delle righe all'interno del blocco:**

*Formato pipe* (predefinito): le battute sono separate da `|`. Gli accordi possono essere scritti come testo semplice o tra `[...]`.

```chordpro
{sog: size=1.5 Armonia}
C | G | Am | F
C | G | F  | F
{eog}
```

*Formato plain* (solo spazi): le battute sono separate da spazio. La larghezza proporzionale è calcolata automaticamente in base alla lunghezza del testo.

```chordpro
{sog}
C  G  Am F
{eog}
```

**Modalità di visualizzazione** (configurabile nelle preferenze):
- `pipe` — tabella con separatori `|` visibili
- `plain` — celle affiancate senza bordi
- `table` — tabella con bordi grafici

**Uso di `{row}` / `{r}` dentro il blocco:** inserisce una riga vuota separatrice tra gruppi di battute.

```chordpro
{sog}
C | G | Am | F
{r}
F | C | G  | G
{eog}
```

---

## 3. Commenti e annotazioni

### `comment` / `c`

**Sintassi:** `{comment: Testo}` oppure `{c: Testo}`

Inserisce un commento visibile nell'anteprima, in stile normale. Utile per annotazioni esecutive (es. "D.C. al Coda", "con pedale", "ritardando"). Il testo viene visualizzato nel flusso della canzone, distinto dal testo cantato.

```chordpro
{c: Ripeti 2 volte}
```

---

### `comment_italic` / `ci`

**Sintassi:** `{comment_italic: Testo}` oppure `{ci: Testo}`

Come `comment`, ma il testo viene visualizzato in **corsivo**. Usato tipicamente per indicazioni dinamiche o espressive.

```chordpro
{ci: Piano, con delicatezza}
```

---

### `comment_box` / `cb`

**Sintassi:** `{comment_box: Testo}` oppure `{cb: Testo}`

Come `comment`, ma il testo viene racchiuso in un **riquadro grafico** per evidenziarlo maggiormente. Usato per sezioni importanti o avvertenze.

```chordpro
{cb: CODA}
```

---

## 4. Metadati

I metadati vengono memorizzati nella canzone ma **non appaiono visivamente nell'anteprima** come elementi separati (eccetto `title`, `subtitle`, `key`, `capo`). Sono inclusi nei formati di esportazione che li supportano.

> **Metadati ChordPro 6 ignorati silenziosamente:** i seguenti comandi sono riconosciuti e consumati dal renderer senza generare errori, ma non producono alcun output visivo né vengono esportati: `{sorttitle}`, `{keywords}`, `{topic}`, `{collection}`, `{language}`, `{pagetype}`, `{columns}`, `{transpose}`. Possono essere inclusi nel file per compatibilità con altri editor ChordPro senza effetti collaterali.

### `artist`

**Sintassi:** `{artist: Nome artista}`

Nome dell'artista o del gruppo che esegue la canzone.

Si inserisce dal menu **Inserisci → Artista** (o dal pulsante nella toolbar Inserisci): la direttiva viene scritta con il cursore dopo i due punti, senza finestra di dialogo. Se il cursore è già dentro una direttiva `{artist:}`, ne seleziona il valore.

```chordpro
{artist: The Beatles}
```

---

### `composer`

**Sintassi:** `{composer: Nome compositore}`

Nome del compositore della musica (può differire dall'artista esecutore).

Si inserisce dal menu **Inserisci → Compositore** (o dal pulsante nella toolbar Inserisci), con lo stesso comportamento di `{artist:}`.

```chordpro
{composer: John Lennon}
```

---

### `lyricist`

**Sintassi:** `{lyricist: Nome paroliere}`

Nome dell'autore del testo (paroliere), quando diverso dal compositore della musica. Viene visualizzato nell'anteprima come sottotitolo con il prefisso **`Testo:`**.

```chordpro
{lyricist: Paul McCartney}
```

> Visualizzato come: *Testo: Paul McCartney*

---

### `arranger`

**Sintassi:** `{arranger: Nome arrangiatore}`

Nome dell'arrangiatore. Viene visualizzato nell'anteprima come sottotitolo con il prefisso **`Arrangiamento:`**.

```chordpro
{arranger: George Martin}
```

> Visualizzato come: *Arrangiamento: George Martin*

---

### `album`

**Sintassi:** `{album: Titolo album}`

Titolo dell'album di provenienza della canzone.

Si inserisce dal menu **Inserisci → Album** (o dal pulsante nella toolbar Inserisci), con lo stesso comportamento di `{artist:}`.

```chordpro
{album: Abbey Road}
```

---

### `year`

**Sintassi:** `{year: Anno}`

Anno di pubblicazione o composizione.

```chordpro
{year: 1969}
```

---

### `duration`

**Sintassi:** `{duration: Durata}`

Durata della canzone. Formati accettati: `mm:ss` (consigliato, es. `3:45`), `hh:mm:ss` (es. `1:02:30`) oppure i secondi totali come numero intero (es. `225`); minuti (in `hh:mm:ss`) e secondi vanno da 00 a 59. Il controllo sintassi segnala come errore gli altri formati. **Metadato di sola memorizzazione**: il valore viene consumato silenziosamente dal renderer e non appare nell'anteprima né in stampa. Può essere incluso nel file per compatibilità con altri editor ChordPro o per uso esterno (esportatori, database).

```chordpro
{duration: 3:45}
{duration: 4:28}
```

> Per associare durate in battiti ai singoli accordi di una riga, usare invece `{beats_time:}` (sezione 6).

---

### `ccli`

**Sintassi:** `{ccli: Numero}`

Numero di licenza **CCLI** (Christian Copyright Licensing International), usato in ambito liturgico/corale per tracciare i brani coperti da licenza CCLI. Metadato di sola memorizzazione, non visualizzato nell'anteprima.

```chordpro
{ccli: 1234567}
```

---

### `copyright`

**Sintassi:** `{copyright: Testo copyright}`

Informazioni sul copyright. Obbligatorio fornire un valore non vuoto.

```chordpro
{copyright: © 1969 Northern Songs}
```

---

### `key`

**Sintassi:** `{key: Tonalità}`

Indica la **tonalità** della canzone. Il valore viene visualizzato nell'anteprima (se l'opzione "Mostra tonalità" è attiva nelle preferenze). Supporta la notazione italiana (Do, Re, Mi…) e inglese (C, D, E…) con alterazioni (`#`, `b`).

```chordpro
{key: La minore}
{key: Am}
{key: F#}
```

---

### `capo`

**Sintassi:** `{capo: N}`

Indica la posizione del **capotasto** (barrè). Il valore N è il numero del tasto. Viene visualizzato nell'anteprima come indicazione testuale.

```chordpro
{capo: 3}
```

---

### `watermark`

**Sintassi:** `{watermark: enabled=1; opacity=12; angle=45; sizePct=100; tile=0; showInPreview=1; colourHex=#000000; text=DRAFT}`

Filigrana **per-documento**, esclusiva di Songpress++. La configurazione viaggia dentro il file `.crd` come singola direttiva, così ogni brano ha la propria filigrana e la ritrova alla riapertura. Di norma **non si scrive a mano**: si imposta dalla finestra *Filigrana* (menu), che genera e aggiorna automaticamente la direttiva. La filigrana viene disegnata **dietro** al brano, quindi non ne copre mai il testo.

| Chiave | Valori | Default | Descrizione |
|---|---|---|---|
| `enabled` | `0` / `1` | `0` | Attiva o disattiva la filigrana. |
| `opacity` | `2`–`100` | `12` | Intensità in percentuale (valori alti = più scura). |
| `angle` | `-90`–`90` | `45` | Inclinazione in gradi. |
| `sizePct` | `20`–`300` | `100` | Scala della dimensione del carattere in percentuale. |
| `tile` | `0` / `1` | `0` | `0` = una filigrana centrata; `1` = ripetuta a mosaico sulla pagina. |
| `showInPreview` | `0` / `1` | `1` | Mostra la filigrana anche nell'anteprima Songpress++ (stampa ed export non dipendono da questo flag). |
| `colourHex` | `#RRGGBB` | `#000000` | Colore della filigrana. |
| `text` | testo libero | `DRAFT` | Testo della filigrana (es. `BOZZA`, `COPIA`). **Deve essere l'ultima chiave** (il suo valore può contenere anche `=` e `;`). |

```chordpro
{watermark: enabled=1; opacity=12; angle=45; sizePct=100; tile=0; showInPreview=1; colourHex=#000000; text=DRAFT}
```

> La filigrana è applicata **sempre** in stampa e nei file esportati (PNG, SVG, EMF, EPS, PDF) quando `enabled=1`. Nell'anteprima compare solo se anche `showInPreview=1`. Disattivandola dalla finestra *Filigrana*, la direttiva viene rimossa dal file. È previsto un solo blocco `{watermark:}` per documento.

---

### `meta`

**Sintassi:** `{meta: campo valore[, valore...]}`

`{meta: campo valore}` aggiunge un metadato con un nome di campo a scelta. Songpress++ propone tre campi, pensati per l'uso liturgico:

| Campo (interfaccia italiana) | Campo (interfaccia inglese) | Contenuto |
|---|---|---|
| `tempo_liturgico` | `liturgical_season` | Tempo liturgico |
| `momento` | `mass_moment` | Momento della messa |
| `note` | `notes` | Note a testo libero |

I nomi inglesi sono sempre riconosciuti; con l'interfaccia italiana si riconoscono anche `tempo_liturgico`, `momento` e `note`. Il nome che il programma propone e scrive nel file è quello della traduzione in uso, che per il momento della messa può essere diverso da `momento`.

**Valori predefiniti.** Nel file e negli elenchi compaiono tradotti nella lingua dell'interfaccia; qui sono indicati con il nome inglese e il significato. Si possono scrivere anche valori e campi personalizzati.

| Tempo liturgico | Significato |
|---|---|
| `Advent` | Avvento |
| `Christmas` | Natale |
| `Lent` | Quaresima |
| `Easter Triduum` | Triduo pasquale |
| `Easter` | Pasqua |
| `Ordinary Time` | Tempo ordinario |
| `Marian` | Mariano |
| `All year` | Tutto l'anno |

| Momento della messa | Significato |
|---|---|
| `Entrance` | ingresso |
| `Penitential act` | atto penitenziale |
| `Psalm` | salmo |
| `Alleluia` | alleluia |
| `Offertory` | offertorio |
| `Sanctus` | santo |
| `Lamb of God` | agnello di Dio |
| `Communion` | comunione |
| `Thanksgiving` | ringraziamento |
| `Recessional` | congedo |

**Più valori** si separano con la virgola:

```chordpro
{meta: tempo_liturgico Avvento, Mariano}
```

**Visualizzazione.** La finestra *Metadati* ha la casella **Metadati**:

- **spuntata** (impostazione iniziale): le direttive restano nel file come metadati e non compaiono nell'anteprima né in stampa;
- **non spuntata**: ogni `{meta:}` con un valore compare sotto il titolo come riga «Campo: valore», in anteprima e in stampa.

La scelta è un'impostazione generale, vale per tutte le direttive `{meta:}` e viene ricordata al riavvio dopo aver premuto **OK**. Il tempo liturgico e il momento della messa compaiono anche nelle statistiche del brano.

---

## 5. Impaginazione

### `new_page` / `np`

**Sintassi:** `{new_page}` oppure `{np}`

Forza un **salto di pagina** nel punto in cui compare. Nella stampa e nell'anteprima la canzone viene spezzata esattamente in quel punto. Particolarmente utile per canzoni lunghe o per il canzoniere multi-pagina.

```chordpro
{sov: Strofa 1}
...
{eov}
{new_page}
{sov: Strofa 2}
...
{eov}
```

> **Nota:** Le righe commentate con `#` che contengono `{new_page}` vengono ignorate e non producono alcun salto.

---

### `column_break` / `colb`

**Sintassi:** `{column_break}` oppure `{colb}`

Forza un **salto di colonna** quando la stampa è configurata in modalità multi-colonna. Il blocco successivo viene posizionato all'inizio della colonna seguente. Se la stampa è a colonna singola, l'effetto è equivalente a un salto di pagina.

```chordpro
{sov: Strofa 1}
...
{eov}
{colb}
{sov: Strofa 2}
...
{eov}
```

---

## 6. Indicazioni musicali

Le indicazioni di tempo vengono visualizzate nell'anteprima secondo la modalità scelta nelle preferenze (*Strumenti → Opzioni... → Formattazione → Tempo*):

| Modalità | Descrizione |
|---|---|
| `0` (testo) | Mostra il valore numerico come testo (es. "♩ = 120") |
| `1` (nota grafica) | Mostra l'icona della nota + il valore numerico |
| `2` (solo testo) | Mostra solo il numero senza simbolo |
| `3` (metronomo) | Mostra un'icona a forma di metronomo |
| `-1` (nascosto) | Il metadato è memorizzato ma non visualizzato |

---

### `tempo`

**Sintassi:** `{tempo: N}` oppure `{tempo: N,M}`

Indica il **tempo** in BPM riferito alla **semiminima** (♩ = N). È il comando di tempo più comune.

Il secondo parametro opzionale `M` specifica la **modalità di visualizzazione** per questo specifico comando, sovrascrivendo l'impostazione globale delle preferenze:

| Valore `M` | Modalità | Descrizione |
|---|---|---|
| `0` | testo | Mostra il valore numerico come testo (es. "♩ = 120") |
| `1` | nota grafica | Mostra l'icona della nota + il valore numerico |
| `2` | solo testo | Mostra solo il numero senza simbolo |
| `3` | metronomo | Mostra un'icona a forma di metronomo |
| `-1` | nascosto | Il metadato è memorizzato ma non visualizzato |

Se `M` è omesso, viene usata la modalità impostata in *Inserisci→ Tempo {tempo:}...*.

Una `~` davanti al numero significa **circa** (es. `{tempo: ~120}`) e vale anche per le varianti `tempo_m`, `tempo_s` ecc. Si inserisce con la casella *Valore approssimativo (~)* del dialogo oppure, su Windows, col codice ASCII **Alt+126** (126 sul tastierino numerico).

La **dimensione dell'icona** (nota grafica o metronomo) è configurabile in *Strumenti → Opzioni... → Formattazione → Tempo*: valori disponibili 16×16, 24×24, 32×32 pixel.

```chordpro
{tempo: 120}        # usa la modalità dalle preferenze
{tempo: 120,1}      # forza: icona nota + numero
{tempo: 120,0}      # forza: testo compatto (♩ = 120)
{tempo: 120,3}      # forza: icona metronomo
{tempo: 120,-1}     # memorizzato ma non visualizzato
{tempo: ~120}       # circa 120
```

---

### `tempo_m`

**Sintassi:** `{tempo_m: N}`

Tempo riferito alla **minima** (![minima](./img/GUIDE/minima.png)= N). Usato per i brani in 2/2 (alla breve).

La **dimensione dell'icona** è configurabile in *Strumenti → Opzioni... → Formattazione → Tempo* (16×16, 24×24, 32×32 pixel).

```chordpro
{tempo_m: 60}
```

---

### `tempo_mp`

**Sintassi:** `{tempo_mp: N}`

Tempo riferito alla **minima puntata** (![minima_punto](./img/GUIDE/minima_punto.png) = N). Comune nei brani in 3/4 contati in uno e in 6/4.

La **dimensione dell'icona** è configurabile in *Strumenti → Opzioni... → Formattazione → Tempo* (16×16, 24×24, 32×32 pixel).

```chordpro
{tempo_mp: 60}
```

---

### `tempo_s`

**Sintassi:** `{tempo_s: N}`

Sinonimo di `tempo`: tempo riferito alla **semiminima** (![semiminima](./img/GUIDE/semiminima.png) = N). Utile per disambiguare quando si usano più indicazioni di tempo nello stesso file.

La **dimensione dell'icona** è configurabile in *Strumenti → Opzioni... → Formattazione → Tempo* (16×16, 24×24, 32×32 pixel).

```chordpro
{tempo_s: 96}
```

---

### `tempo_c`

**Sintassi:** `{tempo_c: N}`

Tempo riferito alla **croma** (![croma](./img/GUIDE/croma.png)= N). Usato per brani in 6/8, 9/8, 12/8.

La **dimensione dell'icona** è configurabile in *Strumenti → Opzioni... → Formattazione → Tempo* (16×16, 24×24, 32×32 pixel).

```chordpro
{tempo_c: 176}
```

---

### `tempo_sp`

**Sintassi:** `{tempo_sp: N}`

Tempo riferito alla **semiminima puntata** (![semiminima_punto](./img/GUIDE/semiminima_punto.png) = N). Comune nei brani composti in tempo ternario semplice.

La **dimensione dell'icona** è configurabile in *Strumenti → Opzioni... → Formattazione → Tempo* (16×16, 24×24, 32×32 pixel).

```chordpro
{tempo_sp: 72}
```

---

### `tempo_cp`

**Sintassi:** `{tempo_cp: N}`

Tempo riferito alla **croma puntata** (![croma_punto](./img/GUIDE/croma_punto.png) = N).

La **dimensione dell'icona** è configurabile in *Strumenti → Opzioni... → Formattazione → Tempo* (16×16, 24×24, 32×32 pixel).

```chordpro
{tempo_cp: 116}
```

---

### `tempo_label`

**Sintassi:** `{tempo_label: testo}`

Imposta un'**indicazione agogica testuale** (es. *Allegro*, *Andante*, *Lento*, *Moderato*, *Allegretto*). Il valore viene visualizzato come sottotitolo nella stessa area degli altri metadati musicali. Non accetta BPM né parametri numerici: è testo libero.

```chordpro
{tempo_label: Andante}
{tempo_label: Allegretto moderato}
{tempo_label: Largo}
```

Può essere usato da solo oppure in combinazione con `{tempo:}`:

```chordpro
{tempo: 76}
{tempo_label: Andante}
```

Le indicazioni agogiche tradizionali corrispondono ai seguenti intervalli BPM di riferimento (♩ = battiti per minuto). I valori sono indicativi: le fonti musicologiche possono differire leggermente.

| Indicazione agogica | Intervallo BPM |
| ------------------- | -------------- |
| Largo               | 40 – 60 BPM    |
| Larghetto           | 60 – 66 BPM    |
| Adagio              | 66 – 76 BPM    |
| Andante             | 76 – 108 BPM   |
| Moderato            | 108 – 120 BPM  |
| Allegro             | 120 – 168 BPM  |
| Presto              | 168 – 200 BPM  |
| Prestissimo         | 200 – 208 BPM  |

---

### `time`

**Sintassi:** `{time: N/D}`

Indica il **metro** della canzone (indicazione di misura). N è il numero di tempi per battuta, D il valore della figura di riferimento. Viene visualizzato nell'anteprima (se l'opzione "Mostra metro" è attiva).

```chordpro
{time: 4/4}
{time: 3/4}
{time: 6/8}
```

---

### `beats_time`

**Sintassi:** `{beats_time: ACCORDO=battiti ACCORDO=battiti ...}`

Associa un numero di **battiti** a ciascun accordo della riga immediatamente successiva. I token hanno forma `ACCORDO=N`, dove `N` è un intero positivo. Gli accordi si scrivono come nella riga di testo (nel confronto maiuscole, minuscole e parentesi tonde non contano). Il trattino indica il **minore** (`La-` = La minore); il bemolle si scrive con `b` (`Lab` = La♭).

L'associazione è **posizionale**: il primo token si riferisce al primo accordo `[...]` della riga, il secondo al secondo, e così via. Se il numero di token è inferiore al numero di accordi, i restanti accordi non ricevono durata.

```chordpro
{beats_time: Do=4 Sol=2 La-=2}
[Do]Prima par[Sol]te bre[La-]ve
```

I valori di durata vengono mostrati nell'anteprima accanto agli accordi (se l'opzione **Mostra durate battiti** è attiva nel menu Visualizza). Colore, dimensione e modalità di visualizzazione sono configurabili in *Preferenze → Formato → Durate battiti*.

> La direttiva agisce solo sulla riga successiva; non ha effetto su righe più distanti. Per la durata complessiva della canzone usare `{duration:}` (sezione 4).

---

### `voicing`

**Sintassi:** `{voicing: NOTE NOTE ...}`

Scrive le **note dell'accordo** (rivolto o disposizione) **sopra** ciascun accordo della riga immediatamente successiva, in modo analogo a `{beats_time:}` ma con testo invece dei battiti. L'associazione è **posizionale**: una voce per ogni accordo `[...]` della riga, separate da spazi. Le note di una stessa voce si separano con `-` (o `,`) e possono essere in notazione italiana o inglese, con `#` e `b` (`DO-MI-SOL`, `RE#-FA#-LA#`, `C-E-G`).

```chordpro
{voicing: DO-MI-SOL MI-SOL-DO - SOL-DO-MI}
[DO]Nel [DO]mezzo del [FA]cam[DO]mino
```

Sopra il primo accordo compare `DO MI SOL` (posizione fondamentale), sopra il secondo `MI SOL DO` (primo rivolto), il terzo non riceve nessuna scritta e il quarto mostra `SOL DO MI` (secondo rivolto).

- Una voce formata dal solo `-` (oppure `_` o `.`) significa **nessuna scritta** su quell'accordo.
- Una voce tra **parentesi tonde**, `(DO-MI-SOL)`, viene mostrata tra **parentesi quadre**, `[DO MI SOL]`, per separare bene le note di accordi vicini. Nel file non si possono scrivere le quadre: dentro una direttiva verrebbero scambiate per accordi.
- Le note non valide vengono ignorate; una voce che resta senza note equivale a `-`.

**Opzioni** (facoltative, si scrivono prima delle voci):

| Opzione | Valori | Descrizione |
|---|---|---|
| `colour=` (anche `color=`) | esadecimale con o senza `#` (`C85A00`) oppure un nome (`red`) | Colore del testo. Senza l'opzione vale il colore predefinito `#C85A00` |
| `size=` | `small`, `medium`, `large` | Dimensione del testo rispetto al font dell'accordo: `small` 55 %, `large` 90 %. `medium` è quella predefinita del programma (70 % se non modificata) e non va scritta |

```chordpro
{voicing: colour=0066CC size=small DO-MI-SOL (MI-SOL-DO) - SOL-DO-MI}
```

**Inserimento dal menu:** *Inserisci → Note e rivolto accordo {voicing:}…* apre una finestra che parte dagli accordi della riga e propone per ciascuno la posizione fondamentale e i rivolti (fino al 2° rivolto per le triadi, fino al 3° per gli accordi di settima). Con un accordo col basso (`DO/MI`) la proposta parte dal basso indicato. Sono riconosciuti accordi maggiori, minori, diminuiti, aumentati, `sus2`/`sus4`, `6`, `7`, `maj7`, `m7` e `dim7`; le estensioni oltre la settima (`9`, `11`, `13`, `add9`) non aggiungono note. Con il cursore dentro una `{voicing:}` esistente, il comando *Modifica direttiva* del menu contestuale riapre la finestra e sostituisce il valore.

**Visualizzazione nell'anteprima:** la voce **Visualizza → Note accordo {voicing}** (e il corrispondente pulsante della barra Visualizza) mostra o nasconde le note nella Pagina Songpress++. La scelta viene ricordata tra una sessione e l'altra. Agisce solo sull'anteprima: il testo del brano non cambia. Il pulsante di inserimento nella barra Inserisci si può nascondere da *Opzioni → Toolbar → Inserisci*.

> La direttiva agisce solo sulla riga successiva; non ha effetto su righe più distanti. Per assegnare le note a più righe, inserire una `{voicing:}` prima di ognuna.

---

## 7. Formattazione del testo

Questi comandi modificano l'aspetto del testo cantato a partire dal punto in cui compaiono. I valori si applicano per il resto della canzone o fino a un nuovo comando dello stesso tipo. Usati senza valore, **ripristinano il valore predefinito**.

### `textsize`

**Sintassi:** `{textsize: N}` oppure `{textsize}` per reset

Imposta la **dimensione del font** del testo in punti tipografici. Il valore deve essere un numero intero positivo.

```chordpro
{textsize: 14}
Testo più grande
{textsize}
Testo di dimensione normale
```

---

### `textfont`

**Sintassi:** `{textfont: NomeFont}` oppure `{textfont}` per reset

Imposta il **font** del testo cantato. Il nome deve corrispondere esattamente a un font installato nel sistema.

```chordpro
{textfont: Georgia}
Testo con font serif
{textfont}
```

---

### `textcolour` / `textcolor`

**Sintassi:** `{textcolour: #RRGGBB}` oppure `{textcolour: nome_colore}`

Imposta il **colore** del testo cantato. Accetta valori esadecimali CSS (`#FF0000`) o nomi colore inglesi (`red`, `blue`, ecc.).

```chordpro
{textcolour: #CC0000}
Testo in rosso
{textcolour: black}
```

---

### `linespacing`

**Sintassi:** `{linespacing: N}` oppure `{linespacing: N rel}`, oppure come attributo in `{start_of_grid}`

Imposta la **spaziatura extra** in pixel tra le righe di testo. Quando usato come attributo di `{start_of_grid}`, si applica solo a quel blocco griglia.

```chordpro
{linespacing: 6}
{linespacing: 13 rel}
```

**Opzione `rel`** (modalità relativa): con `{beats_time}` attivo, i numeri di battito formano una banda sopra gli accordi che di norma si **aggiunge** al passo di riga. Aggiungendo `rel`, quella banda **non** viene conteggiata: gli N px sono misurati dalla riga accordi alla riga di testo, escludendo i beats, che vengono disegnati dentro lo spazio del `linespacing`. Utile per mantenere l'interlinea costante tra righe con e senza battiti. Se N è più piccolo dell'altezza dei numeri, questi possono avvicinarsi molto al testo della riga superiore.

---

## 8. Formattazione degli accordi

### `chordsize`

**Sintassi:** `{chordsize: N}` oppure `{chordsize}` per reset

Imposta la **dimensione del font** degli accordi in punti tipografici. Analogamente a `textsize`, si applica da quel punto in avanti.

```chordpro
{chordsize: 11}
[C]Accordo più [G]piccolo
{chordsize}
```

---

### `chordfont`

**Sintassi:** `{chordfont: NomeFont}` oppure `{chordfont}` per reset

Imposta il **font** degli accordi. Utile per distinguere visivamente accordi e testo con famiglie tipografiche diverse.

```chordpro
{chordfont: Arial Bold}
```

---

### `chordcolour` / `chordcolor`

**Sintassi:** `{chordcolour: #RRGGBB}` oppure `{chordcolour: nome_colore}`

Imposta il **colore** degli accordi. Stesso formato di `textcolour`.

```chordpro
{chordcolour: #0055AA}
[C]Accordo [G]blu
{chordcolour: black}
```

---

### `chordtopspacing`

**Sintassi:** `{chordtopspacing: N}` oppure come attributo in `{start_of_grid}`

Imposta lo **spazio extra in pixel tra la riga degli accordi e il testo** sottostante. Aumentandolo si crea più respiro visivo. Quando usato come attributo di `{start_of_grid}`, si applica solo a quel blocco griglia.

```chordpro
{chordtopspacing: 8}
```

---

## 9. Diagrammi e immagini

### `define`

**Sintassi:** `{define: NomeAccordo base-fret N frets X N N N N N}`

Definisce un **diagramma di chitarra** personalizzato per un accordo. Il formato segue lo standard ChordPro:
- `base-fret N` indica il tasto di partenza del diagramma
- `frets` elenca la posizione del dito su ciascuna corda (da bassa ad alta): `X` = corda non suonata, `0` = corda a vuoto, numero = tasto

```chordpro
{define: C base-fret 1 frets X 3 2 0 1 0}
{define: Barre7 base-fret 7 frets 1 1 1 1 1 1}
```

Il diagramma viene visualizzato nell'anteprima (se l'opzione "Mostra diagrammi chitarra" è attiva) sopra la prima occorrenza dell'accordo nella canzone.

---

### `taste`

**Sintassi:** `{taste: NomeAccordo[^|v] [start=Nota] [octave=both|one] [middlec=show|label|both|hide]}`

Mostra la **tastiera di pianoforte** con le note dell'accordo evidenziate (funzione Klavier). È l'equivalente pianistico di `define`. La tastiera viene renderizzata graficamente con i tasti premuti colorati.

```chordpro
{taste: Cmaj7}
{taste: Am}
{taste: Si start=Si}
{taste: MI- start=SI octave=one middlec=show}
```

**Opzioni:**

- `start=Nota` — nota di partenza della tastiera (nota naturale, `Do..Si` o `C..B`). Predefinito: `Do`. Partendo da una nota diversa da `Do`/`Fa` viene aggiunto un ottavo tasto bianco in fondo (l'ottava della nota iniziale) per mostrare tutti i tasti neri.
- `octave=both|one` — nelle tastiere a 8 tasti la nota iniziale compare a entrambe le estremità: `both` (predefinito) la evidenzia su entrambe, `one` solo su quella di sinistra. Ininfluente con `start=Do`/`Fa`.
- `middlec=show|label|both|hide` — segna il tasto DO (il Do centrale) come riferimento visivo: `show` con un **puntino**, `label` con la **scritta** del nome del DO nella notazione scelta, `both` con entrambi; `hide` (predefinito) non mostra nulla. Sinonimi: `dot`, `on`, `yes`, `1` (= `show`); `name`, `text` (= `label`); `dotlabel` (= `both`); `off`, `no`, `0` (= `hide`). Il nome `middlec` va scritto in minuscolo, altrimenti l'opzione viene ignorata e il controllo sintassi segnala un errore; nei valori maiuscole e minuscole non contano. Ha senso solo quando `start=` è diverso da `Do`. Nelle finestre di inserimento si sceglie tra puntino, scritta e puntino e scritta. Il colore del segno si sceglie dal quadratino colorato accanto alla casella *Mostra il Do centrale* (impostazione generale, grigio scuro `#464646` di default).
- `^` / `v` dopo il nome dell'accordo (es. `Do^`, `Sol-v`) — mostra una **freccia** di direzione (su/giù) sulla tastiera, come per gli accordi nel testo.

**Più tastiere e righe:** le direttive `{taste:}` / `{fingering:}` consecutive vengono disposte affiancate sulla stessa riga. Lasciando una **riga vuota** nell'editor tra due direttive, la tastiera successiva va su una **nuova riga** sotto; senza riga vuota il layout resta invariato.

```chordpro
{taste: LA-}
{taste: DO}

{taste: MI-}
```

> Il colore dei tasti evidenziati è configurabile in *Preferenze → Formato → Colore tasti Klavier*.

---

### `fingering`

**Sintassi:** `{fingering: NomeAccordo[^|v] [hand=R|L] [start=Nota] [octave=both|one] [middlec=show|label|both|hide] N=Nota [N=Nota ...]}`

Mostra la **tastiera di pianoforte** di un accordo con la **diteggiatura numerata**: il numero del dito corrispondente compare nella parte bassa di ogni tasto indicato. Estende `{taste}` aggiungendo una mappa dito→nota.

Il formato è: nome dell'accordo, seguito da coppie `numero_dito=nota` (es. `1=Do`, `2=Mi`, `3=Sol`) e dai token opzionali `hand=`, `start=`, `octave=` (in qualsiasi ordine). Il KlavierRenderer interpreta la mappa e disegna i numeri sui tasti. Il colore dei numeri è configurabile nelle preferenze.

```chordpro
{fingering: Am 1=Do 2=Mi 3=La}
{fingering: C 1=Mi 2=Sol 3=Do}
{fingering: Si hand=R start=Si 1=Si 2=Re# 3=Fa#}
{fingering: LA- hand=R start=RE middlec=show 1=Do 2=Mi 5=La}
```

**Opzioni** (comuni a `{taste}`, più `hand=`):

- `hand=R|L` — mostra l'etichetta della mano (destra/sinistra) sopra la tastiera, sopra il nome dell'accordo. Case-insensitive.
- `start=Nota` — nota di partenza della tastiera; vedi `{taste}`.
- `octave=both|one` — evidenziazione della nota iniziale nelle tastiere a 8 tasti; vedi `{taste}`.
- `middlec=show|label|both|hide` — segno sul Do centrale quando la partenza non è `Do`; vedi `{taste}`. Se sul tasto DO c'è anche il numero di un dito, il numero viene spostato sopra il segno.
- `^` / `v` dopo il nome dell'accordo — freccia di direzione; vedi `{taste}`.

> I comandi `{taste}` e `{fingering}` utilizzano la stessa lista interna (`klavier_list`): possono coesistere liberamente nello stesso file.

---

### `image`

**Sintassi:**
```
{image: percorso/file.png [width=N] [height=N] [scale=N] [align=left|center|right] [border[=N]]}
```

Inserisce un'**immagine** nel corpo della canzone. Il percorso può essere assoluto o relativo alla posizione del file `.crd`. Parametri opzionali:

| Parametro | Descrizione | Default |
|---|---|---|
| `width=N` | Larghezza in punti logici (0 = automatica) | `0` |
| `height=N` | Altezza in punti logici (0 = automatica) | `0` |
| `scale=N` | Fattore di scala (es. `0.5` = 50%, `2` = 200%) | `1.0` |
| `align=left\|center\|right` | Allineamento orizzontale | `center` |
| `border` / `border=N` | Aggiunge un bordo; N è lo spessore (senza N default=1) | nessun bordo |

Le parole chiave `left`, `center`, `right` possono essere usate anche da sole senza il prefisso `align=`.

```chordpro
{image: img/logo.png width=200 align=center}
{image: foto.jpg scale=0.5 border=2}
{image: copertina.png left}
```

---

## 10. Accordi inline

Gli accordi non sono comandi `{...}` ma si inseriscono tra **parentesi quadre** `[...]` direttamente nel testo, nel punto esatto in cui cadono sull'ultima sillaba.

**Sintassi:** `[Accordo]testo`

```chordpro
[C]Testo della can[G]zone con ac[Am]cordi [F]inline
```

**Notazioni supportate:**
- **Inglese:** `C`, `Dm`, `G7`, `Am/E`, `F#m`, `Bb`, `Cmaj7`, `Csus4`, ecc.
- **Italiana:** `Do`, `Rem`, `Sol7`, `Lam/Mi`, `Fa#m`, `Sib`, ecc.

Gli accordi vengono visualizzati **sopra** il testo (o sotto, se configurato nelle preferenze). La posizione verticale è definita dall'opzione *Accordi sopra/sotto* nel menu Formato.

### Integra accordi

Il comando **Integra accordi** (menu **Modifica → Integra accordi**) converte automaticamente in sintassi ChordPro il formato "accordi su riga separata + testo sulla riga successiva", tipico dei file `.txt` copiati dal web o da altri software.

**Come funziona:** se la riga corrente contiene solo accordi (senza testo cantato) e la riga successiva contiene solo testo, il comando fonde le due righe producendo la notazione `[Accordo]parola` standard di ChordPro.

**Esempio — prima dell'integrazione:**
```
C       G       Am      F
Testo della canzone qui
```

**Esempio — dopo l'integrazione:**
```chordpro
[C]Testo [G]della [Am]canzone [F]qui
```

> Posizionare il cursore sulla riga degli accordi prima di eseguire il comando. Utile per convertire rapidamente spartiti copiati da fonti esterne senza dover reinserire manualmente ogni accordo.

---

## 11. Commenti di riga

Le righe che iniziano con `#` sono **commenti** e vengono completamente ignorate dal renderer. Possono essere usate per note interne al file o per disattivare temporaneamente una riga.

```chordpro
# Questa riga non viene visualizzata
# {new_page} — questo salto di pagina è disabilitato
{t: La mia canzone}
```

Un `#` che appare **all'interno di una riga** (non all'inizio) viene trattato come commento inline: tutto ciò che segue il `#` (al di fuori di `[...]` e `{...}`) viene ignorato.

---

## 12. Preferenze dell'applicazione

Le preferenze si aprono dal menu **Strumenti → Preferenze** (o con la scorciatoia corrispondente). La finestra è organizzata in sette schede (tab).

---

### Scheda Generale

#### Gruppo: Font editor

| Impostazione | Tipo | Default | Descrizione |
|---|---|---|---|
| **Font editor** | ComboBox | font monospace di sistema | Font usato nell'editor di testo per la digitazione del codice ChordPro. |
| **Dimensione** | ComboBox | 12 | Dimensione in punti del font dell'editor (valori: 7, 8, 9, 10, 11, 12, 13, 14, 16, 18, 20). |
| **Colore sfondo editor** | Colore (#HEX) | `#FFFFFF` | Colore di sfondo dell'area di testo dell'editor. Il bottone **Pick…** apre il selettore colori con palette personalizzata salvata. |
| **Colore selezione** | Colore (#HEX) | `#C0C0C0` | Colore di evidenziazione del testo selezionato nell'editor. |
| **Colore barra Editor** | Colore (#HEX) | `#4682C8` | Colore base della barra del titolo del pannello **Editor**. La sfumatura attivo/inattivo viene calcolata automaticamente da questo colore. |
| **Colore barra Anteprima** | Colore (#HEX) | `#329B82` | Colore base della barra del titolo del pannello **Anteprima**. |

Un'area di anteprima live mostra in tempo reale come appare il testo con le impostazioni correnti di font, sfondo e selezione.

#### Gruppo: Canzone (Song)

| Impostazione | Tipo | Default | Descrizione |
|---|---|---|---|
| **Notazione predefinita** | Choice | inglese | Notazione musicale predefinita per gli accordi: inglese (C, D, E…) o italiana (Do, Re, Mi…). Usata per il riconoscimento automatico e la trasposizione. |
| **Estensione file predefinita** | Choice | `crd` | Estensione predefinita per il salvataggio dei file: `crd`, `cho`, `chordpro`, `chopro`, `pro`, `tab`. |
| **Lingua** | ComboBox con bandiera | sistema | Lingua dell'interfaccia di Songpress++. La modifica ha effetto al prossimo riavvio. |

#### Gruppo: Generali (General)

| Impostazione | Tipo | Default | Descrizione |
|---|---|---|---|
| **Cancella file recenti** | Bottone | — | Cancella immediatamente la lista dei file aperti di recente dal menu File. |
| **Mostra anteprima di stampa prima di stampare** | Checkbox | ✔ attivo | Se attivo, apre l'anteprima di stampa prima di inviare alla stampante. |
| **Abilita intellisense direttive (Ctrl+Spazio)** | Checkbox | ✔ attivo | Abilita il suggerimento automatico delle direttive `{...}` durante la digitazione. Si può attivare o disattivare anche con un clic su **Intellisense** nella barra di stato (vedi sotto). |
| **Abilita multi-cursore (Alt+Clic, Ctrl+D)** | Checkbox | ✗ disattivo | Abilita la modalità multi-cursore nell'editor: Alt+Click aggiunge un cursore, Ctrl+D seleziona la prossima occorrenza della parola selezionata. Si può attivare o disattivare anche con un clic su **Multicursore** nella barra di stato (vedi sotto). |
| **Salva dimensione e posizione finestra all'uscita** | Checkbox | ✔ attivo | Se attivo, memorizza dimensione, posizione e stato massimizzato della finestra principale alla chiusura e le ripristina alla riapertura. |

#### Gruppo: Indicatori barra di stato

Nella barra di stato, in basso, compaiono gli indicatori **Intellisense** e **Multicursore**, ciascuno preceduto da un pallino colorato: un **clic** sul nome li attiva o disattiva subito, senza aprire le Opzioni, e lo stato viene salvato. Il passaggio del mouse mostra un suggerimento.

| Impostazione | Tipo | Default | Descrizione |
|---|---|---|---|
| **Colore del pallino se attivo** | Colore (#HEX) | `#00AA00` | Colore del pallino quando la funzione è attiva. Il bottone **Pick…** apre il selettore colori. |
| **Colore del pallino se disattivo** | Colore (#HEX) | `#E53935` | Colore del pallino quando la funzione è disattivata. |

---

### Scheda Correz. automatiche (AutoAdjust)

Songpress++ può offrire correzioni automatiche quando rileva determinati pattern nel testo incollato o digitato.

| Impostazione | Tipo | Default | Descrizione |
|---|---|---|---|
| **Proponi rimozione righe vuote** | Checkbox | ✔ attivo | Se il testo incollato contiene righe vuote spurie (tipiche delle canzoni copiate da siti web), Songpress++ propone di rimuoverle automaticamente. |
| **Proponi conversione da formato tab** | Checkbox | ✔ attivo | Se rileva che il testo è in formato tab (accordi su una riga, testo sulla successiva), propone la conversione automatica in ChordPro. |
| **Proponi trasposizione per semplificare gli accordi** | Checkbox | ✗ disattivo | Se la canzone usa accordi difficili e esiste una tonalità più semplice, propone la trasposizione automatica. |

Sotto i tre checkbox è presente un pannello scorrevole con i **gruppi di accordi facili** configurabili con uno slider per ciascun gruppo (es. accordi aperti, accordi con barrè al I tasto, ecc.). Ogni slider indica quanto "peso" dare a quel gruppo nel calcolo della difficoltà.

---

### Scheda Formato (Format)

#### Gruppo: Titolo e struttura

| Impostazione | Tipo | Intervallo | Default | Descrizione |
|---|---|---|---|---|
| **Spessore linea sotto il titolo** | SpinCtrl | 1–5 | 4 | Spessore in pixel della linea decorativa sotto il titolo della canzone nell'anteprima. |
| **Spessore riquadro numero strofa** | SpinCtrl | 1–5 | 1 | Spessore in pixel del riquadro attorno al numero della strofa nell'anteprima. |

#### Gruppo: Accordi e tempo

| Impostazione | Tipo | Default | Descrizione |
|---|---|---|---|
| **Colore tasti Klavier** | Colore (#HEX) | `#D23C3C` | Colore dei tasti evidenziati nella tastiera Klavier (diagramma pianoforte resa da `{taste:}`). |
| **Dimensione icone tempo** | RadioButton | 24×24 | Dimensione delle icone grafiche del tempo (`{tempo:`, ecc.) nell'anteprima. Valori: 16×16, 24×24, 32×32 pixel. |

#### Gruppo: Griglia accordi — `{start_of_grid}`

| Impostazione | Tipo | Default | Descrizione |
|---|---|---|---|
| **Modalità di visualizzazione** | RadioButton | Tabella pipe | Modalità di visualizzazione delle griglie accordi (vedi sotto). |
| **Etichetta griglia predefinita** | TextCtrl | `Grid` | Etichetta mostrata accanto al blocco griglia quando `{start_of_grid}` non specifica un'etichetta esplicita. |
| **Barra spazio inserisce \| (modalità pipe)** | Checkbox | ✔ attivo | Quando attivo, premere Barra Spazio dentro un blocco `{start_of_grid}` inserisce il carattere `|` anziché uno spazio, facilitando la digitazione in modalità pipe. |
| **size=N agisce su** | RadioButton | Larghezza e altezza | Controlla a quali dimensioni della cella si applica il moltiplicatore `size=N` della direttiva `{start_of_grid}`: larghezza e altezza, solo larghezza, solo altezza. |

**Modalità di visualizzazione griglia:**

| Opzione | Aspetto | Descrizione |
|---|---|---|
| **Tabella con pipe** | `\| C \| G \| Am \| F \|` | Le battute sono separate da caratteri `\|`. Modalità predefinita. |
| **Spaziatura semplice** | `C   G   Am  F` | Le celle sono affiancate con spazio proporzionale, senza separatori. |
| **Tabella con bordi** | celle con bordi grafici | Ogni battuta è racchiusa in una cella con bordo grafico visibile. |

---

### Scheda Anteprima (Songpress++ Preview)

Queste impostazioni controllano il comportamento del pannello di anteprima in tempo reale.

| Impostazione | Tipo | Default | Descrizione |
|---|---|---|---|
| **Mostra indicatore pagina (es. 'Pagina 1 di 3')** | Checkbox | ✔ attivo | Mostra o nasconde il contatore di pagina in alto a destra del pannello anteprima (es. "Pagina 1 di 3"). |
| **Sfondo grigio nell'anteprima (stile pagina)** | Checkbox | ✔ attivo | Mostra l'anteprima su sfondo grigio con la pagina bianca al centro, simulando un foglio stampato. Se disattivato, lo sfondo è bianco uniforme. |
| **Ritarda aggiornamento anteprima durante la digitazione** | Checkbox | ✔ attivo | Ritarda il ridisegno dell'anteprima fino a una breve pausa nella digitazione, migliorando le prestazioni su file lunghi. Se disattivato, l'anteprima si aggiorna a ogni tasto. |
| **Doppio clic nell'anteprima salta alla riga sorgente** | Checkbox | ✔ attivo | Facendo doppio clic su una parola o un accordo nell'anteprima, il cursore dell'editor salta alla riga corrispondente nel sorgente ChordPro. |
| **Imposta dimensione minima del pannello anteprima all'avvio (370×520)** | Checkbox | ✔ attivo | Impedisce al pannello anteprima di essere ridimensionato sotto 370×520 pixel. Utile per evitare che l'anteprima diventi troppo piccola da leggere. |

---

### Scheda Guida rapida (Quick guide)

Configura il visualizzatore della guida rapida integrata di Songpress++.

#### Gruppo: Visualizzatore Markdown

| Impostazione | Tipo | Default | Descrizione |
|---|---|---|---|
| **Visualizzatore Markdown** | Choice | Automatico | Motore usato per renderizzare la guida in Markdown: **Automatico** (prova python-markdown, poi mistune, poi parser integrato), **python-markdown**, **mistune**, **Parser integrato**. |

---

### Scheda Menu contestuale (Context menu)

Permette di personalizzare quali voci appaiono nel **menu contestuale** (tasto destro) dell'editor. Ogni voce può essere abilitata o disabilitata individualmente.

#### Gruppo: Cronologia

| Voce | Default |
|---|---|
| Annulla | ✔ |
| Ripristina | ✔ |

#### Gruppo: Modifica

| Voce | Default |
|---|---|
| Taglia | ✔ |
| Copia | ✔ |
| Incolla | ✔ |
| Elimina | ✔ |

#### Gruppo: Azioni speciali

| Voce | Default | Descrizione |
|---|---|---|
| Incolla accordi | ✔ | Incolla solo gli accordi dal testo copiato, sovrascrivendo quelli presenti. |
| Propaga accordi strofa | ✔ | Propaga lo schema accordi della strofa corrente a tutte le strofe con lo stesso schema. |
| Propaga accordi ritornello | ✔ | Come sopra, per il ritornello. |
| Copia solo testo | ✔ | Copia il testo senza accordi negli appunti. |
| Integra accordi | ✔ | Fonde la riga corrente (accordi separati) con la riga di testo successiva, producendo la notazione `[Accordo]parola` ChordPro standard. |

#### Gruppo: Selezione

| Voce | Default |
|---|---|
| Seleziona tutto | ✔ |

---

### Scheda Associazioni file (File associations)

Disponibile **solo su Windows**. Permette di associare le estensioni dei file ChordPro a Songpress++ per l'utente corrente, in modo che un doppio clic sul file apra direttamente l'applicazione.

| Estensione | Descrizione |
|---|---|
| `.crd` | Formato principale di Songpress++ |
| `.cho` | ChordPro classico |
| `.chordpro` | ChordPro esteso |
| `.chopro` | Variante ChordPro |
| `.pro` | Abbreviazione ChordPro |
| `.tab` | Formato tab |

I bottoni **Associa tutte** e **Rimuovi tutte** selezionano o deselezionano tutte le estensioni in un solo clic.

> Le modifiche alle associazioni file si applicano immediatamente e riguardano solo l'utente Windows corrente (non richiedono privilegi di amministratore).

---

### Impostazioni dal menu Formato

Alcune impostazioni non si trovano nella finestra Preferenze ma nel menu **Formato** della barra dei menu principale. Vengono salvate automaticamente alla chiusura dell'applicazione.

#### Visualizzazione accordi (slider nella toolbar)

Controlla quante strofe vengono mostrate con gli accordi nell'anteprima.

| Posizione slider | Comportamento |
|---|---|
| 0 — Nessun accordo | Nessuna strofa mostra gli accordi. Utile per la stampa solo testo. |
| 1 — Una strofa per schema | Solo la prima strofa di ogni schema accordale viene mostrata con gli accordi. Le strofe identiche vengono mostrate senza accordi per leggibilità. |
| 2 — Tutta la canzone | Tutti gli accordi di tutte le strofe sono sempre visibili. |

#### Etichette strofe (pulsante nella toolbar)

| Impostazione | Descrizione |
|---|---|
| **Mostra etichette strofe** (toggle) | Mostra o nasconde le etichette numerate delle strofe e i riquadri del ritornello nell'anteprima e in stampa. |

#### Posizione accordi

| Impostazione | Descrizione |
|---|---|
| **Accordi sopra** | Gli accordi vengono visualizzati sopra la riga di testo corrispondente (comportamento predefinito). |
| **Accordi sotto** | Gli accordi vengono visualizzati sotto la riga di testo. |

#### Indicazione di tempo `{tempo:}` — modalità visualizzazione

Accessibile da **Formato → Indicazione di tempo** (o clic sull'indicazione nell'anteprima). Controlla come viene rappresentato il valore del tempo.

| Modalità | Valore interno | Descrizione |
|---|---|---|
| Icona nota + numero | `1` | Mostra l'icona grafica della nota di riferimento seguita dal valore BPM (es. ♩ = 120). |
| Solo testo | `2` | Mostra solo il numero BPM senza simbolo grafico. |
| Icona metronomo | `3` | Mostra un'icona a forma di metronomo con il valore BPM. |
| Testo semplice | `0` | Mostra il testo in forma compatta (es. "♩=120") senza icona separata. |
| Solo metadato (nascosto) | `-1` | Il valore è memorizzato nel file ma non visualizzato nell'anteprima né in stampa. |

#### Indicazione di metro `{time:}` — visibilità

| Impostazione | Descrizione |
|---|---|
| **Mostra metro** | Se attivo, l'indicazione di metro (es. 4/4, 3/4) viene visualizzata nell'anteprima. |
| **Solo metadato** | Il metro è memorizzato nel file ma non visualizzato. |

#### Tonalità `{key:}` — visibilità

| Impostazione | Descrizione |
|---|---|
| **Mostra tonalità** | Se attivo, la tonalità viene visualizzata nell'anteprima. |
| **Solo metadato** | La tonalità è memorizzata nel file ma non visualizzata. |

---

## 13. Sommario finale

| Comando | Abbreviazione | Categoria | Descrizione sintetica |
|---|---|---|---|
| `{title: ...}` | `{t:}` | Struttura | Titolo della canzone |
| `{subtitle: ...}` | `{st:}` | Struttura | Sottotitolo |
| `{start_of_verse}` / `{end_of_verse}` | `{sov}` / `{eov}` | Struttura | Delimita una strofa con numerazione automatica |
| `{start_verse}` / `{end_verse}` | — | Struttura | Variante alternativa di start_of_verse |
| `{start_verse_num}` / `{end_verse_num}` | — | Struttura | Strofa con numerazione forzata |
| `{start_of_chorus}` / `{end_of_chorus}` | `{soc}` / `{eoc}` | Struttura | Delimita un ritornello |
| `{start_chorus}` / `{end_chorus}` | — | Struttura | Variante alternativa di start_of_chorus |
| `{start_of_bridge}` / `{end_of_bridge}` | `{sob}` / `{eob}` | Struttura | Delimita un bridge |
| `{start_bridge}` / `{end_bridge}` | — | Struttura | Variante alternativa di start_of_bridge |
| `{start_chord}` / `{end_chord}` | — | Struttura | Blocco generico con etichetta personalizzata |
| `{start_of_part}` / `{end_of_part}` | `{sop}` / `{eop}` | Struttura | Sezione generica ChordPro 6 (non numerata) |
| `{verse: ...}` | — | Struttura | Blocco strofa con etichetta specifica |
| `{row}` | `{r}` | Struttura | Riga separatrice vuota |
| `{new_song}` | — | Struttura | Reset completo del renderer |
| `{start_of_tab}` / `{end_of_tab}` | `{sot}` / `{eot}` | Tab/Griglia | Blocco tablatura ASCII con font monospace |
| `{start_of_grid}` / `{end_of_grid}` | `{sog}` / `{eog}` | Tab/Griglia | Blocco griglia accordi per battute (`nolabel` = senza etichetta) |
| `{grid}` | — | Tab/Griglia | Apre un blocco griglia (sinonimo di `{sog}`) |
| `{comment: ...}` | `{c:}` | Annotazioni | Commento visibile in stile normale |
| `{comment_italic: ...}` | `{ci:}` | Annotazioni | Commento in corsivo |
| `{comment_box: ...}` | `{cb:}` | Annotazioni | Commento in riquadro |
| `{artist: ...}` | — | Metadati | Nome artista |
| `{composer: ...}` | — | Metadati | Nome compositore |
| `{lyricist: ...}` | — | Metadati | Nome paroliere — visualizzato con prefisso "Testo:" |
| `{arranger: ...}` | — | Metadati | Nome arrangiatore — visualizzato con prefisso "Arrangiamento:" |
| `{album: ...}` | — | Metadati | Titolo album |
| `{year: ...}` | — | Metadati | Anno di pubblicazione |
| `{duration: ...}` | — | Metadati | Durata della canzone (metadato puro, non visualizzato) |
| `{ccli: ...}` | — | Metadati | Numero licenza CCLI |
| `{copyright: ...}` | — | Metadati | Testo copyright |
| `{key: ...}` | — | Metadati | Tonalità della canzone |
| `{capo: N}` | — | Metadati | Posizione del capotasto |
| `{meta: campo valore}` | — | Metadati | Metadato libero o liturgico; visualizzazione facoltativa |
| `{watermark: ...}` | — | Filigrana | Filigrana per-documento (testo, opacità, angolo, colore…) — di norma impostata dal menu |
| `{new_page}` | `{np}` | Impaginazione | Salto di pagina |
| `{column_break}` | `{colb}` | Impaginazione | Salto di colonna |
| `{tempo: N[,M]}` | — | Musicale | Tempo in BPM (semiminima); M = modalità visualizzazione (0/1/2/3/−1) |
| `{tempo_m: N}` | — | Musicale | Tempo in BPM (minima) |
| `{tempo_mp: N}` | — | Musicale | Tempo in BPM (minima puntata) |
| `{tempo_s: N}` | — | Musicale | Tempo in BPM (semiminima, sinonimo) |
| `{tempo_c: N}` | — | Musicale | Tempo in BPM (croma) |
| `{tempo_sp: N}` | — | Musicale | Tempo in BPM (semiminima puntata) |
| `{tempo_cp: N}` | — | Musicale | Tempo in BPM (croma puntata) |
| `{tempo_label: ...}` | — | Musicale | Indicazione agogica testuale (Allegro, Andante, Lento, …) |
| `{time: N/D}` | — | Musicale | Metro (indicazione di misura) |
| `{beats_time: ACC=N ...}` | — | Musicale | Durata in battiti degli accordi della riga successiva |
| `{voicing: NOTE ...}` | — | Musicale | Note (rivolto) scritte sopra gli accordi della riga successiva; opzioni `colour=` e `size=` |
| `{textsize: N}` | — | Testo | Dimensione font testo |
| `{textfont: ...}` | — | Testo | Font del testo |
| `{textcolour: ...}` | `{textcolor:}` | Testo | Colore del testo |
| `{linespacing: N}` | — | Testo | Spaziatura interlinea extra |
| `{chordsize: N}` | — | Accordi | Dimensione font accordi |
| `{chordfont: ...}` | — | Accordi | Font degli accordi |
| `{chordcolour: ...}` | `{chordcolor:}` | Accordi | Colore degli accordi |
| `{chordtopspacing: N}` | — | Accordi | Spazio tra accordi e testo |
| `{define: ...}` | — | Diagrammi | Diagramma chitarra personalizzato |
| `{taste: ...}` | — | Diagrammi | Tastiera pianoforte (Klavier) |
| `{fingering: ...}` | — | Diagrammi | Tastiera pianoforte con diteggiatura numerata |
| `{image: ...}` | — | Immagini | Inserisce un'immagine |
| `[Accordo]` | — | Accordi inline | Accordo posizionato nel testo |
| Integra accordi | — | Accordi inline | Fonde riga accordi separati + riga testo nella notazione `[Accordo]parola` |
| `# testo` | — | Commenti | Riga di commento (ignorata) |

---

## 14. Sviluppo

### Icone della toolbar: cartelle `img`, `img/32` e `img/vector`

Le icone della toolbar esistono in tre forme, in tre cartelle. La dimensione scelta in *Strumenti → Opzioni... → Generale* decide quale viene usata:

| Dimensione toolbar | Sorgente usata | Se manca |
|---|---|---|
| 16 px | `img/<nome>.png` | – |
| 19 e 21 px | `img/vector/<nome>.svg` | si usa `img/<nome>.png` centrato su un canvas trasparente 19×19 o 21×21 |
| 32 px | `img/32/<nome>.png` | si usa `img/<nome>.png` ingrandito ×2 senza interpolazione |

- **`img/`** contiene i PNG originali a 16×16. Sono la base e il ripiego per tutte le dimensioni, quindi ogni icona deve avere qui il suo PNG. Le immagini di questa guida stanno in `img/GUIDE`.
- **`img/32/`** contiene i PNG già disegnati a 32×32, usati solo per la dimensione "extra large". Un file viene usato solo se misura esattamente 32×32; altrimenti si ripiega sull'ingrandimento ×2, nitido ma meno curato.
- **`img/vector/`** contiene gli SVG, che si adattano a qualsiasi dimensione e restano nitidi a 19 e 21 px. Vengono rasterizzati alla misura esatta con `wx.BitmapBundle.FromSVGFile` (richiede wxPython 4.1.1 o successivo).

Per tutte e tre vale la stessa regola: il nome del file è quello del PNG in `img/`, cambia solo l'estensione. Per esempio `img/save.png`, `img/32/save.png` e `img/vector/save.svg`.

I percorsi partono da `glb.path`: in sviluppo è la cartella dei sorgenti, nella build congelata è la cartella accanto all'eseguibile (come per `guida_*.md` e `img/GUIDE`). Le cartelle `32` e `vector` vanno quindi incluse come dati nel pacchetto o nello script di build, altrimenti nell'app installata le icone ripiegano sempre sui PNG, senza alcun errore.

**Per aggiungere una nuova icona** servono il PNG 16×16 in `img/`, il PNG 32×32 in `img/32/` e lo SVG in `img/vector/`.
