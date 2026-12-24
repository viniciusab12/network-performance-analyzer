# Validação com falhas provocadas: coleta de 30 min com quatro falhas em horários registrados.
# Uso: .\scripts\validar_falhas.ps1 -Interface Wi-Fi
# As falhas atingem apenas os pings para os destinos do config.toml, só neste computador.
param(
    [string]$Interface = "Wi-Fi",
    [switch]$Executor,          # uso interno: parte que roda como administrador
    [string]$Gateway = "",      # uso interno
    [string]$Registro = "",     # uso interno
    [double]$SegundosPorMinuto = 60   # reduzir só para testar o script
)
$ErrorActionPreference = "Stop"
$Raiz = Split-Path $PSScriptRoot -Parent
$Exe = Join-Path $env:USERPROFILE "Documents\clumsy\clumsy.exe"

function Agora { (Get-Date).ToUniversalTime() }

if (-not $Executor) {
    # --- Parte 1: terminal normal. Abre a parte 2 e roda a coleta. ---
    Set-Location $Raiz
    if (-not (Test-Path $Exe)) { Write-Host "Clumsy não encontrado. Rode antes .\scripts\testar_clumsy.ps1"; exit 1 }
    if (Get-Process clumsy -ErrorAction SilentlyContinue) { Write-Host "Feche o Clumsy antes de começar."; exit 1 }
    $Gateway = python -c "from npa.config import carregar; print(next(d.endereco for d in carregar('config.toml').destinos if d.papel == 'gateway'))"
    if ($LASTEXITCODE -ne 0 -or -not $Gateway) { Write-Host "Não consegui ler o gateway do config.toml."; exit 1 }
    $rota = (ping.exe -n 1 -w 1000 $Gateway) -match "TTL="
    if (-not $rota) { Write-Host "O gateway $Gateway não respondeu. Confira a rede e o config.toml."; exit 1 }

    $Registro = Join-Path $Raiz ("data\falhas_{0}.csv" -f (Get-Date -Format "yyyyMMdd_HHmmss"))
    $opcoes = "-NoProfile -NoExit -File `"$PSCommandPath`" -Executor -Gateway $Gateway -Registro `"$Registro`""
    Write-Host "Clique em Sim na permissão do Windows. O teste do Clumsy leva cerca de 40 s; depois a coleta começa."
    Start-Process powershell.exe -ArgumentList $opcoes -Verb RunAs
    $espera = 0
    while (-not (Test-Path $Registro)) {
        Start-Sleep -Seconds 1
        $espera++
        if ($espera -ge 120) { Write-Host "As falhas não ficaram prontas. Mande um print da outra janela."; exit 1 }
    }
    python -m npa.cli --interface $Interface --duracao 30 --obs "Etapa 6: falhas provocadas com Clumsy"
    Write-Host "Registro das falhas: $Registro"
    exit
}

# --- Parte 2: administrador. Liga e desliga o Clumsy nos horários previstos. ---
$g = "ip.DstAddr == $Gateway"
$c = "ip.DstAddr == 1.1.1.1"
$o = "ip.DstAddr == 8.8.8.8"
$atraso = "--lag on --lag-inbound off --lag-outbound on --lag-time 50"
$perda = "--drop on --drop-inbound off --drop-outbound on --drop-chance"
$falhas = @(
    @{ Nome = "A atraso nos tres";    Minuto = 5;  Duracao = 3;   Destinos = "$g or $c or $o"; Opcoes = $atraso },
    @{ Nome = "B atraso nos externos"; Minuto = 12; Duracao = 3;   Destinos = "$c or $o";       Opcoes = $atraso },
    @{ Nome = "C perda 20% no Google"; Minuto = 19; Duracao = 3;   Destinos = "$o";             Opcoes = "$perda 20" },
    @{ Nome = "D queda total";         Minuto = 26; Duracao = 0.5; Destinos = "$g or $c or $o"; Opcoes = "$perda 100" }
)

function Fechar($processo) {
    if ($processo -and -not $processo.HasExited) {
        [void]$processo.CloseMainWindow()
        if (-not $processo.WaitForExit(3000)) { $processo.Kill(); [void]$processo.WaitForExit(3000) }
    }
}

# Não abrir minimizado: o Clumsy só começa a filtrar quando a janela é exibida.
function Abrir([string]$Filtro, [string]$Opcoes) {
    Start-Process $Exe -ArgumentList "--filter `"$Filtro`" $Opcoes" -WorkingDirectory (Split-Path $Exe) -PassThru
}

function Mediana([string]$Endereco) {
    $tempos = @(ping.exe -n 5 -w 1000 $Endereco | Select-String "TTL=" | ForEach-Object {
        if ($_.Line -match "[=<](\d+)\s*ms") { [double]$Matches[1] }
    } | Sort-Object)
    if ($tempos.Count -lt 3) { return -1 }
    return $tempos[[int][math]::Floor($tempos.Count / 2)]
}

# Teste antes da coleta: o atraso precisa aparecer nos três destinos e sumir depois.
Write-Host "Testando o Clumsy antes da coleta (cerca de 40 s)..."
$enderecos = @($Gateway, "1.1.1.1", "8.8.8.8")
$processo = $null
$aprovado = $true
try {
    $processo = Abrir "outbound and icmp and ($g or $c or $o)" $atraso
    Start-Sleep -Seconds 3
    $com = @($enderecos | ForEach-Object { Mediana $_ })
} finally {
    Fechar $processo
}
Start-Sleep -Seconds 1
$sem = @($enderecos | ForEach-Object { Mediana $_ })
for ($i = 0; $i -lt 3; $i++) {
    Write-Host ("  {0,-16} com falha {1,4} ms   sem falha {2,4} ms" -f $enderecos[$i], $com[$i], $sem[$i])
    if ($com[$i] -lt 0 -or $sem[$i] -lt 0 -or ($com[$i] - $sem[$i]) -lt 40) { $aprovado = $false }
}
if (-not $aprovado) {
    Write-Host "TESTE REPROVADO: a falha não foi aplicada. A coleta não vai começar. Mande um print."
    exit 1
}
Write-Host "Teste aprovado."

$formato = "yyyy-MM-ddTHH:mm:ss.fffZ"
"falha,inicio_utc,fim_utc" | Set-Content $Registro -Encoding ascii
$base = Agora
Write-Host "Não feche esta janela. As falhas começam no minuto 5 e terminam no minuto 26,5."
$processo = $null
try {
    foreach ($f in $falhas) {
        $alvo = $base.AddSeconds($f.Minuto * $SegundosPorMinuto)
        while ((Agora) -lt $alvo) { Start-Sleep -Milliseconds 200 }
        $filtro = "outbound and icmp and ($($f.Destinos))"
        $processo = Abrir $filtro $f.Opcoes
        $inicio = Agora
        Write-Host ("{0:HH:mm:ss}  início  {1}" -f $inicio.ToLocalTime(), $f.Nome)
        $fimPrevisto = $inicio.AddSeconds($f.Duracao * $SegundosPorMinuto)
        while ((Agora) -lt $fimPrevisto -and -not $processo.HasExited) { Start-Sleep -Milliseconds 200 }
        Fechar $processo
        $fim = Agora
        Write-Host ("{0:HH:mm:ss}  fim     {1}" -f $fim.ToLocalTime(), $f.Nome)
        "{0},{1},{2}" -f $f.Nome, $inicio.ToString($formato), $fim.ToString($formato) | Add-Content $Registro -Encoding ascii
    }
} finally {
    Fechar $processo
}
Write-Host "Falhas terminadas. Pode fechar esta janela."
