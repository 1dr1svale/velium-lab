# KLab — environnement de test kernel Windows (instructions agent)

Tu pilotes une VM Hyper-V **`KLab`** (Windows 11 x64) dédiée au test de logiciels qui touchent le
kernel (drivers .sys, minifiltres, outils qui parlent à un driver). La VM est jetable : un checkpoint
**`clean`** la remet dans un état connu en quelques secondes.

Le guest est préconfiguré : test signing ON, Secure Boot OFF, HVCI/VBS OFF, blocklist des drivers
vulnérables OFF, KDNET (débogueur kernel réseau), dump kernel à chaque BSOD + dump sur NMI, DbgPrint
visible, Windows Update/veille/Defender temps réel coupés, pare-feu off, compte admin `lab`/`lab`.

## Règles absolues

1. **Ne charge JAMAIS un driver de test sur l'hôte.** Tout ce qui touche au kernel se fait dans la VM.
2. **Pars toujours d'un état connu** : `lab_cycle` fait le revert lui-même ; sinon `lab_vm revert` avant chaque test.
3. Après un `lab_kd break` ou un breakpoint, **appelle toujours `lab_kd go`**, sinon le guest reste figé.
4. Ne supprime pas et n'écrase pas le checkpoint `clean`. Crée les tiens (`lab_vm snapshot name=...`).
5. Le disque de l'hôte n'est pas infini : ne garde pas les dumps inutiles (`Artifacts/`) et ne crée pas de checkpoints en masse.
6. Lis toujours `ok`, `error` et `hint` dans la réponse JSON avant d'enchaîner.

## Outils (préfixe `lab_`)

| Outil | Usage |
|---|---|
| `lab_cycle` | **Outil principal.** Test complet et reproductible d'un driver : revert → install → load → test → unload, plus détection BSOD/hang et analyse automatique du dump |
| `lab_vm` | `status` (commence par là), `doctor`, `revert`, `snapshot`, `start/stop/restart`, `nmi` (force un dump si le guest est figé) |
| `lab_exec` | Exécute du PowerShell **dans le guest** (admin, cwd `C:\Tests`) → stdout/stderr/exitCode |
| `lab_files` | `push` hôte→guest, `pull` guest→hôte |
| `lab_driver` | `install/start/stop/remove/query/list`, `verifier_on/off/query` |
| `lab_crash` | `check` (y a-t-il eu un bugcheck ?), `analyze` (dump → `!analyze -v` résumé), `events` (System + CodeIntegrity) |
| `lab_kd` | Débogueur kernel live : `start`, `status`, `break`, `cmd`, `go`, `log` (DbgPrint), `stop` |
| `lab_screenshot` | Capture de l'écran du guest (BSOD, boîte de dialogue) en image |

Équivalent CLI (bash) : `./lab <commande> [args] [-Options]` (`./lab help` liste tout). Chaque appel
renvoie **un seul objet JSON** `{ ok, command, data, error, hint, ms }`, code de sortie 0/1.

## Boucle de travail standard

```
1. Compiler le driver (avec son .pdb à côté du .sys)
2. ./lab sign path\to\driver.sys          # test-sign (certificat KLab, importé dans le guest automatiquement)
3. lab_cycle driver=path\to\driver.sys test=path\to\test.ps1 testArgs="..."
4. Lire data.verdict :
   pass           -> OK. Recommencer avec verifier=true pour durcir.
   install_failed -> voir steps[install].output
   load_failed    -> steps[load].win32 + hint + events.codeIntegrity
   test_failed    -> steps[test].stdout/stderr (exitCode != 0)
   crashed        -> data.analysis : bugcheckName, bugcheckCode, p1..p4, module, symbol,
                     sourceFile/sourceLine (si .pdb), stack. Log complet : analysis.fullLog
   hang           -> NMI injecté, data.analysis contient la pile du thread bloqué
5. Corriger, recompiler, recommencer à l'étape 2.
```

