Attribute VB_Name = "VBA2SRC_Sample"
Option Explicit

' Windows版ExcelのVBA7（32 / 64ビット）からEXEを直接起動する。
Private Type STARTUPINFO
    cb As Long
    Reserved As LongPtr
    Desktop As LongPtr
    Title As LongPtr
    X As Long
    Y As Long
    XSize As Long
    YSize As Long
    XCountChars As Long
    YCountChars As Long
    FillAttribute As Long
    Flags As Long
    ShowWindow As Integer
    Reserved2Size As Integer
    Reserved2 As LongPtr
    StdIn As LongPtr
    StdOut As LongPtr
    StdErr As LongPtr
End Type

Private Type PROCESS_INFORMATION
    ProcessHandle As LongPtr
    ThreadHandle As LongPtr
    ProcessId As Long
    ThreadId As Long
End Type

Private Declare PtrSafe Function CreateProcessW Lib "kernel32" ( _
    ByVal ExeName As LongPtr, ByVal CommandLine As LongPtr, ByVal ProcessAttributes As LongPtr, _
    ByVal ThreadAttributes As LongPtr, ByVal InheritHandles As Long, ByVal CreationFlags As Long, _
    ByVal Environment As LongPtr, ByVal CurrentDirectory As LongPtr, _
    ByRef Startup As STARTUPINFO, ByRef Info As PROCESS_INFORMATION) As Long
Private Declare PtrSafe Function WaitForSingleObject Lib "kernel32" (ByVal Handle As LongPtr, ByVal Milliseconds As Long) As Long
Private Declare PtrSafe Function GetExitCodeProcess Lib "kernel32" (ByVal Handle As LongPtr, ByRef ExitCode As Long) As Long
Private Declare PtrSafe Function CloseHandle Lib "kernel32" (ByVal Handle As LongPtr) As Long

Public LastInspection As Object

Public Sub ExtractOne()
    Dim ws As Worksheet
    Set ws = ThisWorkbook.Worksheets("単体抽出")
    On Error GoTo Failed
    Dim inputPath As String, outputDir As String
    inputPath = RequiredCell(ws.Range("A2"))
    outputDir = RequiredCell(ws.Range("A3"))
    ShowResult ws, RunCli("extract " & QuoteArg(inputPath) & " --output " & QuoteArg(outputDir)), outputDir
    Exit Sub
Failed:
    ShowError ws, Err.Description
End Sub

Public Sub ExtractBatch()
    RunWithFileList ThisWorkbook.Worksheets("一括抽出"), "extract"
End Sub

Public Sub InspectFile()
    Dim ws As Worksheet, tsv As String, code As Long
    Set ws = ThisWorkbook.Worksheets("抽出情報")
    On Error GoTo Failed
    Set LastInspection = Nothing
    ClearTable ws, 1, 2
    tsv = TempPath()
    code = RunCli("inspect " & QuoteArg(RequiredCell(ws.Range("A2"))) & " --tsv " & QuoteArg(tsv))
    If code = 0 Or code = 3 Then
        Set LastInspection = ReadInspectionFields(tsv)
        WriteInspection ws, LastInspection
        ShowResult ws, code, LastInspection.Count & " 項目"
    Else
        ShowResult ws, code
    End If
    RemoveTemp tsv
    Exit Sub
Failed:
    ShowError ws, Err.Description
    RemoveTemp tsv
End Sub

Public Sub CompareToHtml()
    RunWithFileList ThisWorkbook.Worksheets("比較HTML"), "compare"
End Sub

Public Sub CompareInApp()
    RunWithFileList ThisWorkbook.Worksheets("比較画面"), "gui"
End Sub

Public Sub SearchFiles()
    RunWithFileList ThisWorkbook.Worksheets("検索"), "search"
End Sub

Public Sub ExportSavedComparison()
    Dim ws As Worksheet
    Set ws = ThisWorkbook.Worksheets("保存比較をHTML化")
    On Error GoTo Failed
    Dim inputDir As String, htmlPath As String, base As String, target As String
    inputDir = RequiredCell(ws.Range("A2"))
    htmlPath = RequiredCell(ws.Range("B2"))
    base = RequiredCell(ws.Range("A4"))
    target = RequiredCell(ws.Range("B4"))
    ShowResult ws, RunCli("html " & QuoteArg(inputDir) & " --output " & QuoteArg(htmlPath) & _
                        " --base " & QuoteArg(base) & " --target " & QuoteArg(target)), htmlPath
    Exit Sub
