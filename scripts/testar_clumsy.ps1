# Teste rápido do Clumsy: confere o arquivo baixado, extrai, aplica 50 ms de atraso
# somente nos pings para 8.8.8.8 e compara as médias antes, durante e depois.
$ErrorActionPreference = "Stop"

$HashOficial = "F50DC734148815831C67D9FC2C246C22D421C53DCEA51E26EEE905B0B2806C27"
$Zip = Join-Path $env:USERPROFILE "Downloads\clumsy-0.3-win64-a.zip"
$Pasta = Join-Path $env:USERPROFILE "Documents\clumsy"
$Exe = Join-Path $Pasta "clumsy.exe"

function Medir([string]$Rotulo, [string]$Endereco) {
    $saida = ping.exe -n 10 -w 1000 $Endereco
    $tempos = @($saida | Select-String -Pattern "TTL=" | ForEach-Object {
        if ($_.Line -match "[=<](\d+)\s*ms") { [double]$Matches[1] }
    })
    if ($tempos.Count -eq 0) {
        $media = "sem resposta"
    } else {
        $media = "{0:N1} ms" -f ($tempos | Measure-Object -Average).Average
    }
    Write-Host ("{0,-34} {1,-10} respostas {2,2}/10   média {3}" -f $Rotulo, $Endereco, $tempos.Count, $media)
}

if (-not (Test-Path $Exe)) {
    if (-not (Test-Path $Zip)) { Write-Host "Não achei o arquivo $Zip"; exit 1 }
    if ((Get-FileHash $Zip -Algorithm SHA256).Hash -ne $HashOficial) {
        Write-Host "O arquivo baixado é diferente do oficial. Nada foi extraído."; exit 1
    }
    Write-Host "Arquivo conferido: igual ao oficial."
    Expand-Archive -Path $Zip -DestinationPath $Pasta
}

Medir "1. Sem falha" "8.8.8.8"

Write-Host "Abrindo o Clumsy. Clique em Sim na permissão do Windows."
$filtro = "outbound and icmp and ip.DstAddr == 8.8.8.8"
$opcoes = "--filter `"$filtro`" --lag on --lag-inbound off --lag-outbound on --lag-time 50"
try {
    Start-Process -FilePath $Exe -ArgumentList $opcoes -WorkingDirectory $Pasta -Verb RunAs
} catch {
    Write-Host "O Clumsy não abriu: $($_.Exception.Message)"; exit 1
}
Start-Sleep -Seconds 4
if (-not (Get-Process clumsy -ErrorAction SilentlyContinue)) {
    Write-Host "O Clumsy não ficou aberto. Mande um print desta tela."; exit 1
}

Medir "2. Com 50 ms no Google" "8.8.8.8"
Medir "3. Cloudflare, fora do filtro" "1.1.1.1"

Write-Host "Agora feche a janela do Clumsy no X. O teste continua sozinho."
while (Get-Process clumsy -ErrorAction SilentlyContinue) { Start-Sleep -Seconds 1 }

Medir "4. Depois de fechar" "8.8.8.8"
Write-Host "Teste terminado."
