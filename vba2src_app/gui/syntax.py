"""VBAとTransact-SQLを、コード欄の文字位置に合わせて色分けする。"""

import re
from bisect import bisect_right
from functools import cache
from pathlib import Path

from pygments.lexers import get_lexer_by_name
from pygments.token import Comment, Keyword, Name, Number, Operator, String

プレーン = "プレーンテキスト"
追加言語 = {
    "Python": ("python", ".py .pyw .pyi"), "JavaScript": ("javascript", ".js .mjs .cjs"),
    "JSX": ("jsx", ".jsx"), "TypeScript": ("typescript", ".ts .mts .cts"),
    "TSX": ("tsx", ".tsx"), "HTML": ("html", ".html .htm .xhtml"),
    "CSS": ("css", ".css"), "SCSS": ("scss", ".scss"), "XML": ("xml", ".xml .xsd .xsl .svg .xaml"),
    "YAML": ("yaml", ".yaml .yml"), "Markdown": ("markdown", ".md .markdown"),
    "PowerShell": ("powershell", ".ps1 .psm1 .psd1"), "Bash": ("bash", ".sh .bash .zsh"),
    "Windows Batch": ("bat", ".bat .cmd"), "C": ("c", ".c .h"),
    "C++": ("cpp", ".cpp .cc .cxx .hpp .hh"), "C#": ("csharp", ".cs"),
    "Java": ("java", ".java"), "Go": ("go", ".go"), "Rust": ("rust", ".rs"),
    "PHP": ("php", ".php"), "Ruby": ("ruby", ".rb"), "VB.NET": ("vbnet", ".vb"),
    "INI": ("ini", ".ini .cfg"), "TOML": ("toml", ".toml"), "Dockerfile": ("docker", ".dockerfile"),
}
拡張子別言語 = {拡張子: 言語 for 言語, (_, 拡張子一覧) in 追加言語.items() for 拡張子 in 拡張子一覧.split()}
言語一覧 = ("VBA", "SQL", "JSON", *追加言語, プレーン)

ライト = {
    "keyword": "#0000ff", "comment": "#008000", "string": "#ff0000", "function": "#ff00ff",
    "system": "#007849", "procedure": "#800000", "operator": "#535353", "key": "#795e26",
}
ダーク = {
    "keyword": "#85b7ff", "comment": "#8aca7c", "string": "#ff9394", "function": "#ee9cee",
    "system": "#70d6ae", "procedure": "#ffaf83", "operator": "#c4c8d2", "key": "#f0ca8c",
}
# VS Code Light+ / Dark+ のトークン色。既存のVBA、SQL、JSONの色は共通パレットを維持する。
追加色 = {
    "keyword": ("#0000ff", "#569cd6"), "comment": ("#008000", "#6a9955"),
    "string": ("#a31515", "#ce9178"), "function": ("#795e26", "#dcdcaa"),
    "type": ("#267f99", "#4ec9b0"), "number": ("#098658", "#b5cea8"),
    "variable": ("#001080", "#9cdcfe"), "attribute": ("#e50000", "#9cdcfe"),
    "operator": ("#000000", "#d4d4d4"), "tag": ("#800000", "#569cd6"),
}
for 分類, (明, 暗) in 追加色.items():
    ライト["vscode-" + 分類] = 明
    ダーク["vscode-" + 分類] = 暗



def 言語の拡張子(言語):
    if 言語 in 追加言語:
        return 追加言語[言語][1].split()[0]
    return {"VBA": ".bas", "SQL": ".sql", "JSON": ".json"}.get(言語, ".txt")