Failed:
    ShowError ws, Err.Description
End Sub

Private Sub RunWithFileList(ByVal ws As Worksheet, ByVal action As String)
    Dim inputList As String, tsv As String, outputDir As String, htmlPath As String
    Dim args As String, code As Long
    On Error GoTo Failed
    If action = "search" Then ClearTable ws, 2, 5

    inputList = TempPath()
    WriteUtf8 inputList, PathsFromColumn(ws, IIf(action = "compare" Or action = "gui", 2, 1))
    args = " --input-list " & QuoteArg(inputList)
    Select Case action
        Case "extract"
            outputDir = RequiredCell(ws.Range("B2"))
            code = RunCli("extract" & args & " --output " & QuoteArg(outputDir))
            ShowResult ws, code, outputDir
        Case "compare"
            outputDir = RequiredCell(ws.Range("B2"))
            ' フォルダ内での再実行に備え、比較レポート名に日時とランダムな名前を付ける。
            htmlPath = FileSystem().BuildPath(outputDir, "比較結果_" & Format$(Now, "yyyymmdd_hhnnss") & "_" & _
                                             FileSystem().GetBaseName(FileSystem().GetTempName()) & ".html")
            code = RunCli("compare" & args & " --mode " & QuoteArg(RequiredCell(ws.Range("B4"))) & " --html " & QuoteArg(htmlPath))
            ShowResult ws, code, htmlPath
        Case "gui"
            code = RunCli("gui --page compare --run --mode " & QuoteArg(RequiredCell(ws.Range("B2"))) & args, False)
            ' EXEが起動後に一覧を読むため、この非同期処理の一覧はWindowsの一時フォルダに残す。
            inputList = vbNullString
            ws.Range("C2").Value2 = "比較ページを起動しました"
        Case "search"
            outputDir = RequiredCell(ws.Range("B2"))
            tsv = TempPath()
            code = RunCli("search" & args & " --output " & QuoteArg(outputDir) & _
                          " --query " & QuoteArg(RequiredCell(ws.Range("B4"))) & " --tsv " & QuoteArg(tsv))
            If code = 0 Or code = 3 Then
                ShowResult ws, code, WriteSearchResults(ws, tsv) & " 件一致"
            Else
                ShowResult ws, code
            End If
    End Select
    RemoveTemp tsv
    RemoveTemp inputList
    Exit Sub
Failed:
    ShowError ws, Err.Description
    RemoveTemp tsv
    RemoveTemp inputList
End Sub

' inspectのTSVを、キーが大文字小文字を区別するDictionaryとして読み込む。
' 例　Set fields = ReadInspectionFields(tsvPath)
'     If fields.Exists("SHA256.txt / SHA-256") Then Debug.Print fields("SHA256.txt / SHA-256")
Public Function ReadInspectionFields(ByVal tsvPath As String) As Object
    Dim result As Object, lines As Variant, values As Variant, row As Long
    Set result = CreateObject("Scripting.Dictionary")
    lines = TsvLines(tsvPath, "key" & vbTab & "value")
    For row = 1 To UBound(lines)
        If Len(lines(row)) > 0 Then
            values = Split(lines(row), vbTab)
            If UBound(values) <> 1 Then Err.Raise 5, , "抽出情報の列数を確認してください。"
            result.Add UnescapeTsv(CStr(values(0))), UnescapeTsv(CStr(values(1)))
        End If
    Next
    Set ReadInspectionFields = result
End Function

Private Sub WriteInspection(ByVal ws As Worksheet, ByVal fields As Object)
    If fields.Count = 0 Then Exit Sub
    Dim output() As Variant, key As Variant, row As Long
    ReDim output(1 To fields.Count, 1 To 2)
    For Each key In fields.Keys
        row = row + 1
        output(row, 1) = CellText(CStr(key))
        output(row, 2) = CellText(CStr(fields(key)))
    Next
    ws.Range("A8").Resize(fields.Count, 2).Value2 = output
End Sub

