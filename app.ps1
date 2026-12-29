# The window of the wake word maker: type a phrase, listen, make. Started by "Wake Word Maker.cmd"; the work is done by make.ps1.
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase
# Keeps the PC awake while it works.
Add-Type -Namespace Win -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'

[xml]$xaml = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Wake Word Maker" Width="480" SizeToContent="Height" ResizeMode="CanMinimize" WindowStartupLocation="CenterScreen"
        Background="#F7F8FA" FontFamily="Segoe UI" FontSize="15" Foreground="#1B1D22" UseLayoutRounding="True">
  <Window.Resources>
    <Style TargetType="Button">
      <Setter Property="Background" Value="#E3E7EF"/><Setter Property="Foreground" Value="#1B1D22"/>
      <Setter Property="Padding" Value="18,10"/><Setter Property="Cursor" Value="Hand"/>
      <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
        <Border x:Name="b" Background="{TemplateBinding Background}" CornerRadius="10" Padding="{TemplateBinding Padding}" BorderThickness="2" BorderBrush="Transparent">
          <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/></Border>
        <ControlTemplate.Triggers>
          <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="Opacity" Value="0.88"/></Trigger>
          <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="#1B1D22"/></Trigger>
          <Trigger Property="IsEnabled" Value="False"><Setter TargetName="b" Property="Opacity" Value="0.4"/></Trigger>
        </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
    </Style>
    <Style TargetType="CheckBox"><Setter Property="VerticalContentAlignment" Value="Center"/><Setter Property="Cursor" Value="Hand"/></Style>
    <Style TargetType="TextBox"><Setter Property="Padding" Value="10,8"/><Setter Property="BorderBrush" Value="#8A93A3"/><Setter Property="Background" Value="White"/></Style>
  </Window.Resources>
  <ScrollViewer VerticalScrollBarVisibility="Auto"><StackPanel Margin="28,24,28,28">
    <Label Target="{Binding ElementName=Phrase}" Padding="0" FontWeight="SemiBold">Your wake word</Label>
    <TextBox x:Name="Phrase" Margin="0,8,0,0" FontSize="20" MaxLength="60"/>
    <TextBlock Foreground="#59606E" FontSize="13" Margin="0,6,0,0" TextWrapping="Wrap">English, two or three words work best. For example: hey robot</TextBlock>
    <Label Target="{Binding ElementName=More}" Padding="0" Margin="0,18,0,0" FontWeight="SemiBold">Other ways to say it (optional)</Label>
    <TextBox x:Name="More" Margin="0,8,0,0" MaxLength="200"/>
    <TextBlock Foreground="#59606E" FontSize="13" Margin="0,6,0,0" TextWrapping="Wrap">These wake it too. Put commas between them. For example: robot, okay robot</TextBlock>
    <Label Target="{Binding ElementName=Ignore}" Padding="0" Margin="0,18,0,0" FontWeight="SemiBold">Don't wake up for (optional)</Label>
    <TextBox x:Name="Ignore" Margin="0,8,0,0" MaxLength="300"/>
    <TextBlock Foreground="#59606E" FontSize="13" Margin="0,6,0,0" TextWrapping="Wrap">Tip: add names and words that sound like it, so it wakes up by mistake less often. For hey jarvis, for example: hey travis, hey charles, hey james</TextBlock>
    <CheckBox x:Name="Similar" Margin="0,10,0,0" IsChecked="True">Also ignore similar words it finds (recommended)</CheckBox>
    <TextBlock Foreground="#59606E" FontSize="13" Margin="0,6,0,0" TextWrapping="Wrap">Listen first shows them, so you can choose.</TextBlock>
    <Label Target="{Binding ElementName=Level}" Padding="0" Margin="0,18,0,0" FontWeight="SemiBold">How easily should it wake up?</Label>
    <ComboBox x:Name="Level" Margin="0,8,0,0" Padding="10,8"/>
    <TextBox x:Name="Custom" Margin="0,8,0,0" MaxLength="5" Visibility="Collapsed" AutomationProperties.Name="Your own value, from 0.1 to 0.9"/>
    <TextBlock x:Name="LevelHint" Foreground="#59606E" FontSize="13" Margin="0,6,0,0" TextWrapping="Wrap"/>
    <TextBlock Margin="0,18,0,0" FontWeight="SemiBold">Voices to train with</TextBlock>
    <CheckBox x:Name="Piper" Margin="0,10,0,0" IsChecked="True">Piper: about 1,000 speakers</CheckBox>
    <CheckBox x:Name="Kokoro" Margin="0,8,0,0" IsChecked="True">Kokoro: 26 very natural voices</CheckBox>
    <CheckBox x:Name="Chatterbox" Margin="0,8,0,0" IsChecked="True">Chatterbox: 228 volunteers, many accents</CheckBox>
    <TextBlock x:Name="VoicesHint" Foreground="#59606E" FontSize="13" Margin="0,6,0,0" TextWrapping="Wrap"/>
    <Grid Margin="0,20,0,0"><Grid.ColumnDefinitions><ColumnDefinition/><ColumnDefinition Width="12"/><ColumnDefinition/></Grid.ColumnDefinitions>
      <Button x:Name="Listen">Listen first</Button>
      <Button x:Name="Make" Grid.Column="2" Background="#1F5FD0" Foreground="White" FontWeight="SemiBold">Make it</Button>
    </Grid>
    <StackPanel x:Name="SamplesBox" Visibility="Collapsed" Margin="0,22,0,0">
      <TextBlock FontWeight="SemiBold">Click to hear each voice</TextBlock>
      <WrapPanel x:Name="Samples" Margin="0,8,0,0"/>
      <Label Target="{Binding ElementName=Say}" Padding="0" Margin="0,12,0,0">Said wrong? Type your wake word the way it sounds:</Label>
      <TextBox x:Name="Say" Margin="0,8,0,0" MaxLength="120"/>
      <StackPanel x:Name="SimilarBox" Visibility="Collapsed" Margin="0,18,0,0">
        <TextBlock FontWeight="SemiBold">Similar words it learns to ignore</TextBlock>
        <TextBlock Foreground="#59606E" FontSize="13" Margin="0,6,0,0" TextWrapping="Wrap">Untick the ones it doesn't need to ignore.</TextBlock>
        <Border Margin="0,8,0,0" Background="White" BorderBrush="#8A93A3" BorderThickness="1"><ScrollViewer MaxHeight="170" VerticalScrollBarVisibility="Auto"><WrapPanel x:Name="SimilarWords" Margin="10,6,0,8"/></ScrollViewer></Border>
        <StackPanel Orientation="Horizontal" Margin="0,8,0,0"><Button x:Name="TickAll" Padding="12,5" FontSize="13">Tick all</Button><Button x:Name="TickNone" Margin="8,0,0,0" Padding="12,5" FontSize="13">Untick all</Button></StackPanel>
      </StackPanel>
    </StackPanel>
    <StackPanel x:Name="Working" Visibility="Collapsed" Margin="0,24,0,0">
      <ProgressBar x:Name="Bar" Height="8" Maximum="100" Foreground="#1F5FD0" Background="#DDE2EB" BorderThickness="0"/>
      <DockPanel Margin="0,10,0,0"><Button x:Name="Cancel" DockPanel.Dock="Right" Padding="12,5" FontSize="13">Stop</Button>
        <TextBlock x:Name="Step" TextWrapping="Wrap" VerticalAlignment="Center" Margin="0,0,12,0"/></DockPanel>
    </StackPanel>
    <StackPanel x:Name="Result" Visibility="Collapsed" Margin="0,24,0,0">
      <TextBlock x:Name="ResultTitle" FontWeight="SemiBold" FontSize="17" TextWrapping="Wrap"/>
      <TextBlock x:Name="ResultText" Margin="0,8,0,0" TextWrapping="Wrap"/>
      <Button x:Name="Open" Margin="0,14,0,0" HorizontalAlignment="Left">Show the file</Button>
    </StackPanel>
    <StackPanel x:Name="Made" Visibility="Collapsed" Margin="0,24,0,0">
      <Border Height="1" Background="#DDE2EB" Margin="0,0,0,18"/>
      <Label Target="{Binding ElementName=Files}" Padding="0" FontWeight="SemiBold">How well do your wake words work?</Label>
      <DockPanel Margin="0,8,0,0"><Button x:Name="Test" DockPanel.Dock="Right" Margin="12,0,0,0" Padding="14,7">Test it</Button>
        <ComboBox x:Name="Files" Padding="10,8" VerticalContentAlignment="Center"/></DockPanel>
      <TextBlock x:Name="Stats" Margin="0,12,0,0" TextWrapping="Wrap"/>
    </StackPanel>
  </StackPanel></ScrollViewer>