def 言語を判定(パス, 本文):
    if パス:
        パス = Path(パス)
        拡張子 = パス.suffix.lower()
        if 拡張子 in {".bas", ".cls", ".frm", ".vba", ".dsr", ".ctl", ".pag"}:
            return "VBA"
        if 拡張子 in {".sql", ".tsql", ".ddl", ".dml"}:
            return "SQL"
        if 拡張子 in {".json", ".jsonc", ".jsonl"}:
            return "JSON"
        if 拡張子 in {"", ".txt"} and {"VBAソース", "VBAまとめ"}.intersection(パス.parts):
            return "VBA"
        if 拡張子 in 拡張子別言語:
            return 拡張子別言語[拡張子]
        if パス.name.lower() in {"dockerfile", "containerfile"}:
            return "Dockerfile"
        if 拡張子 not in {"", ".txt"}:
            return プレーン
    if re.search(
        r"^\s*(?:Attribute VB_\w+\s*=|Option\s+(?:Explicit|Compare|Base|Private Module)\b|"
        r"(?:Public |Private |Friend |Static )?(?:Sub|Function|Property\s+(?:Get|Let|Set))\s+\w+\s*\(|"
        r"End\s+(?:Sub|Function|Property)\b)",
        本文, re.I | re.M,
    ):
        return "VBA"
    if re.search(
        r"""^[^\S\n]*(?:SELECT\s+(?:[@\[\*'"\d]|[^;]*?\bFROM\b)|"""
        r"(?:CREATE|ALTER|DROP)\s+(?:TABLE|VIEW|PROC(?:EDURE)?|FUNCTION|INDEX)\s+\S+|"
        r"INSERT\s+INTO\s+\S+|DELETE\s+FROM\s+\S+|UPDATE\s+\S+\s+SET\b|WITH\s+\w+\s+AS\s*\()",
        本文, re.I | re.M,
    ):
        return "SQL"
    if re.match(r'\s*(?:\{\s*(?:"[^"]*"\s*:|\})|\[\s*[\[{\]"])', 本文):
        return "JSON"
    return プレーン


VBA予約語 = frozenset("""
    access alias and any append as attribute base binary boolean byref byte byval call case class close compare
    const currency date decimal declare defbool defbyte defcur defdate defdbl defdec defint deflng deflnglng
    deflngptr defobj defsng defstr defvar dim do double each else elseif empty end enum eqv erase error event
    exit explicit false for friend function get global gosub goto if imp implements in input integer is len let lib
    like line lock long longlong longptr loop lset me mid mod module new next not nothing null object on open
    option optional or output paramarray preserve private property public put raiseevent random randomize read
    redim reset resume return rset seek select set single static step stop string sub then to true type typeof
    unlock until variant version wend while with withevents write xor ptrsafe shared name print
""".split())
VBA字句 = re.compile(r'''"(?:[^"]|"")*(?:"|$)|\[[^\]]*\]|'.*|[^\W\d]\w*|[0-9]+|[:.]''', re.UNICODE)


def VBAを色分け(行):
    文の先頭 = True
    前の字句 = ""
    for 一致 in VBA字句.finditer(行):
        字句 = 一致[0]
        語 = 字句.lower()
        if 字句.startswith("'") or (語 == "rem" and 文の先頭):
            yield 一致.start(), len(行), "comment"
            break
        if 語 in VBA予約語 and 前の字句 != ".":
            yield *一致.span(), "keyword"
        if 字句 == ":":
            文の先頭 = True
        elif not (文の先頭 and not 前の字句 and 字句.isdecimal()):
            文の先頭 = False
        前の字句 = 字句


