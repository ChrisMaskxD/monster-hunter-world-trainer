# Monster Hunter: World — Trainer (offline)

Python trainer for **Monster Hunter: World** (Steam build 421810), with a
Português/English window, 61 options (59 working), and hotkeys that work inside the game.

> **Use OFFLINE only.** Do not use in online sessions or with other players.
> Some options modify the save file (zenny, rank, research...). They may trigger Steam
> achievements. The trainer makes a **backup of the save** before the first change.

| Forge (dark) | Parchment (light) |
|---|---|
| ![Trainer window, Forge theme](docs/screenshot-forge.png) | ![Trainer window, Parchment theme](docs/screenshot-parchment.png) |

*Screenshots without the game's artwork. On your PC, the header shows the artwork your Steam
already has (see below).*

Python trainer for **Monster Hunter: World** (Steam build 421810). PT/EN window,
61 options (59 working), in-game hotkeys. **Offline use only.** The save file is backed up
before any persistent edit.

## Download (easiest)

1. Download **`MHW-Trainer.exe`** on the
   [Releases](https://github.com/ChrisMaskxD/monster-hunter-world-trainer/releases/latest) page.
   No need to install Python.
2. Put the `.exe` in its own folder, for example `Documents\MHW-Trainer`. Next to it, it saves:
   the window images, the selected theme, and the save backups.
3. Open the game, load your character, and open `MHW-Trainer.exe`. If you see
   "No access to game", run as Administrator.
4. Click an option or use the key shown next to it.

> **Windows / antivirus warning:** the `.exe` is not digitally signed, and Windows may
> show "Windows protected your PC". Click **More info → Run anyway**.
> Some antiviruses flag any trainer as suspicious. All the code is right here in the repository:
> if you prefer, run it directly with Python (below) or compile it yourself. On the Release page
> is the SHA-256 hash to verify that the file is original.

On the first run, the window builds the header using the artwork that **your** Steam already
stores on your PC. This artwork belongs to Capcom and is therefore not bundled with the trainer.

## Run from source

- Windows 10/11 and Monster Hunter: World on Steam
- [Python 3.12](https://www.python.org/downloads/). Standard library only: no need to install packages.

Run `Abrir Trainer.bat` or `python gui.py`. To check memory addresses without writing anything
to the game: `python checar.py`.

To build the `.exe` yourself, run `powershell -ExecutionPolicy Bypass -File .\compilar.ps1`.
It installs PyInstaller into a separate folder (`.build`) and creates `dist\MHW-Trainer.exe`.

## What's included

| Section | Examples |
|---|---|
| Hunter | infinite health and stamina, god mode, max sharpness, infinite item pouch, zero mantle cooldown, one-hit kill (large and small monsters), 100% affinity, game speed, edit zenny/points/item box, forge without materials |
| Extras & progress | infinite buffs, monster health, name and rank, XP/damage/defense multipliers, all rewards, 10x rewards, Guiding Lands, level 7 lures, infinite gathering |
| Weapons | Long Sword, Great Sword, Hammer, Charge Blade, Switch Axe, Gunlance, Bow, Dual Blades, Insect Glaive, Bowguns, Frostcraft |

**Forge** (dark) and **Parchment** (light) themes, chosen in the corner of the window.

### How to use some options

- **Game Speed (Num 7):** pick 0.1 to 10 in the field next to it. Turning it off goes back to 1.
- **Get All Rewards (Ctrl+F4):** turn it on during the hunt or at the reward screen (it needs about
  1 s). Items that were not rolled, including the monster's rare ones, are added to the reward list and
  show up in the "Take All" confirmation, not in the grid.
- **10x Rewards (Ctrl+F5):** turn it on during the hunt or at the reward screen, before taking the items. The screen still
  shows ×1, but the item box receives 10 times more.
- **One Hit Kill (Num 0):** monsters stay normal until **you** hit them; your first hit kills.
  Damage from other monsters (turf wars), poison or your Palico does not trigger it.
- **Research Point Multiplier (Ctrl+F1):** multiplies the research points you spend and the research
  points each monster gains (tracks, hunts), so its research level goes up faster. Turn it on before
  earning them; keep it on until the hunt ends.
- **Max Monster Research Level (Ctrl+F6):** every monster you have already started researching goes to
  its maximum level as soon as you turn it on. This may count toward a Steam achievement.
  A few monsters whose maximum level is not confirmed yet are left as they are.
- **Max Tailraiders Level (Ctrl+Num 0):** raises your Palico's Unity to level 10 with every tribe it has
  already befriended. Tribes you have not met yet are left alone.
- **Open Treasure Tips (Alt+F11):** opens the next Pawswap treasure tip in every locale whose tribe your
  Palico already knows, with no item swaps. When you dig a treasure up, the next tip opens by itself. You
  still have to find every treasure (they count toward Steam achievements). Made for Master Rank saves:
  some tips normally require High or Master Rank. Read the tips in the quest info
  during an expedition, or in the tribe's lair under Treasure Tips.
  If a new tip does not show up right away, reopen that screen or reload the locale.

### Not working yet

These 2 options appear greyed out in the window, with "soon". They still **do nothing**:

| Key | Option | Why |
|---|---|---|
| Alt+Num - | Heavy Bowgun: rapid fire | reference script is from an older game version; still need to confirm the right spot |
| Alt+PageUp | Bowguns: ignore range | not found yet |

## Safety

- Before the first save change, the trainer copies the save to the `backup_save_<date>` folder.
- "Forge without requirements", "God mode" and "One Hit Kill" change game code (in memory only). When turning
  off the option or closing the trainer via X, the original bytes return. If the trainer closes unexpectedly,
  the next run undoes the patch when opening on the same game session.
- "Game speed" redirects the clock the game reads. When turned off, the speed goes back to 1; the small
  routine stays until the game is closed, because removing it would make the game clock jump.
- Nothing is downloaded from the internet, and the trainer does not run third-party files.

## Files

| File | Purpose |
|---|---|
| `gui.py` | window |
| `cheats.py` | options (addresses and what each one does) |
| `trainer.py` | reading and writing to game memory (ctypes) |
| `checar.py` | read-only check |
| `preparar_imagens.ps1` | generates `imagens/` from local Steam cache (the trainer runs on its own) |
| `compilar.ps1` | builds the `.exe` with PyInstaller |
| `recursos/` | custom trainer icon |
| `features.json` | old list of addresses (reference) |

## Credits

- Health and stamina addresses and base structures: [HunterPie](https://github.com/HunterPie/HunterPie) (Apache-2.0).
- Some options were recreated from public Cheat Engine tables (Squall8, Gear2),
  read as reference.

Fan project, not affiliated with Capcom. *Monster Hunter* is a trademark of Capcom Co., Ltd.

## License

MIT. See [LICENSE](LICENSE).