</Window>
'@
$window = [Windows.Markup.XamlReader]::Load((New-Object Xml.XmlNodeReader $xaml))
$window.MaxHeight = [Windows.SystemParameters]::WorkArea.Height      # it scrolls on a small screen
$ui = @{}
$xaml.SelectNodes("//*[@*[local-name()='Name']]") | ForEach-Object { $n = $_.GetAttribute("Name", "http://schemas.microsoft.com/winfx/2006/xaml"); if ($n -and $window.FindName($n)) { $ui[$n] = $window.FindName($n) } }

$log = Join-Path $PSScriptRoot "data\app.log"
$script:job = $null; $script:doing = ""; $script:file = ""; $script:started = $null
$player = New-Object Media.SoundPlayer

function Show-Result([string]$Title, [string]$Text, [bool]$File) {
    $ui.ResultTitle.Text = $Title; $ui.ResultText.Text = $Text
    $ui.Open.Visibility = if ($File) { "Visible" } else { "Collapsed" }
    $ui.Result.Visibility = "Visible"
}
function Read-Log {
    if (-not (Test-Path $log)) { return "" }
    $s = [IO.File]::Open($log, "Open", "Read", "ReadWrite")
    try { return (New-Object IO.StreamReader($s, [Text.Encoding]::UTF8)).ReadToEnd() } finally { $s.Close() }
}
function Find-Uv { [bool]((Get-Command uv -ErrorAction SilentlyContinue) -or (Test-Path "$env:LOCALAPPDATA\Microsoft\WinGet\Links\uv.exe")) }

