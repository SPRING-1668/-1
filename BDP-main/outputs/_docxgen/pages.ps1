param([string]$dir = "")
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
if ($dir -eq "") {
  $dir = (Get-ChildItem -Path $root -Directory | Where-Object { (Get-ChildItem $_.FullName -Filter *.docx -ErrorAction SilentlyContinue).Count -gt 0 }).FullName
}
Write-Output ("dir = " + $dir)
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
  Get-ChildItem -Path $dir -Filter *.docx | Sort-Object Name | ForEach-Object {
    try {
      $doc = $word.Documents.Open($_.FullName, $false, $true)
      $pages = $doc.ComputeStatistics(2)
      $words = $doc.ComputeStatistics(0)
      Write-Output ("{0}  pages={1}  words={2}" -f $_.Name, $pages, $words)
      $doc.Close($false)
    } catch {
      Write-Output ("{0}  ERROR {1}" -f $_.Name, $_.Exception.Message)
    }
  }
} finally {
  $word.Quit()
  [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
