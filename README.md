
<p align="center">
  <img src="logo.svg" alt="Audio Separator GUI" width="400">
</p>

# Audio Separator GUI (Local High-Fidelity)

Interfaccia grafica dark-mode locale per **audio-separator**, progettata per ottenere la massima qualita nella separazione di tracce audio (Voce, Strumentale, Basso, Batteria, Chitarra, Piano) su Windows con supporto CPU (Ryzen / RAM) e GPU AMD (DirectML).

## Funzionalita Principali
- **Qualita Massima (Top SDR):** Selezione automatica dei migliori modelli per ogni singolo strumento (`MelBand RoFormer`, `BS-RoFormer`, `Demucs v4`).
- **Barre di Progresso per Singolo Stem:** Avanzamento dedicato per ogni traccia e modalita sequenziale (*Uno alla volta*) che rende disponibili i file audio appena completati.
- **Interfaccia Moderna & Multilingua:** Tema scuro nativo, logo vettoriale SVG auto-scalante (`tksvg`), tooltip con il nome esatto del modello selezionato e supporto multilingua espandibile tramite `locales.json`.
- **Gestione Automatica File:** Rinomina automatica di `(Other)` in `(Instrumental)` sui modelli voce/strumentale, copia rapida dei log e apertura diretta della cartella di output.

## Requisiti
- Windows 10 / 11 (64-bit)
- Python 3.11+
- FFmpeg installato nel PATH

## Installazione Rapida
```powershell
git clone https://github.com/TUO_USERNAME/TUO_REPO.git
cd TUO_REPO
pip install -r requirements.txt
python gui.py
```

## Aggiungere Nuove Lingue
Apri `locales.json`, duplica un blocco esistente usando il codice ISO della lingua (es. `"sv"` per Svedese) e traduci i valori. La nuova lingua apparira automaticamente nel menu in alto a destra al riavvio.

## Licenza
MIT License
