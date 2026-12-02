1. Dashboard / KojelautaThe Dashboard gives a centralized overview of your indexed library, security posture, cached image previews, and background task history.   Folder Indexing & Progress (Scan Folder)Starts scanning a folder and indexes files into the database (vault.db)Shows live status (Idle or active scan progress) and progress bar updates at the top   Background & Maintenance ControlsRun Background Duplicates: triggers an asynchronous duplicate scan in the backgroundBackup Now: creates a backup snapshot of the database/vault dataRefresh History: reloads the recent run logSummary MetricsFirst row: counts for Images (994), Documents (31), Scripts (62), and Projects (5)Second row: Security score (75 / 100 · Review), Protected items/folders count, Duplicates count (13), and total Indexed files (11276)Cached Image Previews & Recent RunsCached Image Previews (cache/thumbnails): quick visual strip of generated thumbnail previewsRecent Duplicate & Background Runs (vault.db): timestamped log showing group count, removable items, reclaimable space, duration, and statusSuomeksi (tiivistelmä):

![1. Dashboard](docs%2F1.%20Dashboard.png)
Kojelauta kokoaa yhteen indeksoitujen tiedostojen määrät, tietoturvapisteet, välimuistissa olevat esikatselukuvat sekä tausta- ja duplikaattiajojen lokin. Yläpalkista voit skannata kansioita, ajaa duplikaattihaun taustalla, ottaa varmuuskopion ja päivittää ajohistorian. 

2. Projects / Projektit

![2. Projects](docs%2F2.%20Projects.png)
The Projects view lets you group folders into tracked projects, inspect file breakdowns, and clean up generated or backup/derived files.

Adding & Managing Projects (+ Add Project, Inspect, Remove)

Register a project folder and view summary stats such as total files, images, scripts, texts, and derivatives

Click Inspect to analyze the selected project and list its detected derived files, or Remove to unregister the project entry

Derived Files Cleanup (Derivatives Only, Select All, Clean, Clean Selected)

Shows detected derived/export/backup artifacts inside the inspected project (such as backup JSON files or export outputs) with file sizes and paths

Select individual items, toggle Select All, or clean a single item with Clean or batch-clean selected items with Clean Selected

Suomeksi (tiivistelmä):Projektit-näkymässä voit hallita seurattavia projektikansioita (+ Lisää projekti / Poista), tarkastella projektien tiedosto- ja lajijakaumaa (Tarkastele) sekä siivota johdettuja tiedostoja ja varmuuskopioita joko yksitellen tai valituittain.

3. Workspace / Työtila (Master -> Project)The Workspace view lets you manage a central Master folder, browse or import source files, and export copies (with optional image conversion/resizing) into a selected target project.Master Folder & Project ControlsRescan Master, Import to Master, and Set Master Folder manage the central master source pool and show the active master path (e.g., P:/Master)Choose the Target Project, create a new one (+ New Project), or lock/unlock project selection (Lock Project)Master File Search, Filter & SelectionFilter master files by search term or category dropdown (all, etc.) and select a file from the listSelected Master File & Export OptionsDisplays file metadata (name, size, type) and a preview areaConfigure output Format (WEBP, etc.), Size preset (Original, etc.), custom Width x Height, Keep aspect ratio, Quality (JPG/WEBP), Project subfolder, and Output filenameClick Export Copy to Project to copy/export into the target project and view Recent Exports in This Project   Suomeksi (tiivistelmä):

![3. Workspace](docs%2F3.%20Workspace.png)
Työtila-näkymässä hallitset keskitettyä Master-lähdekansiota, suodatat ja valitset tiedostoja sekä viet niistä kopioita valittuun kohdeprojektiin. Oikealla puolella voit säätää vientiasetukset (kuten muodon, koon, laadun ja kohdealikansion) sekä seurata projektin viimeisimpiä vientejä. 