# How easily it wakes up: make.ps1's -Sensitivity, and how "hey jarvis" did with each (2026-12-26, new clips, two thirds with noise).
$levels = @(
    @{ value = 0.4; name = "Very easily (0.4)"; hint = "For a noisy car, or if it often misses you. In our test it heard 99% of `"hey jarvis`", and 16% of very similar words woke it." },
    @{ value = 0.5; name = "Easily (0.5)"; hint = "LiveKit's own setting. In our test it heard 98% of `"hey jarvis`", and 13% of very similar words woke it." },
    @{ value = 0.6; name = "Balanced (0.6, recommended)"; hint = "The best mix. In our test it heard 96% of `"hey jarvis`", and 9% of very similar words woke it." },
    @{ value = 0.7; name = "Strictly (0.7)"; hint = "If it keeps waking up by mistake. In our test it heard 93% of `"hey jarvis`", and 7% of very similar words woke it." },
    @{ value = $null; name = "Custom"; hint = "Type a number from 0.1 to 0.9, for example 0.55. Lower wakes up more easily, higher is stricter." })
foreach ($l in $levels) { $ui.Level.Items.Add($l.name) | Out-Null }
$ui.Level.Add_SelectionChanged({
    $new = $levels[$ui.Level.SelectedIndex]
    $ui.LevelHint.Text = $new.hint
    if ($new.value) { $script:last = $new.value } elseif (-not $ui.Custom.Text) { $ui.Custom.Text = Format-Level $script:last }   # starts from the choice before
    $ui.Custom.Visibility = if ($new.value) { "Collapsed" } else { "Visible" }
})
function Format-Level($Value) { ([double]$Value).ToString([cultureinfo]::InvariantCulture) }
# The chosen number; $null if what was typed isn't one from 0.1 to 0.9. "0,55" is fine too.
function Get-Level {
    $l = $levels[$ui.Level.SelectedIndex]
    if ($l.value) { return $l.value }
    $n = 0.0
    if ([double]::TryParse($ui.Custom.Text.Trim().Replace(",", "."), "AllowDecimalPoint", [cultureinfo]::InvariantCulture, [ref]$n) -and $n -ge 0.1 -and $n -le 0.9) { $n }
}
$ui.Level.SelectedIndex = 2

# Which voices are on. The choice is kept for the next time; without an NVIDIA card, Chatterbox starts off, because it would take hours.
$engines = "Piper", "Kokoro", "Chatterbox"
$choice = Join-Path $PSScriptRoot "data\voices.txt"
function Get-Voices { @($engines | Where-Object { $ui[$_].IsChecked }) }
function Show-Voices {
    $on = @(Get-Voices)
    $ui.VoicesHint.Text = if (-not $on) { "Turn on at least one." }
        elseif ($ui.Chatterbox.IsChecked) { "More kinds of voices take longer, but it learns more ways to say your wake word." }
        else { "Turn on Chatterbox too for more kinds of voices. It takes longer." }
    foreach ($b in "Listen", "Make") { $ui[$b].IsEnabled = [bool]$on -and -not $script:job }
}
$on = if (Test-Path $choice) { @((Get-Content $choice) -split ", ") } elseif (Get-Command nvidia-smi -ErrorAction SilentlyContinue) { $engines } else { "Piper", "Kokoro" }
foreach ($e in $engines) { $ui[$e].IsChecked = $on -contains $e; $ui[$e].Add_Click({
    Show-Voices
    New-Item -ItemType Directory -Force (Split-Path $choice) | Out-Null
    Set-Content $choice ((Get-Voices) -join ", ") -Encoding ascii }) }
Show-Voices

# Words with commas between them: only letters, digits, ' and -, without empty parts.
function Get-Words([string]$Text) {
    @($Text -split "," | ForEach-Object { ($_ -replace '[^\p{L}\p{Nd}'' -]', ' ' -replace '\s+', ' ').Trim(" -") } | Where-Object { $_ -match '\p{L}' })
}
# What is in the boxes: the phrase, how the voices say it, and what to ignore.
function Read-Boxes {
    $phrase = ($ui.Phrase.Text -replace '[^\p{L}\p{Nd}'' -]', ' ' -replace '\s+', ' ').Trim(" -")
    $say = @(if ($ui.SamplesBox.Visibility -eq "Visible") { Get-Words $ui.Say.Text })
    $more = @(Get-Words $ui.More.Text)
    if ($more -and -not $say) { $say = @($phrase) }      # -Say replaces the phrase, so it has to be in there too
    $say = ($say + $more) -join ", "
    @{ phrase = $phrase; say = $say; ignore = (Get-Words $ui.Ignore.Text) -join ", "; skip = (Get-Skip $phrase) }
}
# The similar words that are off: all of them, or the ones without a tick in the list that Listen made for this phrase.
$script:similarFor = ""
function Get-Skip([string]$Phrase) {
    if (-not $ui.Similar.IsChecked) { return "all" }
    if ($script:similarFor -ne $Phrase) { return "" }
    $off = @($ui.SimilarWords.Children | Where-Object { -not $_.IsChecked } | ForEach-Object { $_.Content })
    if ($off -and $off.Count -eq $ui.SimilarWords.Children.Count) { "all" } else { $off -join ", " }
}
function Show-Similar([string]$Phrase, [string[]]$Words) {
    $off = @(if ($script:similarFor -eq $Phrase) { $ui.SimilarWords.Children | Where-Object { -not $_.IsChecked } | ForEach-Object { $_.Content } })
    $ui.SimilarWords.Children.Clear()
    foreach ($w in $Words) {
        $c = New-Object Windows.Controls.CheckBox
        $c.Content = $w; $c.IsChecked = $off -notcontains $w; $c.Width = 126; $c.FontSize = 13; $c.Margin = "0,4,0,0"
        $ui.SimilarWords.Children.Add($c) | Out-Null
    }
    $script:similarFor = $Phrase
    Show-SimilarBox
}
function Show-SimilarBox { $ui.SimilarBox.Visibility = if ($ui.Similar.IsChecked -and $ui.SimilarWords.Children.Count) { "Visible" } else { "Collapsed" } }

# The results maker.py saved next to a model; $null if there are none.
function Read-Results([string]$Name) {
    try { Get-Content -LiteralPath "$PSScriptRoot\models\$Name.json" -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json } catch { $null }
}
function Show-Stats {
    $r = if ($ui.Files.SelectedItem) { Read-Results $ui.Files.SelectedItem }
    $ui.Test.Content = if ($r.results) { "Test it again" } else { "Test it" }
    if (-not $r.results) { $ui.Stats.Text = "Not tested yet."; return }
    $ways = if ($r.say) { $r.say } else { $r.phrase }
    $text = "Tested on $($r.tested) with computer voices it never heard, saying: $ways"
    foreach ($k in @(@("the wake word", "Heard your wake word"), @("words that sound like it", "Woke up to similar words"), @("everyday sentences", "Woke up to normal talk"))) {
        $n = $r.results.($k[0])
        if ($n) { $text += "`n$([char]0x2022) $($k[1]): $($n.quiet[0])/$($n.quiet[1]), with noise $($n.noisy[0])/$($n.noisy[1])" }
    }
    $level = $levels | Where-Object { $_.value -and $r.sensitivity -and [Math]::Abs($_.value - $r.sensitivity) -lt 0.0001 }
    if ($r.sensitivity) {
        $name = if ($level) { ($level.name -split " \(")[0].ToLower() } else { "custom" }
        $text += "`n$([char]0x2022) Made to wake up: $name ($(Format-Level $r.sensitivity))"
    }
    if ($r.voices) { $text += "`n$([char]0x2022) Voices: $((Get-Culture).TextInfo.ToTitleCase($r.voices))" }
    $ui.Stats.Text = $text
}
# Fills the list with the files in models, and picks $Name (or keeps what was picked).
function Update-Files([string]$Name = $ui.Files.SelectedItem) {
    $names = @(Get-ChildItem "$PSScriptRoot\models" -Filter *.onnx -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | ForEach-Object BaseName)
    $ui.Files.Items.Clear()
    foreach ($n in $names) { $ui.Files.Items.Add($n) | Out-Null }
    $ui.Files.SelectedIndex = [Math]::Max(0, [array]::IndexOf($names, $Name))
    $ui.Made.Visibility = if ($names) { "Visible" } else { "Collapsed" }
    Show-Stats
}
# A file without saved words (made before they were saved, or somewhere else): are the ones in the boxes right?
function Confirm-Words($Words) {
    $ways = if ($Words.say) { $Words.say } else { $Words.phrase }
    [Windows.MessageBox]::Show($window, "Which words wake up `"$($ui.Files.SelectedItem)`"? It will be tested with:`n`n$ways`n`nNot right? Press Cancel, type them in the boxes at the top, then test again.", "Test it", "OKCancel") -eq "OK"
}
function Start-Test {
    $name = $ui.Files.SelectedItem
    if (-not $name) { return }
    if (-not (Test-Path -LiteralPath "$PSScriptRoot\models\$name.onnx")) { Update-Files; return }
    $r = Read-Results $name
    if ($r.phrase) {
        $words = @{ phrase = "$($r.phrase)"; say = "$($r.say)"; ignore = "$($r.ignore)" }
    } else {
        $words = Read-Boxes
        if ($words.phrase -notmatch '\p{L}') { $words = @{ phrase = ($name -replace "[_\W]+", " ").Trim(); say = ""; ignore = "" } }
        if (-not (Confirm-Words $words)) { return }
    }
    Start-Work "check" $words $name
}
function Start-Work([string]$What, $Words, [string]$Model) {
    $phrase = $Words.phrase; $say = $Words.say; $ignore = $Words.ignore
    if ($phrase -notmatch '\p{L}') { Show-Result "Type your wake word first" "" $false; $ui.Phrase.Focus() | Out-Null; return }
    if ($What -eq "make" -and -not (Get-Level)) {
        Show-Result "Check your own value" "How easily it wakes up has to be a number from 0.1 to 0.9, for example 0.55." $false
        $ui.Custom.Focus() | Out-Null; return
    }
    $first = -not (Test-Path "$PSScriptRoot\.venv\Scripts\python.exe")
    if ($first) {
        $ok = [Windows.MessageBox]::Show($window, "The first time, this downloads the free tools it needs (several GB) into this folder, and installs uv, a small free program, if you don't have it.`n`nContinue?", "One-time setup", "OKCancel")
        if ($ok -ne "OK") { return }
    }
    if ($What -ne "check" -and $ui.Chatterbox.IsChecked -and -not (Test-Path "$PSScriptRoot\.venv-chatterbox\ready.txt")) {
        $ok = [Windows.MessageBox]::Show($window, "Chatterbox needs a one-time download of about 10 GB. It goes into this folder and your user folder.`n`nContinue? To do without it, press Cancel and turn it off.", "Chatterbox voices", "OKCancel")
        if ($ok -ne "OK") { return }
    }
    if ($What -eq "make") {
        if (-not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) {
            $ok = [Windows.MessageBox]::Show($window, "This PC has no NVIDIA graphics card, so it would take many hours.`n`nMake it here anyway?", "This will be slow", "YesNo")
            if ($ok -ne "Yes") { return }
        }
        $name = ($phrase.ToLower() -replace "[^\p{L}\p{Nd}_]+", "_").Trim("_")
        if (Test-Path "$PSScriptRoot\models\$name.onnx") {
            $ok = [Windows.MessageBox]::Show($window, "You already made `"$phrase`". Replace it?", "Wake Word Maker", "YesNo")
            if ($ok -ne "Yes") { return }
        }
    }
    New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
    # One command line for a hidden PowerShell: uv if it's missing, then make.ps1. Everything in it is quoted.
    $q = { param($t) "'" + [Management.Automation.Language.CodeGeneration]::EscapeSingleQuotedStringContent($t) + "'" }
    $line = "`$ProgressPreference='SilentlyContinue'; "
    if (-not (Find-Uv)) { $line += "Write-Host 'Installing uv...'; winget install --id astral-sh.uv -e --accept-source-agreements --accept-package-agreements | Out-Null; " }
    $line += "& $(& $q "$PSScriptRoot\make.ps1") $What $(& $q $phrase)"
    if ($say) { $line += " -Say $(& $q $say)" }
    if ($ignore) { $line += " -Ignore $(& $q $ignore)" }
    $skip = if ($What -eq "make") { $Words.skip } elseif ($What -eq "listen" -and -not $ui.Similar.IsChecked) { "all" }   # Listen shows all of them
    if ($skip) { $line += " -Skip $(& $q $skip)" }
    if ($What -ne "check") { $line += " -Voices $(& $q ((Get-Voices) -join ', '))" }
    if ($What -eq "make") { $line += " -Sensitivity $(Format-Level (Get-Level))" }
    if ($Model) { $line += " -NoUpdate -Model $(& $q "$PSScriptRoot\models\$Model.onnx")" }
    $line += "; exit `$LASTEXITCODE"
    $env:PYTHONUNBUFFERED = "1"
    $code = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($line))
    $script:job = Start-Process powershell "-NoProfile -ExecutionPolicy Bypass -EncodedCommand $code" -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    $null = $script:job.Handle      # so its exit code can be read later
    $script:doing = $What; $script:phrase = $phrase; $script:started = Get-Date
    foreach ($b in "Listen", "Make", "Phrase", "More", "Ignore", "Similar", "SimilarBox", "Level", "Custom", "Say", "Files", "Test", "Piper", "Kokoro", "Chatterbox") { $ui[$b].IsEnabled = $false }
    $ui.Result.Visibility = "Collapsed"; $ui.Working.Visibility = "Visible"
    $ui.Bar.Value = 0; $ui.Bar.IsIndeterminate = $true
    $ui.Step.Text = if ($first) { "Setting up (only the first time)..." } else { "Starting..." }
    [Win.Power]::SetThreadExecutionState(2147483649) | Out-Null       # stay awake
    $timer.Start()
}
function Stop-Work {
    $timer.Stop()
    [Win.Power]::SetThreadExecutionState(2147483648) | Out-Null
    $script:job = $null
    foreach ($b in "Listen", "Make", "Phrase", "More", "Ignore", "Similar", "SimilarBox", "Level", "Custom", "Say", "Files", "Test", "Piper", "Kokoro", "Chatterbox") { $ui[$b].IsEnabled = $true }
    Show-Voices
    $ui.Working.Visibility = "Collapsed"
}
# The steps of make.ps1's output, and where each one starts and ends on the bar.
$steps = @(
    @("download", "Downloading sounds (only the first time)", 0, 15), @(" tts", "Making the voices", 15, 25),
    @(" mix ", "Adding noise and rooms", 25, 30), @("train standard", "Training", 30, 95),
    @("calibrate", "Finishing", 95, 97), @("export", "Finishing", 95, 97),
    @(" check ", "Testing", 0, 100))
