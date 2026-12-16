"""SSMSと同じSMOで複数のオブジェクトをまとめてスクリプト化する。"""

import base64
import json
import os
import subprocess
from pathlib import Path

from .db import 資格情報

# 接続情報と入力名は標準入力で渡す。スクリプトに入力文字列を展開しない。
処理 = r"""
$ErrorActionPreference='Stop'
$WarningPreference='SilentlyContinue'
[Console]::InputEncoding=[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$request=ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd())
$module=Join-Path $env:LOCALAPPDATA 'VBA2SRC\SqlServer\22.3.0\SqlServer.psd1'
if(Test-Path -LiteralPath $module){Import-Module $module -DisableNameChecking}
else{Import-Module SqlServer -DisableNameChecking}
$options=New-Object Microsoft.SqlServer.Management.Smo.ScriptingOptions
$options.IncludeDatabaseContext=$true
$options.DriAll=$true
$options.Indexes=$true
$options.NoCollation=$true
$options.ScriptSchema=$true
$options.ScriptData=$false
$options.SchemaQualify=$true
$options.SchemaQualifyForeignKeysReferences=$true
$options.ExtendedProperties=$true
$options.AnsiPadding=$true
$options.ScriptBatchTerminator=$false
$outputList=@()
foreach($side in $request){
 $server=New-Object Microsoft.SqlServer.Management.Smo.Server $side.address
 $conn=$server.ConnectionContext
 $conn.TrustServerCertificate=$side.trust
 if($side.login){
    $conn.LoginSecure=$false
    $conn.Login=$side.login
    $conn.Password=$side.secret
    $conn.EncryptConnection=$true
 }
 try{
  foreach($obj in $side.objects){
   try{
    $db=$server.Databases.Item($obj.db)
    $item=switch($obj.kind){
      'U' {$db.Tables.Item($obj.name,$obj.schema)}
      'V' {$db.Views.Item($obj.name,$obj.schema)}
      'P' {$db.StoredProcedures.Item($obj.name,$obj.schema)}
      'TR' {
        if($obj.view){$owner=$db.Views.Item($obj.parent,$obj.owner)}
        else{$owner=$db.Tables.Item($obj.parent,$obj.owner)}
        $owner.Triggers.Item($obj.name)
      }
      default {$db.UserDefinedFunctions.Item($obj.name,$obj.schema)}
    }
    $sql=($item.Script($options) -join "\nGO\n")
    if(!$sql){throw 'Empty script'}
    $outputList+=@{id=$obj.id;sql=$sql+"\nGO\n"}
   }catch{$outputList+=@{id=$obj.id;error=$_.Exception.Message}}
  }
 }finally{$conn.Disconnect()}
}
[Console]::Write((ConvertTo-Json -InputObject $outputList -Compress -Depth 5))
""".replace("\\n", chr(96) + "n")


def 生成(要求, 中止, ログ):
    入力 = []
    for s, 対象 in 要求:
        if not 対象:
            continue
        user, password = 資格情報(s) if s.認証 == "SQL" else ("", "")
        入力.append(
            dict(
                address=s.server, trust=s.trust_server_certificate, login=user, secret=password, objects=対象
            )
        )
    if not 入力 or 中止.is_set():
        return {}
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    cmd = [
        str(exe),
        "-NoProfile",
        "-NonInteractive",
        "-EncodedCommand",
        base64.b64encode(処理.encode("utf-16le")).decode(),
    ]
    with subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as p:
        データ = json.dumps(入力, ensure_ascii=False).encode()
        while True:
            try:
                out, err = p.communicate(データ, timeout=0.4)
                break
            except subprocess.TimeoutExpired:
                データ = None
                if 中止.is_set():
                    p.kill()
                    p.communicate()
                    return {}
    if p.returncode:
        ログ("WARN", "SMOを利用できません。SqlServer PowerShellモジュールを確認してください。")
        return {}
    結果 = {}
    for item in json.loads(out):
        if "error" in item:
            ログ("WARN", item["error"])
        else:
            結果[item["id"]] = item["sql"].replace("\r\n", "\n")
    return 結果
