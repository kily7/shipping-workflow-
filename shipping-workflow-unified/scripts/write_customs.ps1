param([Parameter(Mandatory=$true)][string]$Plan)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$p=Get-Content -LiteralPath $Plan -Raw -Encoding UTF8 | ConvertFrom-Json
$excel=$null;$book=$null
try {
 $excel=New-Object -ComObject Excel.Application
 $excel.Visible=$false;$excel.DisplayAlerts=$false;$excel.EnableEvents=$false
 $excel.AutomationSecurity=3
 $book=$excel.Workbooks.Open($p.template,0,$true)
 $names=@($book.Worksheets | ForEach-Object {$_.Name})
 if($names.Count -ne 5){throw 'Template must retain five worksheets.'}
 # Capture original formulas with native Excel; avoid iterating formatted blanks.
 $original=@{}
 foreach($sheet in $book.Worksheets){
  try {$formulaCells=$sheet.UsedRange.SpecialCells(-4123)} catch {$formulaCells=$null}
  if($null -ne $formulaCells){foreach($c in $formulaCells.Cells){$original[$sheet.Name+'!'+$c.Address($false,$false)]=$c.Formula}}
 }
 # Sheet order is the supplied five-sheet template; copies preserve native style,
 # merges and relative references. Never reconstruct or convert the workbook.
 $copies=@(@(1,18,'A','I'),@(2,15,'A','G'),@(3,15,'A','I'),@(4,18,'A','N'))
 foreach($rule in $copies){
  $sheet=$book.Worksheets.Item([int]$rule[0]);$start=[int]$rule[1]
  for($i=1;$i -lt [int]$p.count;$i++){
   $source=$sheet.Range($rule[2]+$start+':'+$rule[3]+$start)
   $target=$sheet.Range($rule[2]+($start+$i)+':'+$rule[3]+($start+$i))
   [void]$source.Copy($target)
   $sheet.Rows.Item($start+$i).RowHeight=$sheet.Rows.Item($start).RowHeight
  }
 }
 $replaced=@{};$pending=@()
 foreach($change in $p.changes){
  $sheet=$book.Worksheets.Item([string]$change.sheet);$cell=$sheet.Range([string]$change.cell)
  $key=$change.sheet+'!'+$change.cell
  if($change.PSObject.Properties.Name -contains 'formula'){
   if($original.ContainsKey($key)){throw ('Refusing to replace original formula: '+$key)}
   $cell.Formula=[string]$change.formula
  } elseif($cell.HasFormula -and -not $change.replace_formula){
   # Linked input stays a formula; its computed value is validated below.
  } elseif($cell.HasFormula){
   $pending+=$change
  } else {
   if($change.cell -eq 'I4' -and $sheet.Index -eq 1){
    $date=[datetime]::ParseExact([string]$change.value,'yyyy-MM-dd',[Globalization.CultureInfo]::InvariantCulture)
    $cell.Value2=$date.ToOADate()
   } elseif($change.value -is [string]){
    if($sheet.Index -eq 4 -and $change.cell -match '^B(18|19|2[0-3])$'){
     $cell.Formula="'"+[string]$change.value
    } else {$cell.Value2=[string]$change.value}
   } else {$cell.Value2=[double]$change.value}
  }
 }
 $excel.CalculateFullRebuild()
 foreach($change in $pending){
  $cell=$book.Worksheets.Item([string]$change.sheet).Range([string]$change.cell)
  if($change.value -is [string]){$same=([string]$cell.Value2 -ceq [string]$change.value)}
  else {$same=($null -ne $cell.Value2 -and [math]::Abs([double]$cell.Value2-[double]$change.value) -lt 0.000001)}
  if($same){continue}
  $replaced[$change.sheet+'!'+$change.cell]=$true
  if($change.value -is [string]){$cell.Value2=[string]$change.value}
  else {$cell.Value2=[double]$change.value}
 }
 $excel.CalculateFullRebuild()
 foreach($check in $p.checks){
  $cell=$book.Worksheets.Item([string]$check.sheet).Range([string]$check.cell)
  if($check.value -is [string]){$equal=([string]$cell.Value2 -ceq [string]$check.value)}
  else {$equal=($null -ne $cell.Value2 -and [math]::Abs([double]$cell.Value2-[double]$check.value) -lt 0.000001)}
  if(-not $equal){throw ('Template formula/input conflicts with source: '+$check.sheet+'!'+$check.cell+' expected '+$check.value+' actual '+$cell.Value2)}
 }
 foreach($key in $original.Keys){
  if($replaced.ContainsKey($key)){continue}
  $parts=$key.Split('!');$cell=$book.Worksheets.Item($parts[0]).Range($parts[1])
  if($cell.Formula -cne $original[$key]){throw ('Original formula changed: '+$key)}
 }
 # Native XLS copy preserves all five sheets, their styles, formulas and layout.
 [void]$book.SaveCopyAs($p.destination)
 $audit=[ordered]@{sheets=$names;orderDetailCount=$p.order_detail_count;sourceRowCount=$p.source_row_count;orderLines=$p.order_lines;originalFormulaCount=$original.Count;replacedInputFormulas=@($replaced.Keys);checksPassed=$p.checks.Count;totals=$p.totals;protectedFormulas=[ordered]@{packingE30=$book.Worksheets.Item(3).Range('E30').Formula;declarationD12=$book.Worksheets.Item(4).Range('D12').Formula}}
 $audit | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath ($p.destination+'.validation.json') -Encoding UTF8
 $book.Close($false);$book=$null
 Write-Output 'Native five-sheet XLS generated and formulas validated.'
} catch {
 [Console]::Error.WriteLine($_.Exception.Message)
 exit 1
} finally {
 if($null -ne $book){$book.Close($false)}
 if($null -ne $excel){$excel.Quit();[void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($excel)}
}
