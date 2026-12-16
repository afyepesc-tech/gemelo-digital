# Abre el informe en Word, actualiza la tabla de contenido y los numeros de pagina, guarda y exporta a PDF.
# Uso (desde la raiz del proyecto): powershell -ExecutionPolicy Bypass -File scripts\actualizar_informe.ps1
$docx = Join-Path (Get-Location) "docs\Informe_final_mi_tienda_inteligente.docx"
$pdf = [System.IO.Path]::ChangeExtension($docx, ".pdf")
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($docx)
    $doc.Fields.Update() | Out-Null
    foreach ($toc in $doc.TablesOfContents) { $toc.Update() }
    $doc.Save()
    $doc.ExportAsFixedFormat($pdf, 17)   # 17 = wdExportFormatPDF
    "Paginas: " + $doc.ComputeStatistics(2)
    $doc.Close()
    "Guardado: $docx y $pdf"
} finally {
    $word.Quit()
}
