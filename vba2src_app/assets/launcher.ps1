# Embedded in VBA2SRC_START.cmd. Windows PowerShell 5.1 / .NET Framework.
# A failed or unavailable animation must never prevent the app from starting.
param([switch]$Preview)

$ErrorActionPreference = 'Stop'
$ready = $null
$launch = $null
$previewFailed = $false
try {
    $eventName = 'Local\VBA2SRC-Ready-' + [Guid]::NewGuid().ToString('N')
    $ready = [Threading.EventWaitHandle]::new($false, [Threading.EventResetMode]::ManualReset, $eventName)
    Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

public static class VBA2SRCIntro
{
    const string Esc = "\x1b[";
    [DllImport("kernel32.dll")] static extern IntPtr GetStdHandle(int id);
    [DllImport("kernel32.dll")] static extern bool GetConsoleMode(IntPtr handle, out uint mode);
    [DllImport("kernel32.dll")] static extern bool SetConsoleMode(IntPtr handle, uint mode);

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
                    start.EnvironmentVariables["VBA2SRC_READY_EVENT"] = eventName;
                    process = Process.Start(start);
                }
                catch { }
                finally { finished = true; }
            });
            // CreateProcess itself can wait on antivirus or a slow network share.
            // Keep that wait off the thread which paints the terminal.
            worker.Start();
        }

        public bool Waiting { get { return !finished || (process != null && !process.HasExited); } }
        public bool Started { get { return finished && process != null; } }
        public void WaitForStart() { if (worker != null) worker.Join(); }
        public void Dispose()
        {
            WaitForStart();
            if (process != null) process.Dispose();
        }
    }

    // The application's folded document and code brackets, without the square tile.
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

    static double Clamp(double n) { return Math.Max(0, Math.Min(1, n)); }
    static int Color(double r, double g, double b)
    {
        return ((int)(Clamp(r / 255) * 255) << 16)
             | ((int)(Clamp(g / 255) * 255) << 8) | (int)(Clamp(b / 255) * 255);
    }
    static int Blend(int a, int b, double mix)
    {
        return Color(((a >> 16) & 255) * (1 - mix) + ((b >> 16) & 255) * mix,
                     ((a >> 8) & 255) * (1 - mix) + ((b >> 8) & 255) * mix,
                     (a & 255) * (1 - mix) + (b & 255) * mix);
    }
    static void Ink(StringBuilder b, int color, bool background)
    {
        b.Append(Esc).Append(background ? "48;2;" : "38;2;")
         .Append((color >> 16) & 255).Append(';').Append((color >> 8) & 255)
         .Append(';').Append(color & 255).Append('m');
    }

    public static string Frame(int width, int rows, double seconds)
    {
        int height = rows * 2;
        int[] pixels = new int[width * height];
        for (int y = 0; y < height; y++)
        {
            double depth = y / (double)height;
            for (int x = 0; x < width; x++)
            {
                double across = x / (double)width;
                double angle = (across - .69) / (.28 + depth);
                double rays = Math.Pow(.5 + .5 * Math.Sin(angle * 31 + seconds * .3), 18);
                double glow = Math.Exp(-Math.Pow((across - .72) * 2.3, 2));
                double ripple = Math.Pow(.5 + .5 * Math.Sin(x * .57 + seconds * 1.3
                                                + Math.Sin(x * .23 - seconds) * 2), 6);
                double light = glow * ((.18 + rays * .21) * (1 - depth * .68)
                             + ripple * .7 * Math.Exp(-depth * 42));
                pixels[y * width + x] = Color(3 + light * 65, 12 + light * 195, 19 + light * 184);
            }
        }
        // Deterministic drifting motes: no random flicker between frames.
        for (int i = 0; i < 62; i++)
        {
            int x = (i * 37 + 11) % width;
            int y = (int)((i * 19 + seconds * (1.2 + i % 4 * .45)) % height);
            int p = y * width + x;
            pixels[p] = Blend(pixels[p], 0x83b6b0, .10 + (i % 5) * .035);
        }
        int left = (int)(width * .73) - Logo[0].Length / 2;
        int top = height / 2 - Logo.Length / 2;
        double reveal = Clamp((seconds - .12) / .85);
        reveal = reveal * reveal * (3 - 2 * reveal);
        for (int y = 0; y < Logo.Length; y++)
            for (int x = 0; x < Logo[y].Length; x++)
                if (Logo[y][x] == '#' && left + x >= 0 && left + x < width && top + y >= 0 && top + y < height)
                {
                    int p = (top + y) * width + left + x;
                    double sheen = .90 + .10 * Math.Sin(y * .19 - seconds * 1.8);
                    pixels[p] = Blend(pixels[p], Color(241 * sheen, 239 * sheen, 209 * sheen), reveal);
                }

        StringBuilder b = new StringBuilder(width * rows * 44);
        for (int row = 0; row < rows; row++)
        {
            b.Append(Esc).Append(row + 1).Append(";1H");
            for (int x = 0; x < width; x++)
            {
                Ink(b, pixels[row * 2 * width + x], false);
                Ink(b, pixels[(row * 2 + 1) * width + x], true);
                b.Append('\u2580');
            }
        }
        int textRow = rows / 2;
        b.Append(Esc).Append(textRow).Append(";6H").Append(Esc).Append("48;2;4;15;21m")
         .Append(Esc).Append("38;2;232;184;118mVBA2SRC")
         .Append(Esc).Append(textRow + 2).Append(";6H")
         .Append(Esc).Append("38;2;238;236;213mVBA2SRC\u3092\u8d77\u52d5\u3057\u3066\u3044\u307e\u3059")
         .Append(Esc).Append(textRow + 4).Append(";6H")
         .Append(Esc).Append("38;2;116;159;163mStarting")
         .Append(new string('.', 1 + (int)(seconds * 3) % 3)).Append("   ")
         .Append(Esc).Append(rows + 1).Append(";1H").Append(Esc).Append("0m")
         .Append(Esc).Append("38;2;116;159;163m").Append("Esc: skip").Append(Esc).Append("0m");
        return b.ToString();
    }

    public static void Play(Launch launch, EventWaitHandle ready)
    {
        if (ready.WaitOne(0) || !launch.Waiting) return;
        if (Console.IsOutputRedirected || Console.IsInputRedirected) return;
        int width = Math.Min(100, Console.WindowWidth - 1);
        int rows = Math.Min(28, Console.WindowHeight - 2);
        if (width < 58 || rows < 16) return;
        IntPtr output = GetStdHandle(-11);
        uint mode;
        if (!GetConsoleMode(output, out mode) || !SetConsoleMode(output, mode | 4)) return;
        Encoding encoding = Console.OutputEncoding;
        bool cursor = Console.CursorVisible;
        bool alternate = false;
        try
        {
            Console.OutputEncoding = new UTF8Encoding(false);
            // Alternate screen preserves the caller's terminal contents and cursor position.
            Console.Write(Esc + "?1049h");
            alternate = true;
            Console.CursorVisible = false;
            Console.Write(Esc + "48;2;3;12;19m" + Esc + "2J");
            Stopwatch clock = Stopwatch.StartNew();
            while (!ready.WaitOne(0) && launch.Waiting)
            {
                if (Console.KeyAvailable && Console.ReadKey(true).Key == ConsoleKey.Escape) break;
                if (Console.WindowWidth <= width || Console.WindowHeight < rows + 2) break;
                Console.Write(Frame(width, rows, clock.Elapsed.TotalSeconds));
                if (ready.WaitOne(40)) break;
            }
        }
        finally
        {
            try
            {
                if (alternate) Console.Write(Esc + "0m" + Esc + "?1049l");
                Console.CursorVisible = cursor;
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
    $launch = [VBA2SRCIntro+Launch]::new()
    # Preview keeps Waiting true without creating an EXE process; Esc ends playback.
    if (-not $Preview) { $launch.Start($env:VBA2SRC_TARGET, $eventName) }
    [VBA2SRCIntro]::Play($launch, $ready)
} catch {
    # Even a drawing failure must leave the launch worker running.
    if ($Preview) {
        $previewFailed = $true
        [Console]::Error.WriteLine($_.Exception.Message)
    }
} finally {
    if ($null -ne $launch) { $launch.WaitForStart() }
    $started = $null -ne $launch -and $launch.Started
    if ($null -ne $launch) { $launch.Dispose() }
    if ($null -ne $ready) { $ready.Dispose() }
}
if ($Preview) {
    if ($previewFailed) { exit 1 }
    exit 0
}
if (-not $started) { exit 1 }
exit 0
