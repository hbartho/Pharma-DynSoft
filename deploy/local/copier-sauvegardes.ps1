# Copie les sauvegardes chiffrees sur un second support (cle USB, autre disque, dossier partage).
#   -Configurer "E:\Sauvegardes DynPharma"   choisit le dossier et cree la tache quotidienne (fenetre administrateur)
#   sans parametre                           copie les nouvelles sauvegardes (lance chaque jour par la tache)
# Le resultat est ecrit dans backups\copie-etat.json : il s'affiche dans Parametres > Serveur local.
param([string]$Configurer = '', [string]$Dossier = $PSScriptRoot, [int]$JoursConserves = 90)
$ErrorActionPreference = 'Stop'
$source = Join-Path $Dossier 'backups'
$config = Join-Path $Dossier 'copie-sauvegardes.cfg'
$etat = Join-Path $source 'copie-etat.json'

function EcrireEtat([string]$erreur) {
  $derniere = $null
  if (Test-Path -LiteralPath $etat) { try { $derniere = [string]((Get-Content -LiteralPath $etat -Raw | ConvertFrom-Json).derniere_reussite_texte) } catch { } }
  if (-not $erreur) { $derniere = 'UTC ' + (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ss') + '+00:00' }
  $iso = $null
  if ($derniere) { $iso = $derniere.Substring(4) }
  @{ derniere_reussite = $iso; derniere_reussite_texte = $derniere; erreur = $erreur } | ConvertTo-Json | Set-Content -LiteralPath $etat -Encoding UTF8
}

if ($Configurer) {
  $Configurer = [System.IO.Path]::GetFullPath($Configurer)
  $racine = [System.IO.Path]::GetPathRoot($Configurer)
  if ($racine -eq [System.IO.Path]::GetPathRoot([System.IO.Path]::GetFullPath($source))) {
    Write-Output ('ATTENTION : ' + $Configurer + ' est sur le meme disque que les sauvegardes. Une panne du disque perdrait les deux.')
  }
  if (-not (Test-Path -LiteralPath $Configurer)) { New-Item -ItemType Directory -Path $Configurer -Force | Out-Null }
  Set-Content -LiteralPath $config -Value $Configurer -Encoding UTF8
}
if (-not (Test-Path -LiteralPath $config)) { Write-Output 'Aucun dossier choisi : lancez copier-sauvegardes.bat'; exit 1 }
$cible = (Get-Content -LiteralPath $config -Encoding UTF8 | Select-Object -First 1).Trim()

try {
  if (-not (Test-Path -LiteralPath $cible)) { throw ('Support absent : ' + $cible + ' (cle USB debranchee ?)') }
  $fichiers = @(Get-ChildItem -LiteralPath $source -File | Where-Object { $_.Name -like 'dynpharma_*.dump.enc' })
  if ($fichiers.Count -eq 0) { throw 'Aucune sauvegarde chiffree a copier : activez le chiffrement dans Parametres > Serveur local' }
  $copies = 0
  foreach ($f in $fichiers) {
    $dest = Join-Path $cible $f.Name
    if ((Test-Path -LiteralPath $dest) -and ((Get-Item -LiteralPath $dest).Length -eq $f.Length)) { continue }
    Copy-Item -LiteralPath $f.FullName -Destination ($dest + '.part') -Force
    if ((Get-FileHash -LiteralPath $f.FullName).Hash -ne (Get-FileHash -LiteralPath ($dest + '.part')).Hash) { throw ('Copie differente de l''original : ' + $f.Name) }
    Move-Item -LiteralPath ($dest + '.part') -Destination $dest -Force
    $copies++
  }
  # Menage seulement si une sauvegarde recente est bien sur le support
  $limite = (Get-Date).AddDays(-$JoursConserves)
  $presentes = @(Get-ChildItem -LiteralPath $cible -File | Where-Object { $_.Name -like 'dynpharma_*.dump.enc' })
  if (@($presentes | Where-Object { $_.LastWriteTime -gt $limite }).Count -gt 0) {
    $presentes | Where-Object { $_.LastWriteTime -le $limite } | Remove-Item -Force
  }
  EcrireEtat ''
  Write-Output ([string]$copies + ' nouvelle(s) sauvegarde(s) copiee(s) dans ' + $cible)
} catch {
  EcrireEtat $_.Exception.Message
  Write-Output ('Echec de la copie : ' + $_.Exception.Message)
  if (-not $Configurer) { exit 1 }
}

if ($Configurer) {
  # Session de l'utilisateur : la tache voit ses cles USB et ses dossiers partages. PC eteint a 13 h : rattrapage au demarrage.
  $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $PSCommandPath + '"')
  $heure = New-ScheduledTaskTrigger -Daily -At '13:00'
  $reglages = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
  Register-ScheduledTask -TaskName 'DynPharma - copie des sauvegardes' -Action $action -Trigger $heure -Settings $reglages -Force | Out-Null
  Write-Output 'Copie automatique programmee chaque jour a 13 h.'
}
