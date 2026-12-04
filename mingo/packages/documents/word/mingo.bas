Attribute VB_Name = "Mingo"
' The «Mingo» tab of Word (ribbon.xml): each button asks Mingo, running on this PC, to work on the document in
' front. Mingo listens only on 127.0.0.1; the port and the key of this session are in its instance.json.
' Built into Mingo.dotm by packaging/make_word_tab.py; Mingo copies that file into Word's STARTUP folder.
Option Explicit

Public Sub MingoCorreggi(control As IRibbonControl)
    WorkOnDocument "correct"
End Sub

Public Sub MingoSchematizza(control As IRibbonControl)
    If MsgBox("Mingo riscrive questo documento come appunti in ordine: titoli e punti, con i concetti sbagliati " & _
              "segnati. Con Ctrl+Z torni a com'era." & vbCrLf & vbCrLf & "Procedo?", _
              vbOKCancel + vbQuestion, "Mingo") <> vbOK Then Exit Sub
    WorkOnDocument "outline"
End Sub

Public Sub MingoLiveAccendi(control As IRibbonControl)
    WorkOnDocument "live"
End Sub

Public Sub MingoLiveSpegni(control As IRibbonControl)
    Tell Ask("/api/action", "{""action"": ""doc_live_stop"", ""args"": {}}")
End Sub

Public Sub MingoChiedi(control As IRibbonControl)
    Dim onDoc As String  ' the chat opens on this document: «correggilo» means it
    If Documents.Count > 0 Then
        onDoc = ", ""run"": {""action"": ""doc_from_word"", ""args"": {""hwnd"": " & CStr(ActiveWindow.Hwnd) & _
              ", ""title"": " & JsonString(ActiveWindow.Caption) & "}}"
    End If
    Tell Ask("/api/bar", "{""op"": ""show""" & onDoc & "}"), True
End Sub

Private Sub WorkOnDocument(mode As String)
    If Documents.Count = 0 Then
        MsgBox "Apri prima il documento su cui vuoi lavorare.", vbInformation, "Mingo"
        Exit Sub
    End If
    Dim body As String
    body = "{""action"": ""doc_run"", ""args"": {""mode"": """ & mode & """, ""hwnd"": " & CStr(ActiveWindow.Hwnd) & _
           ", ""title"": " & JsonString(ActiveWindow.Caption) & ", ""word"": true, ""path"": """", " & _
           """program"": ""winword.exe""}}"
    Tell Ask("/api/action", body)
End Sub

' The first line of Mingo's answer in Word's status bar; a box when Mingo is off
Private Sub Tell(answer As String, Optional quiet As Boolean = False)
    If answer = vbNullChar Then
        MsgBox "Mingo non è acceso. Aprilo (dal menu Start, «Mingo») e riprova.", vbInformation, "Mingo"
    ElseIf Not quiet And Len(answer) > 0 Then
        Application.StatusBar = "Mingo: " & Split(answer, vbLf)(0)
    End If
End Sub

' POST to Mingo; the «text» of its answer, or vbNullChar when Mingo cannot be reached
Private Function Ask(path As String, body As String) As String
    Dim info As String, http As Object
    On Error GoTo Off
    info = ReadText(Environ("LOCALAPPDATA") & "\Mingo\instance.json")
    Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
    http.setProxy 1  ' straight to this PC, never through a proxy
    http.setTimeouts 2000, 2000, 10000, 10000
    http.Open "POST", "http://127.0.0.1:" & JsonValue(info, "port") & path, False
    http.setRequestHeader "Content-Type", "application/json"
    http.setRequestHeader "X-Mingo-Token", JsonValue(info, "token")
    http.send body
    If http.Status <> 200 Then GoTo Off
    Ask = JsonValue(http.responseText, "text")
    Exit Function
Off:
    Ask = vbNullChar
End Function

Private Function ReadText(file As String) As String
    Dim f As Integer
    f = FreeFile
    Open file For Input As #f
    ReadText = Input$(LOF(f), #f)
    Close #f
End Function

' The value of "key" in a flat JSON object: a number, or a string with its escapes undone
Private Function JsonValue(json As String, key As String) As String
    Dim at As Long, i As Long, c As String, out As String
    at = InStr(1, json, """" & key & """:")
    If at = 0 Then Exit Function
    i = at + Len(key) + 3
    Do While Mid$(json, i, 1) = " "
        i = i + 1
    Loop
    If Mid$(json, i, 1) <> """" Then
        Do While i <= Len(json) And InStr(",}] ", Mid$(json, i, 1)) = 0
            out = out & Mid$(json, i, 1)
            i = i + 1
        Loop
        JsonValue = out
        Exit Function
    End If
    i = i + 1
    Do While i <= Len(json)
        c = Mid$(json, i, 1)
        If c = """" Then Exit Do
        If c = "\" Then
            i = i + 1
            c = Mid$(json, i, 1)
            Select Case c
                Case "n": c = vbLf
                Case "t": c = vbTab
                Case "r": c = ""
                Case "u": c = ChrW(CLng("&H" & Mid$(json, i + 1, 4))): i = i + 4
            End Select
        End If
        out = out & c
        i = i + 1
    Loop
    JsonValue = out
End Function

Private Function JsonString(text As String) As String
    JsonString = """" & Replace(Replace(Replace(text, "\", "\\"), """", "\"""), vbCr, " ") & """"
End Function