4. Photo Album / Valokuva-albumiThe Photo Album view lets you browse indexed image assets (including .ico icons, PNGs, JPEGs, and other supported image formats), filter and search them, and inspect previews with file metadata.Header & Refresh (Refresh)Shows the total number of indexed images (e.g., 994 images) and reloads the image list from the database/cacheSearch, Category Filter & PaginationFilter images by filename/search text and category dropdown (ALL, etc.)Displays result count and paginated status (Showing 50 of 994 matching (994 total)) to keep scrolling responsiveImage List & Preview & DetailsLeft pane lists each image with a small thumbnail, filename, file size, and folder pathRight pane shows a larger preview under Preview & Details along with metadata (Name, Extension, Size, Folder, and Path)   Suomeksi (tiivistelmä):

![4. Photo album](docs%2F4.%20Photo%20album.png)
Valokuva-albumi-näkymässä voit selata ja suodattaa indeksoituja kuvatiedostoja (mukaan lukien kuvakkeet ja valokuvat) sekä tarkastella niistä esikatselun ja perustiedot oikealla puolella. Lista käyttää sivutusta, jotta isompikin kuvamäärä pysyy sujuvana.

5. Script Library / SkriptikirjastoThe Script Library view lets you search, filter by file extension, preview code, and inspect metadata for indexed script files (such as .sh, .py, .ps1, or batch scripts).Header & Refresh (Refresh)Shows the total number of indexed scripts (e.g., 62 scripts) and reloads the listSearch, Extension Filter & Match CountSearch scripts by name or path (press Enter) and filter by file extension dropdown (e.g., .sh) using FilterShows how many scripts matched out of the total indexed scriptsScript List & Code Preview & DetailsLeft pane lists matching scriptsRight pane displays Code Preview & Details with the script's content and metadata (Name, Extension, Size, Folder, and Path)   Suomeksi (tiivistelmä):

![5. Script library](docs%2F5.%20Script%20library.png)
Skriptikirjasto-näkymässä voit hakea ja suodattaa indeksoituja skriptitiedostoja tiedostopäätteen mukaan sekä esikatsella skriptien sisällön ja sijaintitiedot oikealla puolella. 

6. Assets / ResurssitThe Assets view provides a searchable, filterable index across all tracked files in your library, along with quick text/content previews for supported files.Header & Filter Controls (Category, Search, Filter)Shows the count of matching indexed files (e.g., 11276 matching files)Filter by Category dropdown (All, etc.) and search by filename or path using Search + FilterIndexed File List & Quick Preview (Preview)Displays each file's short category tag, type/extension, file size, and full pathClick Preview on a file to inspect its Indexed Content in the bottom viewer pane   Suomeksi (tiivistelmä):

![6. Assets](docs%2F6.%20Assets.png)
Resurssit-näkymässä selaat ja haet kaikkia indeksoituja tiedostoja kategorian ja hakusanan mukaan sekä tarkastelet tiedostojen indeksoitua sisältöä alaosan esikatseluruudussa.   

7. Duplicates / KaksoiskappaleetThe Duplicates view scans indexed files to detect duplicate groups, lets you choose which copy to keep, and safely removes extra copies (with optional Recycle Bin routing and Master-folder consolidation).   Scan & Cleanup Actions (Find Duplicates, Delete Duplicates (Keep Originals))Starts a duplicate scan across indexed files with live status and progress bar feedbackRemoves non-original copies according to your retention rule once duplicates are found   Retention & Trash OptionsKeep Original: choose which copy is preserved (e.g., Oldest)Move to Recycle Bin (when send2trash is installed): routes deleted duplicates to the OS Recycle Bin instead of permanent deletion   Master Consolidation (Move kept original to Master folder (if not already))Optionally consolidates the preserved original into a selected Target Master folder (such as P:\Master), with quick controls to add a new master (+ Add Master) or manage masters (Masters...)Suomeksi (tiivistelmä):

![7. Duplicates](docs%2F7.%20Duplicates.png)
Kaksoiskappaleet-näkymässä etsit duplikaattiryhmät indeksoiduista tiedostoista, valitset säilytettävän alkuperäisen (esim. vanhimman) ja poistat ylimääräiset kopiot halutessasi roskakorin kautta. Voit myös siirtää säilytettävän kappaleen keskitettyyn Master-kansioon.  