Private Function WriteSearchResults(ByVal ws As Worksheet, ByVal tsvPath As String) As Long
    Dim lines As Variant, values As Variant, row As Long, col As Long, count As Long, output() As Variant
    lines = TsvLines(tsvPath, "path" & vbTab & "kind" & vbTab & "location" & vbTab & "value")
    count = UBound(lines)
    If Len(lines(count)) = 0 Then count = count - 1
    If count < 1 Then Exit Function
    ReDim output(1 To count, 1 To 4)
    For row = 1 To count
        values = Split(lines(row), vbTab)
        If UBound(values) <> 3 Then Err.Raise 5, , "検索結果の列数を確認してください。"
        For col = 0 To 3
            output(row, col + 1) = CellText(UnescapeTsv(CStr(values(col))))
        Next
    Next
    ws.Range("B8").Resize(count, 4).Value2 = output
    WriteSearchResults = count
End Function

Private Function CellText(ByVal value As String) As String
    ' 外部ファイル由来の文字列をExcelの式として実行しない。
    CellText = "'" & Left$(value, 32767)
End Function

Private Sub ClearTable(ByVal ws As Worksheet, ByVal firstCol As Long, ByVal lastCol As Long)
    Dim lastRow As Long, col As Long
    lastRow = 7
    For col = firstCol To lastCol
        lastRow = Application.Max(lastRow, ws.Cells(ws.Rows.Count, col).End(xlUp).Row)
    Next
    If lastRow >= 8 Then ws.Range(ws.Cells(8, firstCol), ws.Cells(lastRow, lastCol)).ClearContents
End Sub

Private Function PathsFromColumn(ByVal ws As Worksheet, ByVal minCount As Long) As String
    Dim lastRow As Long, row As Long, count As Long, value As String, paths() As String
    lastRow = ws.Cells(ws.Rows.Count, "A").End(xlUp).Row
    If lastRow >= 2 Then
        ReDim paths(0 To lastRow - 2)
        For row = 2 To lastRow
            value = CellPath(ws.Cells(row, "A"))
            If Len(value) > 0 Then
                If InStr(value, vbCr) Or InStr(value, vbLf) Then Err.Raise 5, , "パスは1セルに1件入力してください。"
                paths(count) = value
                count = count + 1
            End If
        Next
    End If
    If count < minCount Then Err.Raise 5, , "A列の2行目以降にパスを" & minCount & "件以上入力してください。"
    ReDim Preserve paths(0 To count - 1)
    PathsFromColumn = Join(paths, vbLf) & vbLf
End Function

Private Function CellPath(ByVal cell As Range) As String
    Dim value As String
    value = Trim$(CStr(cell.Value2))
    ' エクスプローラーの「パスのコピー」で付いた引用符を取り除く。
    If Left$(value, 1) = """" And Right$(value, 1) = """" And Len(value) >= 2 Then
        value = Mid$(value, 2, Len(value) - 2)
    End If
    CellPath = value
End Function

Private Function RequiredCell(ByVal cell As Range) As String
    RequiredCell = CellPath(cell)
    If Len(RequiredCell) = 0 Then Err.Raise 5, , cell.Address(False, False) & " に値を入力してください。"
End Function

Private Function FileSystem() As Object
    Set FileSystem = CreateObject("Scripting.FileSystemObject")
End Function

Private Function ResolveExe() As String
    Dim fs As Object
    Set fs = FileSystem()
    ResolveExe = CellPath(ThisWorkbook.Worksheets("設定").Range("B2"))
    If Len(ResolveExe) = 0 And Len(ThisWorkbook.Path) > 0 Then
        ResolveExe = fs.BuildPath(ThisWorkbook.Path, "VBA2SRC.exe")
        If Not fs.FileExists(ResolveExe) Then
            ResolveExe = fs.BuildPath(ThisWorkbook.Path, "..\dist\VBA2SRC.exe")
        End If
    End If
    If Not fs.FileExists(ResolveExe) Then Err.Raise 53, , "設定シートのB2にVBA2SRC.exeのフルパスを入力してください。"
    ResolveExe = fs.GetAbsolutePathName(ResolveExe)
End Function

