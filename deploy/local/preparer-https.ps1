# Ecrit dans .env ce dont le serveur a besoin pour l'acces HTTPS du reseau local :
#   LAN_HOSTS  = nom du PC et adresses IP privees (couverts par le certificat)
#   HTTPS_PORT = 443 si ce port est libre ou deja utilise par DynPharma, sinon 8443 (conserve une fois choisi)
# Appele par install.bat, post-install.bat, demarrer.bat et activer-https.bat.
param([string]$Dossier = $PSScriptRoot, [string]$Forcer = '')
$ErrorActionPreference = 'Stop'
$envFile = Join-Path $Dossier '.env'
if (-not (Test-Path -LiteralPath $envFile)) { Write-Output 'Fichier .env absent : lancez d''abord install.bat'; exit 1 }
# Latin-1 a la lecture et a l'ecriture : les octets des accents (mot de passe...) sont rendus tels quels
$octets = [System.Text.Encoding]::GetEncoding(28591)
$lignes = @([System.IO.File]::ReadAllText($envFile, $octets).TrimEnd() -split "\r?\n")

function Lire([string]$cle) {
  foreach ($l in $script:lignes) { if ($l -match ('^' + $cle + '=(.*)$')) { return $Matches[1].Trim() } }
  return ''
}
function Ecrire([string]$cle, [string]$valeur) {
  $trouve = $false
  $script:lignes = @(foreach ($l in $script:lignes) {
    if ($l -match ('^' + $cle + '=')) { if (-not $trouve) { $trouve = $true; $cle + '=' + $valeur } } else { $l }
  })
  if (-not $trouve) { $script:lignes += ($cle + '=' + $valeur) }
}

$nom = [System.Net.Dns]::GetHostName().Split('.')[0].ToLower()
$ips = @()
try {
  # Cartes reellement reliees au reseau (passerelle), sans les cartes virtuelles de Docker / WSL
  $ips = @(Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.InterfaceAlias -notmatch 'vEthernet|WSL|Docker' } |
           ForEach-Object { $_.IPv4Address.IPAddress })
} catch { }
$ips = @($ips | Where-Object { $_ -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' } | Sort-Object -Unique)
$nouveau = (@($nom) + $ips) -join ','
# PC demarre sans reseau : on garde les adresses deja connues au lieu de refaire un certificat incomplet
if ($ips.Count -gt 0 -or -not (Lire 'LAN_HOSTS')) { Ecrire 'LAN_HOSTS' $nouveau }

if (-not (Lire 'HTTPS_PORT')) {
  $port = '443'
  $occupe = @([System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() | Where-Object { $_.Port -eq 443 }).Count -gt 0
  if ($occupe) { $port = '8443' }
  Ecrire 'HTTPS_PORT' $port
}
if ($Forcer -eq '0' -or $Forcer -eq '1') { Ecrire 'FORCER_HTTPS' $Forcer }

# Ecriture dans le meme fichier : ses droits d'acces (limites par install.bat) sont conserves
[System.IO.File]::WriteAllText($envFile, (($lignes -join "`r`n") + "`r`n"), $octets)

$suffixe = ''
if ((Lire 'HTTPS_PORT') -ne '443') { $suffixe = ':' + (Lire 'HTTPS_PORT') }
$dest = Join-Path $Dossier 'certificat'
if (-not (Test-Path -LiteralPath $dest)) { New-Item -ItemType Directory -Path $dest | Out-Null }
$adresses = @((Lire 'LAN_HOSTS').Split(',') | ForEach-Object { 'https://' + $_ + $suffixe })
Set-Content -LiteralPath (Join-Path $dest 'adresses.txt') -Value $adresses -Encoding ASCII
Write-Output ('Adresses HTTPS : ' + ($adresses -join '  '))