8. Cleanup & Tags / Siivous & TunnisteetThe Cleanup & Tags view scans a chosen folder (optionally including subfolders) to automatically classify and tag clutter candidates such as WhatsApp media, Screenshots, and PDF files for batch protection or cleanup.   Folder Selection & Scanning (Subfolders, Select Folder, Scan)Choose a target folder (such as C:\ or Downloads), toggle recursive scanning via Subfolders, and start a background scan with ScanCategory Filtering & Quick SelectionFilter results using the segmented bar (All, WhatsApp, Screenshot, PDF)Batch-select items with Select WhatsApp or Select Screenshots, or reset checkboxes with Clear SelectionClassified File List & Bottom ActionsEach row shows a checkbox, color-coded category badge, filename, and file sizeThe bottom bar displays the selected file count and total size alongside Protect to Vault and Move Selected to Recycle Bin   Suomeksi (tiivistelmä):

![8. Cleanup & Tags](docs%2F8.%20Cleanup%20%26%20Tags.png)
Siivous & Tunnisteet-näkymässä skannaat valitun kansion (halutessasi myös alikansioineen) ja tunnistat automaattisesti esimerkiksi WhatsApp-tiedostot, kuvakaappaukset ja PDF:t. Voit suodattaa tuloksia, tehdä pikavalintoja ja siirtää valitut tiedostot joko holviin tai roskakoriin.  

9. Protected Folders / Suojatut kansiotThe Protected Folders view lets you designate important folders as protected so they receive extra safeguards during scans, cleanups, or vault operations.Adding & Listing Protected Folders (+ Add Folder)Click + Add Folder to open the folder selection dialog (Select Folder to Protect) and choose a directory to safeguardDisplays an empty state (No protected folders yet.) when no folders are configured, or lists protected directories once added   Suomeksi (tiivistelmä):

![9. Protected folders](docs%2F9.%20Protected%20folders.png)
Suojatut kansiot-näkymässä lisäät tärkeät kansiot (+ Lisää kansio) suojattujen listalle, jotta ne huomioidaan suojattuna kokonaisuutena skannauksissa ja siivoustoiminnoissa.

10. Encrypted Vault / Salattu holvi (Encrypted Folder (AES))The Encrypted Vault view lets you manage AES-encrypted vaults, lock/unlock vault sessions, encrypt files or folders, and decrypt stored items back to disk.Vault Selection & Session ControlsChoose the Active Vault (such as yhet80s_fi) or create a new project vault (+ New Project Vault)Enter the Vault Password and click Unlock / Init to unlock or initialize the vault, or Lock to lock the sessionEncrypting Files & FoldersPaste or enter a Direct Path and click Encrypt Path, or use + Encrypt File and + Encrypt FolderOptionally toggle Delete originals before encryptingDecrypting & Vault Contents ListEnter an item index in # and click Decrypt #, or use Decrypt Latest... and Decrypt All...Displays numbered entries in the vault with original/encrypted paths and byte sizes   Suomeksi (tiivistelmä):

![10. Encrypted Vault](docs%2F10.%20Encrypted%20Vault.png)
Salattu holvi-näkymässä hallitset AES-salattuja holveja (+ Uusi projektiholvi), avaat ja lukitset holvin pääsalasanalla sekä salaat tai purat tiedostoja ja kansioita halutessasi alkuperäiset poistaen. 

11. Vault Explorer / HolviselainThe Vault Explorer view lets you manage files protected inside the vault (such as sensitive keys, credentials, and config files), scan the desktop for sensitive items, toggle automatic monitoring, and preview, restore, or delete stored entries.Top ControlsRemove Original: optionally deletes the source file when adding/protecting itemsAuto-Watcher: toggle automatic background watching for sensitive filesScan Desktop: scans the desktop for sensitive files to protectAdd File: manually adds a file into the vaultReset Vault & Lock Vault: resets the vault contents or locks the active vault sessionProtected Entries & Per-Item Actions (Preview, Restore, Delete)Lists stored entries with filename, size, detection reason/rule match, and timestampUse Preview to inspect content, Restore to recover a file back to disk, or Delete to remove an entry from the vault   Suomeksi (tiivistelmä):