Private Function RunCli(ByVal args As String, Optional ByVal wait As Boolean = True) As Long
    Dim startup As STARTUPINFO, info As PROCESS_INFORMATION
    Dim exe As String, command As String, folder As String, exitCode As Long, lastError As Long
    exe = ResolveExe()
    folder = ThisWorkbook.Path
    If Not FileSystem().FolderExists(folder) Then folder = FileSystem().GetParentFolderName(exe)
    command = QuoteArg(exe) & " " & args & vbNullChar
    startup.cb = LenB(startup)
    ' cmd.exeを経由せず、UTF-16のパスと引数をそのまま渡す。
    If CreateProcessW(StrPtr(exe), StrPtr(command), 0, 0, 0, 0, 0, StrPtr(folder), startup, info) = 0 Then
        lastError = Err.LastDllError
        Err.Raise 5, , "EXEを起動できませんでした（Windows エラー " & lastError & "）。"
    End If
    CloseHandle info.ThreadHandle
    If wait Then
        If WaitForSingleObject(info.ProcessHandle, -1) = 0 Then
            If GetExitCodeProcess(info.ProcessHandle, exitCode) = 0 Then exitCode = -1
        Else
            exitCode = -1
        End If
    End If
    CloseHandle info.ProcessHandle
    RunCli = exitCode
End Function

Private Function QuoteArg(ByVal value As String) As String
    Dim idx As Long, slashes As Long, ch As String, result As String
    result = """"
    For idx = 1 To Len(value)
        ch = Mid$(value, idx, 1)
        If ch = "\" Then
            slashes = slashes + 1
        Else
            If ch = """" Then
                result = result & String$(2 * slashes + 1, "\")
            Else
                result = result & String$(slashes, "\")
            End If
            result = result & ch
            slashes = 0
        End If
    Next
    QuoteArg = result & String$(2 * slashes, "\") & """"
End Function

Private Function TempPath() As String
    Dim fs As Object
    Set fs = FileSystem()
    TempPath = fs.BuildPath(fs.GetSpecialFolder(2).Path, "VBA2SRC-" & fs.GetTempName())
End Function

Private Sub RemoveTemp(ByVal path As String)
    On Error Resume Next
    If Len(path) > 0 Then Kill path
End Sub

Private Sub WriteUtf8(ByVal path As String, ByVal text As String)
    With CreateObject("ADODB.Stream")
        .Type = 2
        .Charset = "utf-8"
        .Open
        .WriteText text
        .SaveToFile path, 2
        .Close
    End With
End Sub

Private Function TsvLines(ByVal path As String, ByVal expectedHeader As String) As Variant
    Dim text As String, lines As Variant
    With CreateObject("ADODB.Stream")
        .Type = 2
        .Charset = "utf-8"
        .Open
        .LoadFromFile path
        text = .ReadText()
        .Close
    End With
    lines = Split(Replace(text, vbCrLf, vbLf), vbLf)
    If UBound(lines) < 0 Then Err.Raise 5, , "TSVが空です。"
    If lines(0) <> expectedHeader Then Err.Raise 5, , "TSVのヘッダーを確認してください。"
    TsvLines = lines
End Function

Private Function UnescapeTsv(ByVal value As String) As String
    Dim parts As Variant, idx As Long
    parts = Split(value, "\")
    If UBound(parts) < 1 Then
        UnescapeTsv = value
        Exit Function
    End If
    ' 連続するバックスラッシュは2つで1つを表す。その他は次の先頭文字を復元する。
    idx = 1
    Do While idx <= UBound(parts)
        If Len(parts(idx)) = 0 And idx < UBound(parts) Then
            parts(idx) = "\" & parts(idx + 1)
            parts(idx + 1) = vbNullString
            idx = idx + 2
        Else
            Select Case Left$(parts(idx), 1)
                Case "t": parts(idx) = vbTab & Mid$(parts(idx), 2)
                Case "r": parts(idx) = vbCr & Mid$(parts(idx), 2)
                Case "n": parts(idx) = vbLf & Mid$(parts(idx), 2)
                Case Else: parts(idx) = "\" & parts(idx)
            End Select
            idx = idx + 1
        End If
    Loop
    UnescapeTsv = Join(parts, vbNullString)
End Function

Private Sub ShowResult(ByVal ws As Worksheet, ByVal code As Long, Optional ByVal details As String = "")
    Dim status As String
    Select Case code
        Case 0: status = "完了"
        Case 3: status = "一部完了"
        Case 130: status = "中止"
        Case Else: status = "失敗"
    End Select
    ws.Range("C2").Value2 = status & "（終了コード " & code & "）"
    If Len(details) > 0 Then ws.Range("C2").Value2 = status & "（" & code & "） " & details
End Sub

Private Sub ShowError(ByVal ws As Worksheet, ByVal message As String)
    ws.Range("C2").Value2 = "失敗  " & message
End Sub
