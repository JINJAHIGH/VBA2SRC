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

    static double Fraction(double n) { return n - Math.Floor(n); }
    static double Smooth(double from, double to, double n)
    {
        n = Clamp((n - from) / (to - from));
        return n * n * (3 - 2 * n);
    }

    // A moving cellular light pattern on a horizontal water surface, in world space.
    // Sampling the same surface along each view ray creates overlapping shafts in depth.
    sealed class Water
    {
        const int Width = 160, Height = 128;
        readonly double[] sharp = new double[Width * Height];
        readonly double[] soft = new double[Width * Height];

        public Water(double seconds)
        {
            double[] siteX = new double[32 * 32], siteZ = new double[32 * 32];
            for (int z = 0; z < 32; z++)
                for (int x = 0; x < 32; x++)
                {
                    double seed = x * 127.1 + z * 311.7;
                    int i = z * 32 + x;
                    siteX[i] = x - 12 + .5 + .27 * Math.Sin(seed)
                             + .12 * Math.Sin(seconds * .48 + seed * .13);
                    siteZ[i] = z - 12 + .5 + .27 * Math.Cos(seed * .73)
                             + .12 * Math.Cos(seconds * .37 + seed * .17);
                }
            for (int z = 0; z < Height; z++)
                for (int x = 0; x < Width; x++)
                {
                    double u = (-8 + x * 16.0 / (Width - 1)) / .9;
                    double v = (-1 + z * 14.0 / (Height - 1)) / .9;
                    // Gentle refraction bends the cell boundaries instead of sliding a grid.
                    u += .12 * Math.Sin(v * 2.1 + seconds * .31);
                    v += .10 * Math.Sin(u * 1.8 - seconds * .27);
                    int cx = (int)Math.Floor(u), cz = (int)Math.Floor(v);
                    double nearest = 100, next = 100;
                    for (int dz = -1; dz <= 1; dz++)
                        for (int dx = -1; dx <= 1; dx++)
                        {
                            int index = (cz + dz + 12) * 32 + cx + dx + 12;
                            double px = siteX[index] - u, pz = siteZ[index] - v;
                            double distance = px * px + pz * pz;
                            if (distance < nearest) { next = nearest; nearest = distance; }
                            else if (distance < next) next = distance;
                        }
                    double gap = Math.Sqrt(next) - Math.Sqrt(nearest);
                    sharp[z * Width + x] = Math.Exp(-gap * gap * 32);
                }
            for (int z = 1; z < Height - 1; z++)
                for (int x = 1; x < Width - 1; x++)
                {
                    int p = z * Width + x;
                    soft[p] = (sharp[p] * 4 + (sharp[p - 1] + sharp[p + 1]
                             + sharp[p - Width] + sharp[p + Width]) * 2
                             + sharp[p - Width - 1] + sharp[p - Width + 1]
                             + sharp[p + Width - 1] + sharp[p + Width + 1]) / 16;
                }
        }

        public double Sample(double x, double z, bool blurred)
        {
            double u = (x + 8) / 16 * (Width - 1), v = (z + 1) / 14 * (Height - 1);
            int ix = (int)Math.Floor(u), iz = (int)Math.Floor(v);
            if (ix < 0 || iz < 0 || ix >= Width - 1 || iz >= Height - 1) return 0;
            double fx = u - ix, fz = v - iz;
            double[] values = blurred ? soft : sharp;
            int p = iz * Width + ix;
            return (values[p] * (1 - fx) + values[p + 1] * fx) * (1 - fz)
                 + (values[p + Width] * (1 - fx) + values[p + Width + 1] * fx) * fz;
        }
    }

    static double SurfaceLight(double x, double z)
    {
        return Math.Exp(-Math.Pow((x - 1.6) / 3.0, 2) - Math.Pow((z - 4.5) / 6.0, 2));
    }

    static readonly double[] ShaftOrigins = { .18, .32, .44, .53, .60, .66, .73, .82, .93, 1.04 };

    static double Shafts(double x, double depth, double seconds)
    {
        double light = 0;
        for (int i = 0; i < ShaftOrigins.Length; i++)
        {
            double origin = ShaftOrigins[i] + Math.Sin(seconds * .23 + i * 2.7) * .004;
            double center = origin + (origin - .66) * depth * 1.15;
            double radius = (.004 + (i % 3) * .002) * (1 + depth * 2.5);
            double offset = (x - center) / radius;
            double strength = Math.Exp(-Math.Pow((origin - .67) * 2.7, 2));
            strength *= .8 + .2 * Math.Sin(seconds * .38 + i * 1.9);
            // A focused core inside a soft scattering cone; each shaft has a different depth.
            light += (Math.Exp(-offset * offset * .5) * .65
                    + Math.Exp(-offset * offset * .045) * .35) * strength;
        }
        return light * Math.Exp(-depth * 1.6);
    }

    static void Mote(int[] pixels, int width, int height, double x, double y, double opacity)
    {
        int left = (int)Math.Floor(x), top = (int)Math.Floor(y);
        double fx = x - left, fy = y - top;
        for (int dy = 0; dy <= 1; dy++)
            for (int dx = 0; dx <= 1; dx++)
            {
                int px = left + dx, py = top + dy;
                if (px < 0 || py < 0 || px >= width || py >= height) continue;
                double weight = (dx == 0 ? 1 - fx : fx) * (dy == 0 ? 1 - fy : fy);
                int p = py * width + px;
                pixels[p] = Blend(pixels[p], 0x98c7c1, opacity * weight);
            }
    }

    static int[] Scene(int width, int rows, double seconds)
    {
        int height = rows * 2;
        int[] pixels = new int[width * height];
        Water water = new Water(seconds);
        for (int y = 0; y < height; y++)
        {
            double depth = y / (double)height;
            double directionY = .16 - depth * 1.2;
            for (int x = 0; x < width; x++)
            {
                double across = x / (double)width;
                double directionX = (across - .5) * 1.7;
                double ceiling = .55 + .006 * Math.Sin(across * 9 + seconds * .4);
                double surfaceDistance = directionY > 0 ? ceiling / directionY : 100;
                double length = Math.Min(10, surfaceDistance), volume = 0;
                for (int sample = 0; sample < 10; sample++)
                {
                    double distance = length * (sample + .5) / 10;
                    double below = ceiling - directionY * distance;
                    // Light cones widen below the surface, then scatter into the water.
                    double spread = 1 / (1 + below * .19);
                    double sx = 1.6 + (directionX * distance - 1.6) * spread;
                    double sz = 4.5 + (distance - 4.5) * spread;
                    double caustic = water.Sample(sx, sz, false) * .55 + water.Sample(sx, sz, true) * .45;
                    volume += caustic * SurfaceLight(sx, sz)
                            * Math.Exp(-below * .18 - distance * .13) * length * .034;
                }
                volume = volume * .6 + Shafts(across, depth, seconds) * .65;
                double haze = Math.Exp(-Math.Pow((across - .69) * 2.9, 2)) * (.9 - depth * .6);
                int color = Color(2 + volume * 38 + haze * 9,
                                  8 + volume * 105 + haze * 32, 12 + volume * 110 + haze * 40);
                if (surfaceDistance < 10)
                {
                    double sx = directionX * surfaceDistance;
                    double light = (.15 + water.Sample(sx, surfaceDistance, false) * 1.3)
                                 * SurfaceLight(sx, surfaceDistance) * Math.Exp(-surfaceDistance * .065);
                    int surface = Color(3 + light * 82, 14 + light * 210, 20 + light * 185);
                    color = Blend(color, surface, Clamp((10 - surfaceDistance) / 3.5));
                }
                // The left side falls into shadow, as in the reference terminal scene.
                pixels[y * width + x] = Blend(0x02090e, color, .22 + .78 * Smooth(.02, .67, across));
            }
        }
        // Slow horizontal current, depth-dependent parallax, and independent fade cycles.
        // Subpixel coverage keeps motes from jumping abruptly between terminal cells.
        for (int i = 0; i < 86; i++)
        {
            double distance = Fraction(i * .6180339 + .21);
            double x = Fraction(i * .7548777 + seconds * (.35 + distance * 1.15) / (width + 4)) * (width + 4) - 2;
            double y = Fraction(i * .5698403 + .12) * height + Math.Sin(seconds * .24 + i) * .35;
            double life = Fraction(seconds / (9 + i % 13) + i * .381966);
            double fade = Smooth(.04, .26, life) * (1 - Smooth(.63, .94, life));
            double opacity = (.08 + distance * .18) * fade * (.78 + .22 * Math.Sin(seconds * .6 + i));
            opacity *= .35 + .65 * Smooth(.05, .65, x / width);
            Mote(pixels, width, height, x, y, opacity);
            if (distance > .85) Mote(pixels, width, height, x, y + .65, opacity * .45);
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
                    double sheen = .96 + .04 * Math.Sin(y * .19 - seconds * .6);
                    pixels[p] = Blend(pixels[p], Color(241 * sheen, 239 * sheen, 209 * sheen), reveal);
                }

        return pixels;
    }

    static bool LabelCell(int x, int row, int rows)
    {
        return x >= 5 && ((row == rows / 2 - 1 && x < 12) || (row == rows / 2 + 1 && x < 28));
    }

    static void Labels(StringBuilder b, int rows)
    {
        int textRow = rows / 2;
        b.Append(Esc).Append(textRow).Append(";6H").Append(Esc).Append("48;2;2;9;14m")
         .Append(Esc).Append("38;2;232;184;118mVBA2SRC")
         .Append(Esc).Append(textRow + 2).Append(";6H")
         .Append(Esc).Append("38;2;238;236;213mVBA2SRC\u3092\u8d77\u52d5\u3057\u3066\u3044\u307e\u3059")
         .Append(Esc).Append(rows + 1).Append(";1H").Append(Esc).Append("0m")
         .Append(Esc).Append("38;2;116;159;163m").Append("Esc: skip").Append(Esc).Append("0m");
    }

    public sealed class Renderer
    {
        readonly int width, rows;
        int[] previous;

        public Renderer(int width, int rows) { this.width = width; this.rows = rows; }

        public string Draw(double seconds)
        {
            int[] pixels = Scene(width, rows, seconds);
            StringBuilder b = new StringBuilder(width * rows * 20);
            int foreground = -1, background = -1;
            for (int row = 0; row < rows; row++)
            {
                bool positioned = false;
                for (int x = 0; x < width; x++)
                {
                    int p = row * 2 * width + x;
                    int top = pixels[p], bottom = pixels[p + width];
                    // Never erase a label with background pixels, even for a single frame.
                    if (LabelCell(x, row, rows) || (previous != null && previous[p] == top && previous[p + width] == bottom))
                    {
                        positioned = false;
                        continue;
                    }
                    if (!positioned) b.Append(Esc).Append(row + 1).Append(';').Append(x + 1).Append('H');
                    if (foreground != top) { Ink(b, top, false); foreground = top; }
                    if (background != bottom) { Ink(b, bottom, true); background = bottom; }
                    b.Append('\u2580');
                    positioned = true;
                }
            }
            if (previous == null) Labels(b, rows);
            previous = pixels;
            return b.ToString();
        }
    }

    public static string Frame(int width, int rows, double seconds) { return new Renderer(width, rows).Draw(seconds); }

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
            Renderer renderer = new Renderer(width, rows);
            while (!ready.WaitOne(0) && launch.Waiting)
            {
                if (Console.KeyAvailable && Console.ReadKey(true).Key == ConsoleKey.Escape) break;
                if (Console.WindowWidth <= width || Console.WindowHeight < rows + 2) break;
                Console.Write(renderer.Draw(clock.Elapsed.TotalSeconds));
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