# Microsoft Learn のTransact-SQL予約語とデータ型。GOはクエリエディターのバッチ区切り。
SQL予約語 = frozenset("""
    add all alter and any as asc authorization backup begin between break browse bulk by cascade case check
    checkpoint close clustered coalesce collate column commit compute constraint contains containstable continue
    convert create cross current current_date current_time current_timestamp current_user cursor database dbcc
    deallocate declare default delete deny desc disk distinct distributed double drop dump else end errlvl
    escape except exec execute exists exit external fetch file fillfactor for foreign freetext freetexttable
    from full function go goto grant group having holdlock identity identity_insert identitycol if in index inner
    insert intersect into is join key kill left like lineno load merge national nocheck nonclustered not null
    nullif of off offsets on open opendatasource openquery openrowset openxml option or order outer over
    percent pivot plan precision primary print proc procedure public raiserror read readtext reconfigure references
    replication restore restrict return revert revoke right rollback rowcount rowguidcol rule save schema
    securityaudit select session_user set setuser shutdown some statistics system_user table tablesample textsize
    then throw to top tran transaction trigger truncate try_convert union unique unpivot update updatetext use
    user values varying view waitfor when where while with writetext
    bigint binary bit char date datetime datetime2 datetimeoffset decimal geography geometry hierarchyid image int
    money nchar ntext numeric nvarchar real rowversion smallint smalldatetime smallmoney sql_variant text time
    timestamp tinyint uniqueidentifier varbinary varchar xml
""".split())
SQL関数 = frozenset("""
    abs acos app_name ascii asin atan avg cast ceiling charindex choose concat concat_ws count count_big
    current_timestamp datalength dateadd datediff datediff_big datefromparts datename datepart day db_id db_name
    dense_rank eomonth error_line error_message error_number error_procedure error_severity error_state exp floor
    format getdate getutcdate host_name iif isdate isjson isnull isnumeric json_array json_modify json_object
    json_query json_value lag lead left len log log10 lower ltrim max min month newid newsequentialid ntile
    object_id object_name parsename patindex power quotename rand rank replace replicate reverse right round
    row_number rtrim scope_identity schema_id schema_name sign soundex space sqrt str string_agg stuff substring
    sum sysdatetime sysdatetimeoffset sysutcdatetime trim try_cast try_parse unicode upper year
""".split())
SQLシステム = frozenset("""
    sys information_schema columns objects databases indexes schemas sysobjects syscolumns sysdatabases
    openjson string_split generate_series
""".split())
SQL字句 = re.compile(r"--|/\*|[nN]'|['\"\[]|@@?[A-Za-z_]\w*|#[A-Za-z_]\w*|[^\W\d]\w*|[<>=!+*/%&|^~-]")
SQLコメント境界 = re.compile(r"/\*|\*/")
SQL関数開始 = re.compile(r"\s*\(")
SQL終端 = ("", "'", '"', "]")


def SQLを色分け(行, 状態):
    範囲 = []
    位置 = 0
    while 位置 < len(行):
        if 状態 >= 4:
            開始 = 位置
            for 一致 in SQLコメント境界.finditer(行, 位置):
                状態 += 1 if 一致[0] == "/*" else -1
                if 状態 == 3:
                    状態 = 0
                    位置 = 一致.end()
                    break
            else:
                位置 = len(行)
            範囲.append((開始, 位置, "comment"))
            continue
        if 状態:
            開始 = 位置
            終端 = SQL終端[状態]
            while True:
                点 = 行.find(終端, 位置)
                if 点 < 0:
                    位置 = len(行)
                    break
                位置 = 点 + 1
                if not 行.startswith(終端, 位置):
                    break
                位置 += 1
            文字列 = 状態 == 1
            if 点 >= 0:
                状態 = 0
            if 文字列:
                範囲.append((開始, 位置, "string"))
            continue
        一致 = SQL字句.search(行, 位置)
        if 一致 is None:
            break
        左, 位置 = 一致.span()
        字句 = 一致[0]
        語 = 字句.lower()
        if 字句 == "--":
            範囲.append((左, len(行), "comment"))
            break
        if 字句 == "/*":
            状態 = 4
            範囲.append((左, 位置, "comment"))
        elif 字句[-1] in {"'", '"', "["}:
            状態 = {"'": 1, '"': 2, "[": 3}[字句[-1]]
            if 状態 == 1:
                範囲.append((左, 位置, "string"))
        elif 語 in SQLシステム:
            範囲.append((左, 位置, "system"))
        elif 語.startswith(("sp_", "xp_")):
            範囲.append((左, 位置, "procedure"))
        elif 字句.startswith("@@") or (語 in SQL関数 and SQL関数開始.match(行, 位置)):
            範囲.append((左, 位置, "function"))
        elif 語 in SQL予約語:
            範囲.append((左, 位置, "keyword"))
        elif 字句[0] in "<>=!+*/%&|^~-":
            範囲.append((左, 位置, "operator"))
    return 範囲, 状態