![11. Vault explorer](docs%2F11.%20Vault%20explorer.png)
Holviselain-näkymässä selaat ja hallitset holviin suojattuja tiedostoja (kuten avaimia, tunnuksia ja asetustiedostoja), skannaat työpöydän arkaluontoisten tiedostojen varalta ja käytät Auto-Watcher-valintaa. Jokaiselle merkinnälle löytyy toiminnot Esikatselu, Palauta ja Poista, ja yläpalkista voit lukita tai nollata holvin.

12. Key Vault / AvainholviThe Key Vault view stores encrypted secrets such as API keys, tokens, recovery/backup codes, and account credentials in an unlocked vault session.   Session & Entry Controls (+ Add Entry, Lock Vault)Shows vault lock state (Unlocked / Locked) at the topAdd new secrets via + Add Entry or lock the vault with Lock VaultSearch & Category FilterFilter entries by search query or category dropdown (All, API Keys, Backup Codes, etc.)Secret Entries & Per-Item Actions (Copy, Show, Edit, Delete)Displays category tags, title, optional URL/username metadata, and masked secret preview (including multi-line indicators such as (10 lines))Use Copy to copy a secret to the clipboard, Show to reveal/hide it, Edit to update fields, or Delete to remove an entry   Suomeksi (tiivistelmä):

![12. Key Vault](docs%2F12.%20Key%20Vault.png)
Avainholvi-näkymässä säilytät salattuna esimerkiksi API-avaimet, tokenit, varmuuskoodit ja tunnukset. Voit lisätä merkintöjä (+ Lisää merkintä), suodattaa niitä kategorian tai haun mukaan, kopioida salaisuuksia leikepöydälle (Kopioi), näyttää/piilottaa ne (Näytä), muokata (Muokkaa) tai poistaa (Poista) sekä lukita holvin (Lukitse holvi)

13. Bulk Mover / Massasiirto (Bulk Mover (Multi-Folder / App))The Bulk Mover view lets you plan and execute batch moves of multiple folders or files into a target destination while checking available disk space and optionally updating .lnk shortcuts.   Destination & Execution ControlsSet or browse the Destination folder (e.g., P:/Master) and view summary status at top right (Planned ... | Space: OK)Toggle Overwrite if exists and Update .lnkClick Plan & Check Space to preview the move plan and verify free disk space, then Execute Batch Move to run the batch operationSource Selection (+ Add Source Folder, + Add Source File, Clear Sources)Add folders or individual files to the Source Paths list (one path per line) or clear the listMove Plan & Execution LogDisplays destination, total planned size, available free space, numbered planned operations, and execution log outputSuomeksi (tiivistelmä):

![13. Bulk Mover](docs%2F13.%20Bulk%20Mover.png)
Massasiirto-näkymässä valitset siirrettävät kansiot ja tiedostot, määrität kohdekansion ja asetukset (Korvaa jos olemassa, Päivitä .lnk-pikakuvakkeet), tarkistat levytilan ja siirto-ohjelman (Suunnittele ja tarkista tila) ja suoritat siirron (Suorita massasiirto).