Tout est archivé dans `data.runDir` (`Artifacts\cycle-<driver>-<date>\`) : `result.json`, `analyze.txt`,
`test.stdout.txt`, `kd-dbgprint.txt`, `bsod.png`.

### Script de test (`test=`)
- Un `.ps1` ou un `.exe` côté hôte, copié dans `C:\Tests\run\` puis exécuté dans le guest.
- **Code de sortie 0 = succès.** Utilise `exit N` pour signaler un échec.
- Il tourne en session distante non interactive (pas de bureau). Pour une app GUI : lance-la via
  une tâche planifiée `/IT` pour l'utilisateur `lab` (la session console est ouverte en autologon).
- Exemple complet : `..\Resources\Examples\klabsample\test.ps1` (CreateFile + DeviceIoControl).

### Codes Win32 fréquents au chargement (`sc start`)
`577` signature invalide (signe le driver) · `1275` driver bloqué (voir events.codeIntegrity) ·
`31` DriverEntry a renvoyé une erreur · `2` fichier introuvable · `193` image invalide (mauvaise archi) ·
`1060` service inexistant · `1056` déjà démarré.

## Débogage kernel live (KDNET)

```
lab_kd start                    # une fois ; kd se connecte au prochain boot du guest
lab_vm restart                  # si status.connected reste false
lab_kd status                   # connected=true, targetState=running|broken-in
lab_kd log tail=100             # DbgPrint du driver (filtre Debug Print déjà ouvert)
lab_kd break                    # -> broken-in
lab_kd cmd command="lm m mydrv" / "!process 0 0" / "bp mydrv!DriverEntry" / "k"
lab_kd go                       # OBLIGATOIRE pour relâcher le guest
```
- Quand kd est attaché, un BSOD **met le guest en pause dans le débogueur** au lieu de rebooter :
  `lab_kd status` montre `lastBugcheck` et `targetState=broken-in`. Fais `lab_kd cmd command="!analyze -v"`,
  puis `lab_kd go` (le dump s'écrit et le guest redémarre). `lab_cycle` gère ce cas tout seul.
- Le premier `.reload` ou `!analyze` télécharge les symboles Microsoft (cache `symbols\`) : prévois 1 à 3 min.
- Symboles de ton driver : laisse le `.pdb` à côté du `.sys`, ou mets-le dans `shared\symbols\`.

## Commandes utiles dans le guest (`lab_exec`)
- `bcdedit /enum '{current}'` : vérifier testsigning/debug
- `verifier /querysettings`, `verifier /query` : état de Driver Verifier
- `fltmc` / `fltmc instances` : minifiltres
- `pnputil /enum-drivers`, `driverquery /v`
- `Get-WinEvent -LogName 'Microsoft-Windows-CodeIntegrity/Operational' -MaxEvents 20`
- Dumps user-mode des process qui crashent : `C:\Tests\userdumps\`

## Emplacements
- Config : `lab.config.json` (nom de la VM, IP 192.168.250.10, identifiants, port KDNET 50000)
- Guest : `C:\Tests\` (zone de travail), `C:\Tests\drivers\<nom>\`, `C:\Lab\` (scripts lab, `boot.json`)
- Hôte : `Artifacts\` (résultats), `symbols\` (cache), `shared\symbols\` (tes .pdb), `Machines\` (VHDX, n'y touche pas)
- Driver d'exemple : `..\Resources\Examples\klabsample\` (`build.ps1` compile et signe ; modes du test : `ping|bugcheck|nullderef`)

## En cas de problème
- `lab_vm doctor` → liste `problems` avec la marche à suivre.
- Guest injoignable : `lab_vm status` (state, heartbeat) → `lab_screenshot` → `lab_vm nmi` s'il est figé → `lab_vm revert`.
- `Hyper-V permission` dans error : l'utilisateur doit se reconnecter à sa session Windows (groupe
  Hyper-V Administrators) ou lancer opencode depuis un terminal admin. Ce n'est pas réparable par l'agent.
