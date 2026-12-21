# ── 4. PowerShell：起動待ちアニメーション ─────────────────────────
# この部分はCMDの末尾に収録され、Windows PowerShell 5.1で実行する。
# 描画処理は移植・変更済み。変更内容と利用条件は同梱のVBA2SRC_START.NOTICE.txtを参照。
# Preview指定時は描画だけを確認し、通常起動時はEXEの画面表示を待つ。
param([switch]$Preview)
# プレビューも通常起動と同じ端末判定を使用する。強制描画は明示指定だけにする。

# ── 4-1. 終了処理に使う状態と、起動完了を受け取るイベント ───────────
$ErrorActionPreference = 'Stop'
$ready = $null
$launch = $null
$previewFailed = $false
try {
    $eventName = 'Local\VBA2SRC-Ready-' + [Guid]::NewGuid().ToString('N')
    $ready = [Threading.EventWaitHandle]::new($false, [Threading.EventResetMode]::ManualReset, $eventName)
    # 計算量の多い描画とEXEの非同期起動を、以下のC#コードで処理する。
    Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

public static class VBA2SRCIntro
{
    // ── 5. 端末制御：カーソル・色・ウィンドウサイズの操作 ────────────
    const string Esc = "\x1b[";
    [DllImport("kernel32.dll")] static extern IntPtr GetStdHandle(int id);
    [DllImport("kernel32.dll")] static extern bool GetConsoleMode(IntPtr handle, out uint mode);
    [DllImport("kernel32.dll")] static extern bool SetConsoleMode(IntPtr handle, uint mode);

    // ── 6. 本体の起動：描画を止めずにEXEを立ち上げる ───────────────
    public sealed class Launch : IDisposable
    {
        Process process;
        Thread worker;
        volatile bool finished;

        public void Start(string target, string eventName)
        {
            worker = new Thread(delegate() {
                try
                {
                    var start = new ProcessStartInfo(target);
                    start.UseShellExecute = false;
                    if (Environment.GetEnvironmentVariable("VBA2SRC_LAUNCH_ARGUMENT") == "--after-update")
                        start.Arguments = "--after-update";
                    start.EnvironmentVariables["VBA2SRC_READY_EVENT"] = eventName;
                    process = Process.Start(start);
                }
                catch { }
                finally { finished = true; }
            });
            // セキュリティ検査や共有フォルダの応答で起動要求自体が待たされるため、
            // 描画用とは別のスレッドで開始する。完了通知までは再生を続ける。
            worker.Start();
        }

        // 起動要求が終わる前、または本体が実行中なら、描画側は待機を続けられる。
        public bool Waiting { get { return !finished || (process != null && !process.HasExited); } }
        public bool Started { get { return finished && process != null; } }
        public void WaitForStart() { if (worker != null) worker.Join(); }
        public void Dispose()
        {
            WaitForStart();
            if (process != null) process.Dispose();
        }
    }

    // ── 7. 描画素材：簡略化した書類ロゴと色の計算 ──────────────────
    // #をロゴの塗り部分として扱い、周囲の四角いタイルは描かない。
    static readonly string[] Logo = {
        "  #######       ",
        "  ########      ",
        "  ###### ##     ",
        "  ###### ###    ",
        "  ###### ####   ",
        "  ######        ",
        "  ############  ",
        "  ############  ",
        "  #### ## ####  ",
        "  ###  ##  ###  ",
        "  ##  ####  ##  ",
        "  ###  ##  ###  ",
        "  #### ## ####  ",
        "  ############  ",
        "  ############  ",
        "  ############  ",
        "  ############  ",
        "   ##########   "
    };

    // 背景は320×144画素で計算し、表示時に端末の文字セルへ縮小する。
    const int OceanWidth = 320, OceanHeight = 144;
    static readonly char[] Quadrants = {
        ' ', '\u2598', '\u259d', '\u2580', '\u2596', '\u258c', '\u259e', '\u259b',
        '\u2597', '\u259a', '\u2590', '\u259c', '\u2584', '\u2599', '\u259f', '\u2588'
    };
    static float Sin(float x) { return (float)Math.Sin(x); }
    static float Cos(float x) { return (float)Math.Cos(x); }
    static float Exp(float x) { return (float)Math.Exp(x); }
    static float Clamp(float x) { return Math.Max(0f, Math.Min(1f, x)); }
    // 色成分は0～255に収め、明るい部分がオーバーフローで暗転するのを防ぐ。
    static byte Channel(float x) { return (byte)Math.Max(0f, Math.Min(255f, x)); }
    static float Random(ref uint seed)
    {
        // 同じ初期値から粒子を配置し、時刻を進めても位置関係が飛ばないようにする。
        seed = unchecked(seed * 1664525u + 1013904223u);
        return (float)seed / (float)uint.MaxValue;
    }
    // 粒子の中心ほど濃く、輪郭ほど薄くなる円形の光を重ねる。
    static void Glow(byte[] pixels, float x, float y, float radius, float alpha)
    {
        for (int row = (int)Math.Floor(y - radius); row <= (int)(y + radius); row++)
            for (int col = (int)Math.Floor(x - radius); col <= (int)(x + radius); col++)
            {
                float dx = col - x, dy = row - y;
                float d = (dx * dx + dy * dy) / (radius * radius);
                if (d >= 1 || col < 0 || row < 0 || col >= OceanWidth || row >= OceanHeight) continue;
                float opacity = alpha * ((1 - d) * (1 - d));
                int p = (row * OceanWidth + col) * 3;
                pixels[p] = Channel(pixels[p] + (156 - pixels[p]) * opacity);
                pixels[p + 1] = Channel(pixels[p + 1] + (207 - pixels[p + 1]) * opacity);
                pixels[p + 2] = Channel(pixels[p + 2] + (203 - pixels[p + 2]) * opacity);
            }
    }

    // ── 8. 背景：水面の波、差し込む光、漂う粒子 ────────────────────
    public static byte[] Ocean(double seconds)
    {
        float t = (float)seconds;
        byte[] pixels = new byte[OceanWidth * OceanHeight * 3];
        // 深さによる減衰と複数の波を組み合わせ、各画素の明るさを決める。
        for (int row = 0; row < OceanHeight; row++)
        {
            float y = row, ambient = Exp(-y / 81f);
            for (int col = 0; col < OceanWidth; col++)
            {
                float x = col, u = (x - 188f) / (73f + 1.14f * y);
                float beam = Math.Max(Cos(21f * u + .47f * t + Sin(8f * u - t * .3f)), 0f);
                beam = (beam * beam) * (beam * beam) * beam;
                float wave = Sin(x * .09f + y * .68f + t * .77f
                           + 1.4f * Sin(x * .046f - y * .2f - t * .35f));
                float glow = Exp(-u * u * .9f);
                float light = ambient * (.44f + .56f * glow + beam * .44f
                            + Math.Max(wave, 0f) * Exp(-y / 12f));
                int p = (row * OceanWidth + col) * 3;
                pixels[p] = Channel(3f + 44f * light);
                pixels[p + 1] = Channel(13f + 113f * light);
                pixels[p + 2] = Channel(26f + 93f * light + ambient * 13f);
            }
        }
        // 奥行きごとに速さ・半径・濃さを変えた138個の粒子を流す。
        uint seed = 61317;
        for (int i = 0; i < 138; i++)
        {
            float depth = Random(ref seed);
            float x = (Random(ref seed) * 320f + t * (1f + depth * 5f)) % 320f;
            float y = (Random(ref seed) * 144f + t * depth * 2f) % 144f;
            Glow(pixels, x, y, .7f + depth, .18f + .5f * depth);
        }
        // 左側を暗くして起動案内を読みやすくする。570成分は190画素分。
        for (int row = 0; row < OceanHeight; row++)
            for (int i = 0; i < 570; i++)
            {
                int p = row * OceanWidth * 3 + i;
                pixels[p] = Channel(pixels[p] * (.2f + .8f * Clamp((i - 240f) / 330f)));
            }
        return pixels;
    }

    // ── 9. 文字への変換：1文字を2×2領域として表現する ──────────────
    // 対応する背景画素の平均色を使い、小さい表示でも明るさを保つ。
    static int Average(byte[] pixels, int x, int y, int width, int height)
    {
        int x0 = x * OceanWidth / width, y0 = y * OceanHeight / height;
        int x1 = Math.Max((x + 1) * OceanWidth / width, x0 + 1);
        int y1 = Math.Max((y + 1) * OceanHeight / height, y0 + 1);
        int count = (x1 - x0) * (y1 - y0), r = 0, g = 0, b = 0;
        for (int row = y0; row < y1; row++)
            for (int col = x0; col < x1; col++)
            {
                int p = (row * OceanWidth + col) * 3;
                r += pixels[p]; g += pixels[p + 1]; b += pixels[p + 2];
            }
        return (((r + count / 2) / count) << 16)
             | (((g + count / 2) / count) << 8) | ((b + count / 2) / count);
    }
    struct Cell
    {
        public int Mask, Ink, Paper;
        public bool Same(Cell other) { return Mask == other.Mask && Ink == other.Ink && Paper == other.Paper; }
    }
    static int Lightness(int color) { return 2 * (color >> 16) + 5 * ((color >> 8) & 255) + (color & 255); }
    static Cell Quadrant(int[] colors)
    {
        // 4色を前景色・背景色の2色に分け、色の誤差が最小になる文字を選ぶ。
        Cell cell = new Cell { Mask = 0, Ink = 0x030a18, Paper = colors[0] };
        if (colors[0] == colors[1] && colors[0] == colors[2] && colors[0] == colors[3]) return cell;
        int best = int.MaxValue;
        for (int mask = 1; mask < 8; mask++)
        {
            int n = 0, r = 0, g = 0, b = 0, pr = 0, pg = 0, pb = 0;
            for (int i = 0; i < 4; i++)
                if (((mask >> i) & 1) != 0)
                { n++; r += colors[i] >> 16; g += (colors[i] >> 8) & 255; b += colors[i] & 255; }
                else { pr += colors[i] >> 16; pg += (colors[i] >> 8) & 255; pb += colors[i] & 255; }
            int m = 4 - n;
            int ink = (((r + n / 2) / n) << 16) | (((g + n / 2) / n) << 8) | ((b + n / 2) / n);
            int paper = (((pr + m / 2) / m) << 16) | (((pg + m / 2) / m) << 8) | ((pb + m / 2) / m);
            int error = 0;
            for (int i = 0; i < 4; i++)
            {
                int color = ((mask >> i) & 1) != 0 ? ink : paper;
                int dr = (color >> 16) - (colors[i] >> 16);
                int dg = ((color >> 8) & 255) - ((colors[i] >> 8) & 255);
                int db = (color & 255) - (colors[i] & 255);
                error += 2 * dr * dr + 3 * dg * dg + db * db;
            }
            if (error < best) { best = error; cell = new Cell { Mask = mask, Ink = ink, Paper = paper }; }
        }
        if ((cell.Mask & 4) != 0 && Lightness(cell.Ink) > Lightness(cell.Paper))
        {
            cell.Mask ^= 15;
            int swap = cell.Ink; cell.Ink = cell.Paper; cell.Paper = swap;
        }
        return cell;
    }
    static void Ink(StringBuilder b, int color, bool background)
    {
        b.Append(Esc).Append(background ? "48;2;" : "38;2;")
         .Append((color >> 16) & 255).Append(';').Append((color >> 8) & 255)
         .Append(';').Append(color & 255).Append('m');
    }

    // ── 10. 画面の合成：配置・固定文字・差分更新 ───────────────────
    public sealed class Renderer
    {
        readonly int width, height, left, top, labelX, labelY;
        readonly int logoLeft, logoTop, logoWidth, logoHeight;
        Cell[] previous;
        public Renderer(int columns, int rows)
        {
            // 端末の文字幅:高さを1:2とし、背景全体の縦横比5:3を維持する。
            width = Math.Min(columns, (int)Math.Round(rows / .3, MidpointRounding.AwayFromZero));
            height = Math.Min(rows, Math.Max(1, (int)Math.Round(width * .3, MidpointRounding.AwayFromZero)));
            left = (columns - width) / 2; top = (rows - height) / 2;
            labelX = left + width / 16; labelY = top + (height - 3) / 2;
            // 小さいロゴを背景右側の中心（元画像の236,72）に置く。
            logoHeight = Math.Max(9, (int)Math.Round(height * 2 * .346));
            logoWidth = (int)Math.Round(logoHeight * (16.0 / 18) * 2);
            logoLeft = (int)Math.Round(width * 2 * .7375) - logoWidth / 2;
            logoTop = height - logoHeight / 2;
        }
        bool LabelCell(int x, int y)
        {
            // 左下の操作案内と中央左の起動案内は、背景の更新から除外する。
            return (y == top + height - 1 && x >= left && x < left + 9)
                || (x >= labelX && ((y == labelY && x < labelX + 7)
                || (y == labelY + 2 && x < labelX + 23)));
        }
        int PaintLogo(int color, int x, int y, float opacity)
        {
            x -= logoLeft; y -= logoTop;
            if (x < 0 || y < 0 || x >= logoWidth || y >= logoHeight
                || Logo[y * Logo.Length / logoHeight][x * Logo[0].Length / logoWidth] != '#') return color;
            int r = color >> 16, g = (color >> 8) & 255, b = color & 255;
            return (Channel(r + (247 - r) * opacity) << 16)
                 | (Channel(g + (238 - g) * opacity) << 8) | Channel(b + (211 - b) * opacity);
        }
        // 固定文字は最初のフレームだけ描く。サイズ変更時は新しい配置で描き直す。
        void Labels(StringBuilder b)
        {
            b.Append(Esc).Append(labelY + 1).Append(';').Append(labelX + 1).Append('H')
             .Append(Esc).Append("0;1;38;2;234;176;109;48;2;3;10;24mVBA2SRC")
             .Append(Esc).Append(labelY + 3).Append(';').Append(labelX + 1).Append('H')
             .Append(Esc).Append("38;2;250;239;211mVBA2SRC\u3092\u8d77\u52d5\u3057\u3066\u3044\u307e\u3059")
             .Append(Esc).Append(top + height).Append(';').Append(left + 1).Append('H')
             .Append(Esc).Append("0;38;2;116;159;163;48;2;3;10;24mEsc: skip").Append(Esc).Append("0m");
        }
        public string Draw(double seconds)
        {
            byte[] pixels = Ocean(seconds);
            Cell[] current = new Cell[width * height];
            int[] colors = new int[4];
            float fade = Clamp(((float)seconds - .72f) / 2f);
            fade = fade * fade * (3f - 2f * fade);
            StringBuilder b = new StringBuilder(width * height * 32);
            int foreground = -1, background = -1;
            for (int row = 0; row < height; row++)
            {
                bool positioned = false;
                for (int col = 0; col < width; col++)
                {
                    if (LabelCell(left + col, top + row)) { positioned = false; continue; }
                    for (int i = 0; i < 4; i++)
                    {
                        int x = col * 2 + (i & 1), y = row * 2 + (i >> 1);
                        colors[i] = PaintLogo(Average(pixels, x, y, width * 2, height * 2), x, y, fade);
                    }
                    int p = row * width + col;
                    Cell cell = current[p] = Quadrant(colors);
                    // 前回と同じセルは送信せず、描画量とちらつきを抑える。
                    if (previous != null && previous[p].Same(cell)) { positioned = false; continue; }
                    if (!positioned) b.Append(Esc).Append(top + row + 1).Append(';').Append(left + col + 1).Append('H');
                    if (cell.Mask != 0 && foreground != cell.Ink) { Ink(b, cell.Ink, false); foreground = cell.Ink; }
                    if (background != cell.Paper) { Ink(b, cell.Paper, true); background = cell.Paper; }
                    b.Append(Quadrants[cell.Mask]);
                    positioned = true;
                }
            }
            if (previous == null) Labels(b);
            previous = current;
            return b.ToString();
        }
    }
    public static string Frame(int width, int rows, double seconds) { return new Renderer(width, rows).Draw(seconds); }

    public static bool UseFullAnimation(string requested, string terminalSession)
    {
        return requested == "full" || (requested != "simple" && !String.IsNullOrEmpty(terminalSession));
    }


    // ── 11. 再生制御：サイズ調整 → 描画 → 端末の復元 ──────────────
    public static void Play(Launch launch, EventWaitHandle ready)
    {
        if (ready.WaitOne(0) || !launch.Waiting) return;
        if (Console.IsOutputRedirected || Console.IsInputRedirected) return;
        // 旧Console Hostや端末を判定できない環境では、Unicodeタイルと全画面再描画を避ける。
        // WT_SESSIONがないWindows Terminalもあるため、--animationで明示的に選択できる。
        bool full = UseFullAnimation(Environment.GetEnvironmentVariable("VBA2SRC_INTRO_MODE"),
            Environment.GetEnvironmentVariable("WT_SESSION"));
        if (!full)
        {
            Console.WriteLine("VBA2SRC is starting...  (Esc: skip)");
            while (!ready.WaitOne(100) && launch.Waiting)
                if (Console.KeyAvailable && Console.ReadKey(true).Key == ConsoleKey.Escape) break;
            return;
        }
        // 100列×30行の全体を使い、操作案内も背景内に収める。
        const int fittedColumns = 100, fittedRows = 30;
        int originalColumns = Console.WindowWidth, originalRows = Console.WindowHeight;
        IntPtr output = GetStdHandle(-11);
        uint mode;
        if (!GetConsoleMode(output, out mode) || !SetConsoleMode(output, mode | 4)) return;
        Encoding encoding = Console.OutputEncoding;
        bool cursor = Console.CursorVisible;
        bool alternate = false;
        try
        {
            Console.OutputEncoding = new UTF8Encoding(false);
            // 端末へ実際のウィンドウサイズの変更を要求する。
            Console.Write(Esc + "8;" + fittedRows + ";" + fittedColumns + "t");
            // サイズ反映を最大200ms待つ。本体が起動した場合は直ちに中断する。
            for (int attempt = 0; attempt < 20; attempt++)
            {
                if (Console.WindowWidth == fittedColumns && Console.WindowHeight == fittedRows) break;
                if (ready.WaitOne(10) || !launch.Waiting) return;
            }
            if (ready.WaitOne(0) || !launch.Waiting) return;
            int width = Console.WindowWidth, rows = Console.WindowHeight;
            if (width < 58 || rows < 16) return;
            // 一時画面へ切り替え、元の端末内容とカーソル位置を保護する。
            Console.Write(Esc + "?1049h");
            alternate = true;
            // 折り返しを止め、右下の1文字で画面全体がスクロールするのを防ぐ。
            Console.Write(Esc + "?7l");
            Console.CursorVisible = false;
            Console.Write(Esc + "48;2;3;10;24m" + Esc + "2J");
            Stopwatch clock = Stopwatch.StartNew();
            Renderer renderer = new Renderer(width, rows);
            while (!ready.WaitOne(0) && launch.Waiting)
            {
                if (Console.KeyAvailable && Console.ReadKey(true).Key == ConsoleKey.Escape) break;
                int newWidth = Console.WindowWidth, newRows = Console.WindowHeight;
                if (newWidth < 58 || newRows < 16) break;
                if (newWidth != width || newRows != rows)
                {
                    // 遅れて届いたサイズ変更や、手動リサイズにも配置を合わせる。
                    width = newWidth; rows = newRows;
                    renderer = new Renderer(width, rows);
                    Console.Write(Esc + "48;2;3;10;24m" + Esc + "2J");
                }
                // 対応端末ではフレームの途中を表示しない。未対応端末は未知のCSIを無視する。
                Console.Write(Esc + "?2026h" + renderer.Draw(clock.Elapsed.TotalSeconds) + Esc + "?2026l");
                // 約15fpsで更新する。描画が遅れても時刻から計算して動きを保つ。
                double next = (Math.Floor(clock.Elapsed.TotalSeconds * 15) + 1) / 15;
                int wait = Math.Max(1, (int)Math.Ceiling((next - clock.Elapsed.TotalSeconds) * 1000));
                if (ready.WaitOne(wait)) break;
            }
        }
        finally
        {
            try
            {
                if (alternate)
                    Console.Write(Esc + "?2026l" + Esc + "0m" + Esc + ((mode & 2) != 0 ? "?7h" : "?7l") + Esc + "?1049l");
                Console.CursorVisible = cursor;
                // 元のサイズへ戻す。ただし、再生中に手動で変えたサイズは維持する。
                if (Console.WindowWidth == fittedColumns && Console.WindowHeight == fittedRows
                    && (originalColumns != fittedColumns || originalRows != fittedRows))
                    Console.Write(Esc + "8;" + originalRows + ";" + originalColumns + "t");
            }
            finally
            {
                Console.OutputEncoding = encoding;
                SetConsoleMode(output, mode);
            }
        }
    }
}
'@
    # ── 12. 起動と再生の開始 ─────────────────────────────────────
    $launch = [VBA2SRCIntro+Launch]::new()
    # プレビューではEXEを起動せず、Escが押されるまで再生する。
    if (-not $Preview) { $launch.Start($env:VBA2SRC_TARGET, $eventName) }
    [VBA2SRCIntro]::Play($launch, $ready)
} catch {
    # ── 13. 失敗時の処理と後片付け ────────────────────────────────
    # 描画で失敗しても本体の起動要求は止めない。プレビューだけエラーを表示する。
    if ($Preview) {
        $previewFailed = $true
        [Console]::Error.WriteLine($_.Exception.Message)
    }
} finally {
    # 起動要求が終わってから結果を確認し、スレッドとイベントを解放する。
    if ($null -ne $launch) { $launch.WaitForStart() }
    $started = $null -ne $launch -and $launch.Started
    if ($null -ne $launch) { $launch.Dispose() }
    if ($null -ne $ready) { $ready.Dispose() }
}
# 通常起動では終了コード0なら起動済み。1ならCMD側が演出なしで本体を起動し直す。
if ($Preview) {
    if ($previewFailed) { exit 1 }
    exit 0
}
if (-not $started) { exit 1 }
exit 0