14. Security Center / TietoturvakeskusThe Security Center view summarizes your overall security posture, vault lock status, actionable recommendations, and tag coverage across stored secrets.Top Cards & Refresh (Refresh)Security Score: displays the current score and status label (e.g., 45 / 100 · Attention) with a visual progress barKey Vault Status: shows whether the vault is Unlocked or Locked, along with loaded entry and protected folder countsQuick ActionsFast navigation buttons to Open Key Vault, Protected Folders, and Review DuplicatesFindings & RecommendationsHighlights security gaps and actionable warnings (such as entries missing a secret value, missing #backup / #recovery tags, or no protected folders configured)Important Tags CoverageTracks entry counts for key tags such as #critical, #backup, #recovery, #license, #apikey, #certificate, #ssh, and #private_keySuomeksi (tiivistelmä):

![14. Security Center](docs%2F14.%20Security%20Center.png)
Tietoturvakeskus-näkymässä näet kokonaistietoturvapisteet, avainholvin tilan ja pikatoiminnot (Avaa avainholvi, Suojatut kansiot, Tarkista kaksoiskappaleet). Lisäksi näkymä listaa havaitut puutteet ja suositukset sekä näyttää tärkeiden tunnisteiden (kuten #backup, #recovery, #apikey, #ssh) kattavuuden.  

15. AI Hub / TekoälykeskusThe AI Hub view provides an AI assistant chat interface integrated with Asset Vault (such as Gemini models), complete with quick prompts, vault key integration, and conversation controls.Status Badge & Top Controls (AI Settings, Clear Chat, Open Key Vault)Displays provider/model readiness status at the top (e.g., GEMINI Ready (gemini-flash-lite-latest))Configure AI provider/model settings via AI Settings, reset the conversation with Clear Chat, or jump to Open Key Vault when unlocking API keysQuick PromptsOne-click prompt presets such as Analyze Security Status and Cleanup Suggestions to quickly ask for vault or file organization insightsChat Thread & Message Composer (Send)Shows system/status messages, user prompts, and assistant replies in a scrollable logType a message in the bottom input bar and press Send (or Enter) to chat with the assistant   Suomeksi (tiivistelmä):

![15. AL Hub](docs%2F15.%20AL%20Hub.png)
Tekoälykeskus-näkymässä keskustelet Asset Vaultiin integroidun tekoälyavustajan kanssa. Yläpalkista näet mallin tilan, avaat AI-asetukset, tyhjennät keskustelun (Tyhjennä keskustelu) tai siirryt avainholviin (Avaa avainholvi). Pikakehotteilla (Analysoi tietoturvatila, Siivousehdotukset) saat nopeasti apua tiedostojen ja tietoturvan läpikäyntiin.

16. Settings / AsetuksetThe Settings view configures appearance, language, default scan targets, project security toggles, background/automation schedules, backups, and AES vault password management.   General (Theme Mode, Language, Default Scan Folder)Choose the appearance mode (e.g., dark), select interface language (en / fi) and apply it, and set or browse the default scan folder (such as P:/)Save general preferences to data/settings.jsonProject SecurityToggle optional password protection when creating new projectsBackground Runs, Cloud Files & Idle/Night RunsPause automatic background/scheduled runs (manual runs only), skip cloud-only files (OneDrive / Google Drive), and automatically back up vault.db before duplicate scansTrigger idle/night runs or manual backups immediately, and save automation settingsAES Vault Password ManagementSelect a target vault (such as default), refresh/load vault info, and update or set vault passwordsSuomeksi (tiivistelmä):

![16. Settings 1-2](docs%2F16.%20Settings%201-2.png)

![16. Settings 2-2](docs%2F16.%20Settings%202-2.png)
Asetukset-näkymässä määrität teematilan, käyttöliittymäkielen ja oletusskannauskansion (data/settings.json), projektien salasanavaatimuksen, tausta-/lepoaikojen ajot ja varmuuskopioinnin sekä AES-holvien salasananhallinnan.

16. Settings (Lower Sections) / Asetukset (alaosat)The lower portion of Settings covers AES vault password updates, local profile details, the secondary password vault, and AI provider configuration.   AES Vault Password Action (Change Vault Password)Commits the vault password change after entering current, new, and confirmation passwordsUser Profile & Password VaultToggle Use Windows username to auto-fill the system username or enter a custom Username / Name and Email, then save with Save ProfileUnlock, lock, or change the Master Password for the password vault, add entries (Title, optional User / Email, Password, + Add), inspect entries in the log box, or copy/delete by index (#, Copy Password #, Delete #)AI Hub & Connected ProvidersChoose the Active Provider (gemini, openai, claude, github_models, or ollama), set Default Model and optional Base URL, and store API keys or tokens in Key Vault via API Key / Token + Save Key to Vault (or save AI settings below)Suomeksi (tiivistelmä):

![16. Settings 1-2](docs%2F16.%20Settings%201-2.png)

![16. Settings 2-2](docs%2F16.%20Settings%202-2.png)
Asetukset-näkymän alaosassa vahvistat AES-holvin salasanan vaihdon, hallitset käyttäjäprofiilia ja erillistä salasanaholvia (pääsalasana, merkintöjen lisäys, kopiointi ja poisto) sekä määrität tekoälypalveluntarjoajan, mallin, osoitteen ja API-avaimen. 
