# ── 4. PowerShell：起動待ちアニメーション ─────────────────────────
# この部分はCMDの末尾に収録され、Windows PowerShell 5.1で実行する。
# 描画処理は移植・変更済み。変更内容と利用条件は同梱のVBA2SRC_START.NOTICE.txtを参照。
# Preview指定時は描画だけを確認し、通常起動時はEXEの画面表示を待つ。
param([switch]$Preview)
# 通常起動・プレビューとも、端末の文字描画を使わず同じウィンドウで再生する。

# ── 4-1. 終了処理に使う状態と、起動完了を受け取るイベント ───────────
$ErrorActionPreference = 'Stop'
$ready = $null
$launch = $null
$previewFailed = $false
try {
    $eventName = 'Local\VBA2SRC-Ready-' + [Guid]::NewGuid().ToString('N')
    $ready = [Threading.EventWaitHandle]::new($false, [Threading.EventResetMode]::ManualReset, $eventName)
    # 計算量の多い描画とEXEの非同期起動を、以下のC#コードで処理する。
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    Add-Type -ReferencedAssemblies System.Windows.Forms, System.Drawing -TypeDefinition @'
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Windows.Forms;
using System.Threading;

public static class VBA2SRCIntro
{
    // スレッド単位のDPI設定だけを一時変更し、呼出元の設定は復元する。
    [DllImport("user32.dll")] static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr window);
    [StructLayout(LayoutKind.Sequential)] struct NativeRect { public int Left, Top, Right, Bottom; }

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

    // 背景だけを320×144画素で計算する。文字とロゴは表示解像度で別途描く。
    const int OceanWidth = 320, OceanHeight = 144;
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
        byte[] pixels = new byte[OceanWidth * OceanHeight * 3];
        FillOcean(pixels, seconds);
        return pixels;
    }
    static void FillOcean(byte[] pixels, double seconds)
    {
        float t = (float)seconds;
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
    }

    // ── 9. ピクセル描画：文字セル・ANSI・端末フォントを使わない ─────
    public sealed class Renderer : IDisposable
    {
        readonly byte[] pixels = new byte[OceanWidth * OceanHeight * 3];
        readonly byte[] bitmapPixels = new byte[OceanWidth * OceanHeight * 4];
        readonly Bitmap ocean = new Bitmap(OceanWidth, OceanHeight, PixelFormat.Format32bppPArgb);
        readonly Font titleFont = new Font("Segoe UI", 34, FontStyle.Bold, GraphicsUnit.Pixel);
        readonly Font messageFont = new Font("Yu Gothic UI", 17, FontStyle.Regular, GraphicsUnit.Pixel);
        readonly Font hintFont = new Font("Segoe UI", 13, FontStyle.Regular, GraphicsUnit.Pixel);
        readonly SolidBrush titleBrush = new SolidBrush(Color.FromArgb(234, 176, 109));
        readonly SolidBrush textBrush = new SolidBrush(Color.FromArgb(250, 239, 211));
        readonly SolidBrush hintBrush = new SolidBrush(Color.FromArgb(150, 187, 190));
        readonly StringFormat textFormat = new StringFormat(StringFormat.GenericTypographic);

        public void Draw(Graphics graphics, Size size, double seconds)
        {
            if (size.Width <= 0 || size.Height <= 0) return;
            FillOcean(pixels, seconds);
            for (int p = 0, q = 0; p < pixels.Length; p += 3, q += 4)
            {
                bitmapPixels[q] = pixels[p + 2]; bitmapPixels[q + 1] = pixels[p + 1];
                bitmapPixels[q + 2] = pixels[p]; bitmapPixels[q + 3] = 255;
            }
            BitmapData data = ocean.LockBits(new Rectangle(0, 0, OceanWidth, OceanHeight),
                ImageLockMode.WriteOnly, PixelFormat.Format32bppPArgb);
            try
            {
                for (int row = 0; row < OceanHeight; row++)
                    Marshal.Copy(bitmapPixels, row * OceanWidth * 4,
                        IntPtr.Add(data.Scan0, row * data.Stride), OceanWidth * 4);
            }
            finally { ocean.UnlockBits(data); }

            GraphicsState state = graphics.Save();
            try
            {
                graphics.Clear(Color.FromArgb(3, 10, 24));
                // 任意の表示サイズでも縦横比を保ち、文字やロゴを引き伸ばさない。
                float scale = Math.Min(size.Width / 800f, size.Height / 480f);
                graphics.TranslateTransform((size.Width - 800 * scale) / 2, (size.Height - 480 * scale) / 2);
                graphics.ScaleTransform(scale, scale);
                graphics.InterpolationMode = InterpolationMode.HighQualityBilinear;
                graphics.PixelOffsetMode = PixelOffsetMode.HighQuality;
                using (ImageAttributes edges = new ImageAttributes())
                {
                    edges.SetWrapMode(WrapMode.TileFlipXY);
                    graphics.DrawImage(ocean, new Rectangle(0, 0, 800, 480), 0, 0,
                        OceanWidth, OceanHeight, GraphicsUnit.Pixel, edges);
                }
                float fade = Clamp(((float)seconds - .72f) / 2f);
                fade = fade * fade * (3f - 2f * fade);
                using (SolidBrush logoBrush = new SolidBrush(Color.FromArgb((int)(255 * fade), 247, 238, 211)))
                {
                    // 方眼は端末文字ではなく矩形。フォントの代替字形や全角幅に影響されない。
                    const int cell = 10, left = 510, top = 150;
                    for (int row = 0; row < Logo.Length; row++)
                        for (int col = 0; col < Logo[row].Length; col++)
                            if (Logo[row][col] == '#')
                                graphics.FillRectangle(logoBrush, left + col * cell, top + row * cell, cell, cell);
                }
                graphics.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
                graphics.DrawString("VBA2SRC", titleFont, titleBrush, 50, 190, textFormat);
                graphics.DrawString("VBA2SRCを起動しています", messageFont, textBrush, 52, 247, textFormat);
                graphics.DrawString("Esc: skip", hintFont, hintBrush, 22, 447, textFormat);
            }
            finally { graphics.Restore(state); }
        }
        public void Dispose()
        {
            ocean.Dispose(); titleFont.Dispose(); messageFont.Dispose(); hintFont.Dispose();
            titleBrush.Dispose(); textBrush.Dispose(); hintBrush.Dispose(); textFormat.Dispose();
        }
    }

    // ── 10. 完成フレームをまとめて表示する独立したウィンドウ ─────────
    public sealed class AnimationWindow : Form
    {
        readonly Renderer renderer = new Renderer();
        readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
        readonly Stopwatch clock = new Stopwatch();
        readonly Launch launch;
        readonly EventWaitHandle ready;
        int requestedFrame = -1;
        public AnimationWindow(Launch launch, EventWaitHandle ready, bool preview)
        {
            this.launch = launch; this.ready = ready;
            Text = preview ? "VBA2SRC | Animation Preview" : "VBA2SRC | 起動中";
            AutoScaleMode = AutoScaleMode.None;
            ClientSize = new Size(800, 480);
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false; MinimizeBox = false;
            StartPosition = FormStartPosition.Manual;
            BackColor = Color.FromArgb(3, 10, 24);
            SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint
                | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
            DoubleBuffered = true;
            Rectangle screen = Screen.FromPoint(Cursor.Position).WorkingArea;
            Location = new Point(screen.Left + (screen.Width - Width) / 2, screen.Top + (screen.Height - Height) / 2);
            float dpi = GetDpiForWindow(Handle) / 96f;
            if (dpi <= 0) dpi = 1;
            float scale = Math.Min(dpi, Math.Min((screen.Width - 40) / 800f, (screen.Height - 80) / 480f));
            ClientSize = new Size(Math.Max(1, (int)(800 * scale)), Math.Max(1, (int)(480 * scale)));
            Location = new Point(screen.Left + (screen.Width - Width) / 2, screen.Top + (screen.Height - Height) / 2);
            // 30fps目標。処理が遅い場合は古いフレームを蓄積せず現在時刻の絵を描く。
            // 33ms指定は標準タイマーの刻みにより約21fpsへ落ちるため、
            // 短い間隔で現在時刻を確認し、必要な30fps分だけ描画を要求する。
            timer.Interval = 15;
            timer.Tick += delegate {
                if (ready.WaitOne(0) || !launch.Waiting) { Close(); return; }
                int frame = (int)(clock.Elapsed.TotalSeconds * 30);
                if (frame != requestedFrame) { requestedFrame = frame; Invalidate(); }
            };
        }
        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            if (ready.WaitOne(0) || !launch.Waiting) { Close(); return; }
            clock.Start(); timer.Start();
        }
        protected override void OnPaintBackground(PaintEventArgs e) { }
        protected override void OnPaint(PaintEventArgs e)
        {
            // 背景消去と文字の個別更新をせず、バックバッファ内で合成を完了する。
            renderer.Draw(e.Graphics, ClientSize, clock.Elapsed.TotalSeconds);
        }
        protected override bool ProcessCmdKey(ref Message message, Keys keyData)
        {
            if (keyData == Keys.Escape) { Close(); return true; }
            return base.ProcessCmdKey(ref message, keyData);
        }
        protected override void WndProc(ref Message message)
        {
            if (message.Msg == 0x02E0) // WM_DPICHANGED
            {
                NativeRect bounds = (NativeRect)Marshal.PtrToStructure(message.LParam, typeof(NativeRect));
                Bounds = Rectangle.FromLTRB(bounds.Left, bounds.Top, bounds.Right, bounds.Bottom);
                Invalidate(); message.Result = IntPtr.Zero; return;
            }
            base.WndProc(ref message);
        }
        protected override void Dispose(bool disposing)
        {
            if (disposing) { timer.Dispose(); renderer.Dispose(); }
            base.Dispose(disposing);
        }
    }

    // ── 11. 再生：端末の種類・文字コード・リダイレクトに依存しない ─────
    public static void Play(Launch launch, EventWaitHandle ready, bool preview)
    {
        if (ready.WaitOne(0) || !launch.Waiting) return;
        IntPtr previousDpi = SetThreadDpiAwarenessContext(new IntPtr(-4));
        try
        {
            Application.EnableVisualStyles();
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);
            using (AnimationWindow window = new AnimationWindow(launch, ready, preview))
                Application.Run(window);
        }
        finally
        {
            if (previousDpi != IntPtr.Zero) SetThreadDpiAwarenessContext(previousDpi);
        }
    }
}
'@
    # ── 12. 起動と再生の開始 ─────────────────────────────────────
    $launch = [VBA2SRCIntro+Launch]::new()
    # プレビューではEXEを起動せず、Escが押されるまで再生する。
    if (-not $Preview) { $launch.Start($env:VBA2SRC_TARGET, $eventName) }
    [VBA2SRCIntro]::Play($launch, $ready, [bool]$Preview)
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