function Show-Progress([string]$Text) {
    $m = [regex]::Matches($Text, '(?m)^  ([\w ]+): (?:(\d+)/(\d+)|\.\.\.)')
    if ($Text -match "Trained in") { $ui.Bar.IsIndeterminate = $false; $ui.Bar.Value = 97; $ui.Step.Text = "Checking how well it works"; return }
    if (-not $m.Count) { return }
    $last = $m[$m.Count - 1]
    foreach ($s in $steps) {
        if (" $($last.Groups[1].Value) " -notlike "*$($s[0])*") { continue }
        $part = if ($last.Groups[3].Success -and [int]$last.Groups[3].Value) { [int]$last.Groups[2].Value / [int]$last.Groups[3].Value } else { 0 }
        $ui.Bar.IsIndeterminate = $false
        $ui.Bar.Value = $s[2] + ($s[3] - $s[2]) * $part
        $ui.Step.Text = $s[1] + $(if ($part) { ": {0:P0}" -f $part } else { "..." })
        return
    }
}
function Complete-Work {
    $text = Read-Log; $code = $script:job.ExitCode; $what = $script:doing
    Stop-Work
    if ($what -eq "listen" -and $code -eq 0 -and $text -match '(?m)^\d+ samples in (.+?)\s*$') {
        $ui.Samples.Children.Clear(); $i = 0
        foreach ($wav in Get-ChildItem -LiteralPath $Matches[1] -Filter *.wav | Sort-Object Name) {
            $i++
            $b = New-Object Windows.Controls.Button
            $b.Content = "$([char]0x25B6)  $i"; $b.Tag = $wav.FullName; $b.Margin = "0,0,8,8"; $b.Padding = "14,7"
            [Windows.Automation.AutomationProperties]::SetName($b, "Play voice $i")
            $b.Add_Click({ $player.SoundLocation = $this.Tag; $player.Play() })
            $ui.Samples.Children.Add($b) | Out-Null
        }
        $ui.SamplesBox.Visibility = "Visible"
        if ($text -match '(?m)^Similar words: (.+?)\s*$') { Show-Similar $script:phrase ($Matches[1] -split ", ") }
        elseif ($ui.Similar.IsChecked) { Show-Similar $script:phrase @() }
    } elseif ($what -eq "make" -and $code -eq 0 -and $text -match '(?m)^Trained in .+?: (.+?)\s*$') {
        $script:file = $Matches[1]
        Show-Result "Done: $(Split-Path $script:file -Leaf)" "See below how it did in the test. Now try it with your own voice." $true
        Update-Files ([IO.Path]::GetFileNameWithoutExtension($script:file))
        $window.Activate() | Out-Null
    } elseif ($what -eq "check" -and $code -eq 0) {
        Show-Stats
    } else {
        $err = if (Test-Path "$log.err") { Get-Content "$log.err" -Encoding UTF8 -Tail 300 } else { @() }
        $why = @($err + ($text -split "`r?`n") | Where-Object { $_ -match "^(Stopped: |\w*Error: |error: )" } | Select-Object -Last 1)
        $say = if ($why) { $why[0] } else { "Check your internet connection and try again." }
        Show-Result "That didn't work" "$say`n`nDetails: data\app.log and data\app.log.err" $false
    }
}
$timer = New-Object Windows.Threading.DispatcherTimer
$timer.Interval = [TimeSpan]::FromSeconds(1)
$timer.Add_Tick({ if ($script:job.HasExited) { Complete-Work } else { Show-Progress (Read-Log) } })
# Only this window's own work: the hidden PowerShell and what it started.
function Stop-Job2 { & taskkill /T /F /PID $script:job.Id *> $null }

$ui.Listen.Add_Click({ Start-Work "listen" (Read-Boxes) })
$ui.Make.Add_Click({ Start-Work "make" (Read-Boxes) })
$ui.Similar.Add_Click({ Show-SimilarBox })
$ui.TickAll.Add_Click({ foreach ($c in $ui.SimilarWords.Children) { $c.IsChecked = $true } })
$ui.TickNone.Add_Click({ foreach ($c in $ui.SimilarWords.Children) { $c.IsChecked = $false } })
$ui.Test.Add_Click({ Start-Test })
$ui.Files.Add_SelectionChanged({ Show-Stats })
$ui.Cancel.Add_Click({ if ($script:job) { Stop-Job2; Stop-Work; Show-Result "Stopped" "" $false } })
$ui.Open.Add_Click({ Start-Process explorer.exe "/select,`"$script:file`"" })
$window.Add_Closing({
    if (-not $script:job) { return }
    if ([Windows.MessageBox]::Show($window, "It's still working. Stop it?", "Wake Word Maker", "YesNo") -eq "Yes") { Stop-Job2; Stop-Work } else { $_.Cancel = $true }
})
Update-Files
$ui.Phrase.Focus() | Out-Null
$window.ShowDialog() | Out-Null