JSON字句 = re.compile(r'"(?:\\.|[^"\\])*"(?:\s*(:))?|\b(?:true|false|null)\b|-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?')


def JSONを色分け(行):
    for 一致 in JSON字句.finditer(行):
        左, 右 = 一致.span()
        if 一致[1]:
            yield 左, 一致[0].rfind('"') + 左 + 1, "key"
        else:
            yield 左, 右, "string" if 一致[0].startswith('"') else "keyword"


@cache
def 字句解析器(言語):
    return get_lexer_by_name(追加言語[言語][0])


トークン色 = (
    (Comment, "comment"), (Keyword.Type, "type"), (Keyword, "keyword"),
    (String, "string"), (Number, "number"), (Name.Function, "function"),
    (Name.Class, "type"), (Name.Namespace, "type"), (Name.Tag, "tag"),
    (Name.Attribute, "attribute"), (Name.Variable, "variable"), (Name.Builtin, "type"),
    (Operator, "operator"),
)


def コードを色分け(言語, 行一覧):
    """連続する行をまとめて解析し、複数行の文字列やコメントの状態を維持する。"""
    開始一覧 = [0]
    for 行 in 行一覧:
        開始一覧.append(開始一覧[-1] + len(行) + 1)
    結果 = [[] for _ in 行一覧]
    for 開始, トークン, 文字列 in 字句解析器(言語).get_tokens_unprocessed("\n".join(行一覧)):
        色 = next((色 for 種類, 色 in トークン色 if トークン in 種類), None)
        if 色 is None or not 文字列.strip():
            continue
        番号 = bisect_right(開始一覧, 開始) - 1
        終了 = 開始 + len(文字列)
        while 番号 < len(行一覧) and 開始一覧[番号] < 終了:
            基準 = 開始一覧[番号]
            左, 右 = max(0, 開始 - 基準), min(len(行一覧[番号]), 終了 - 基準)
            if 左 < 右:
                結果[番号].append((左, 右, "vscode-" + 色))
            番号 += 1
    return 結果


def 追加言語の差分を色分け(行一覧, 言語, 側):
    結果 = [[] for _ in 行一覧]
    側一覧 = ("old", "new") if 側 == "diff" else (側,)
    for 列 in 側一覧:
        除外 = "追加" if 列 == "old" else "削除"
        対象 = [(番号, 行[3]) for 番号, 行 in enumerate(行一覧) if 行[0] not in (除外, "空き", "項目")]
        範囲 = コードを色分け(言語, [本文 for _, 本文 in 対象])
        for (番号, _), 色 in zip(対象, 範囲, strict=True):
            結果[番号] = 色
    return 結果


def SQL差分行を色分け(本文, 種類, 側, 左, 右):
    if 種類 == "項目":
        return (), 0, 0
    if 種類 == "空き":
        return (), 左, 右
    if 種類 == "削除":
        範囲, 左 = SQLを色分け(本文, 左)
    else:
        同じ状態 = 左 == 右
        範囲, 右 = SQLを色分け(本文, 右)
        if 種類 != "追加":
            旧範囲, 左 = (範囲, 右) if 同じ状態 else SQLを色分け(本文, 左)
            if 側 == "old":
                範囲 = 旧範囲
    return 範囲, 左, 右


def SQL差分の構文(行一覧, 側):
    左 = 右 = 0
    for 種類, _, _, 本文 in 行一覧:
        範囲, 左, 右 = SQL差分行を色分け(本文, 種類, 側, 左, 右)
        yield 範囲
