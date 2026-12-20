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

    // Adapted from OpenAI Codex rust-v0.179.0 recap/ocean.rs and display.rs.
    // Apache-2.0; complete license, notice and modification statement below.
    const int OceanWidth = 320, OceanHeight = 144;
    static readonly char[] Quadrants = {
        ' ', '\u2598', '\u259d', '\u2580', '\u2596', '\u258c', '\u259e', '\u259b',
        '\u2597', '\u259a', '\u2590', '\u259c', '\u2584', '\u2599', '\u259f', '\u2588'
    };
    static float Sin(float x) { return (float)Math.Sin(x); }
    static float Cos(float x) { return (float)Math.Cos(x); }
    static float Exp(float x) { return (float)Math.Exp(x); }
    static float Clamp(float x) { return Math.Max(0f, Math.Min(1f, x)); }
    // Rust float-to-u8 casts saturate rather than wrapping above 255.
    static byte Channel(float x) { return (byte)Math.Max(0f, Math.Min(255f, x)); }
    static float Random(ref uint seed)
    {
        seed = unchecked(seed * 1664525u + 1013904223u);
        return (float)seed / (float)uint.MaxValue;
    }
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

    // Farewell's complete ocean renderer, including its seeded drifting motes.
    public static byte[] Ocean(double seconds)
    {
        float t = (float)seconds;
        byte[] pixels = new byte[OceanWidth * OceanHeight * 3];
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
        uint seed = 61317;
        for (int i = 0; i < 138; i++)
        {
            float depth = Random(ref seed);
            float x = (Random(ref seed) * 320f + t * (1f + depth * 5f)) % 320f;
            float y = (Random(ref seed) * 144f + t * depth * 2f) % 144f;
            Glow(pixels, x, y, .7f + depth, .18f + .5f * depth);
        }
        for (int row = 0; row < OceanHeight; row++)
            for (int i = 0; i < 570; i++)
            {
                int p = row * OceanWidth * 3 + i;
                pixels[p] = Channel(pixels[p] * (.2f + .8f * Clamp((i - 240f) / 330f)));
            }
        return pixels;
    }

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

    public sealed class Renderer
    {
        readonly int width, height, left, top, labelX, labelY;
        readonly int logoLeft, logoTop, logoWidth, logoHeight;
        Cell[] previous;
        public Renderer(int columns, int rows)
        {
            // Original viewport: 3:4 source pixels, 5:3 overall, 1:2 terminal cells.
            width = Math.Min(columns, (int)Math.Round(rows / .3, MidpointRounding.AwayFromZero));
            height = Math.Min(rows, Math.Max(1, (int)Math.Round(width * .3, MidpointRounding.AwayFromZero)));
            left = (columns - width) / 2; top = (rows - height) / 2;
            labelX = left + width / 16; labelY = top + (height - 3) / 2;
            // Smaller VBA2SRC mark, centered at the source blossom's (236, 72).
            logoHeight = Math.Max(9, (int)Math.Round(height * 2 * .346));
            logoWidth = (int)Math.Round(logoHeight * (16.0 / 18) * 2);
            logoLeft = (int)Math.Round(width * 2 * .7375) - logoWidth / 2;
            logoTop = height - logoHeight / 2;
        }
        bool LabelCell(int x, int y)
        {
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


    public static void Play(Launch launch, EventWaitHandle ready)
    {
        if (ready.WaitOne(0) || !launch.Waiting) return;
        if (Console.IsOutputRedirected || Console.IsInputRedirected) return;
        // 100 x 30 cells preserve the ocean's 5:3 aspect at the default cell ratio.
        // Fill the entire window; the hint is overlaid inside the ocean.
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
            // CSI 8 resizes both modern Windows Terminal and the console host.
            // Unlike buffer-only APIs, it requests the actual visible window size.
            Console.Write(Esc + "8;" + fittedRows + ";" + fittedColumns + "t");
            // Terminal resize notifications arrive asynchronously. Never delay a ready app.
            for (int attempt = 0; attempt < 20; attempt++)
            {
                if (Console.WindowWidth == fittedColumns && Console.WindowHeight == fittedRows) break;
                if (ready.WaitOne(10) || !launch.Waiting) return;
            }
            if (ready.WaitOne(0) || !launch.Waiting) return;
            int width = Console.WindowWidth, rows = Console.WindowHeight;
            if (width < 58 || rows < 16) return;
            // Alternate screen preserves the caller's terminal contents and cursor position.
            Console.Write(Esc + "?1049h");
            alternate = true;
            // Drawing the bottom-right cell must not wrap and scroll the whole scene.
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
                    // Also handle a late resize response or the user resizing the window.
                    width = newWidth; rows = newRows;
                    renderer = new Renderer(width, rows);
                    Console.Write(Esc + "48;2;3;10;24m" + Esc + "2J");
                }
                Console.Write(renderer.Draw(clock.Elapsed.TotalSeconds));
                // Original 15 fps film clock; skip late frames without slowing the water.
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
                    Console.Write(Esc + "0m" + Esc + ((mode & 2) != 0 ? "?7h" : "?7l") + Esc + "?1049l");
                Console.CursorVisible = cursor;
                // Restore a caller's terminal, but respect any subsequent manual resize.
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

<#
Third-party animation attribution
OpenAI Codex, rust-v0.179.0
https://github.com/openai/codex/tree/rust-v0.179.0/codex-rs/tui/src/recap

Modified for VBA2SRC: Farewell ocean.rs and the quadrant renderer in display.rs
ported from Rust to C#; VBA2SRC logo, Japanese labels, differential drawing,
continuous playback and EXE readiness control added. Original geometry, colors,
seeded particles, quadrant selection and logo fade timing retained.

--- Upstream NOTICE ---
OpenAI Codex
Copyright 2025 OpenAI

This project includes code derived from [Ratatui](https://github.com/ratatui/ratatui), licensed under the MIT license.
Copyright (c) 2016-2022 Florian Dehau
Copyright (c) 2023-2025 The Ratatui Developers

--- Apache-2.0 LICENSE ---
                                 Apache License
                           Version 2.0, January 2004
                        http://www.apache.org/licenses/

TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION

1.  Definitions.

    "License" shall mean the terms and conditions for use, reproduction,
    and distribution as defined by Sections 1 through 9 of this document.

    "Licensor" shall mean the copyright owner or entity authorized by
    the copyright owner that is granting the License.

    "Legal Entity" shall mean the union of the acting entity and all
    other entities that control, are controlled by, or are under common
    control with that entity. For the purposes of this definition,
    "control" means (i) the power, direct or indirect, to cause the
    direction or management of such entity, whether by contract or
    otherwise, or (ii) ownership of fifty percent (50%) or more of the
    outstanding shares, or (iii) beneficial ownership of such entity.

    "You" (or "Your") shall mean an individual or Legal Entity
    exercising permissions granted by this License.

    "Source" form shall mean the preferred form for making modifications,
    including but not limited to software source code, documentation
    source, and configuration files.

    "Object" form shall mean any form resulting from mechanical
    transformation or translation of a Source form, including but
    not limited to compiled object code, generated documentation,
    and conversions to other media types.

    "Work" shall mean the work of authorship, whether in Source or
    Object form, made available under the License, as indicated by a
    copyright notice that is included in or attached to the work
    (an example is provided in the Appendix below).

    "Derivative Works" shall mean any work, whether in Source or Object
    form, that is based on (or derived from) the Work and for which the
    editorial revisions, annotations, elaborations, or other modifications
    represent, as a whole, an original work of authorship. For the purposes
    of this License, Derivative Works shall not include works that remain
    separable from, or merely link (or bind by name) to the interfaces of,
    the Work and Derivative Works thereof.

    "Contribution" shall mean any work of authorship, including
    the original version of the Work and any modifications or additions
    to that Work or Derivative Works thereof, that is intentionally
    submitted to Licensor for inclusion in the Work by the copyright owner
    or by an individual or Legal Entity authorized to submit on behalf of
    the copyright owner. For the purposes of this definition, "submitted"
    means any form of electronic, verbal, or written communication sent
    to the Licensor or its representatives, including but not limited to
    communication on electronic mailing lists, source code control systems,
    and issue tracking systems that are managed by, or on behalf of, the
    Licensor for the purpose of discussing and improving the Work, but
    excluding communication that is conspicuously marked or otherwise
    designated in writing by the copyright owner as "Not a Contribution."

    "Contributor" shall mean Licensor and any individual or Legal Entity
    on behalf of whom a Contribution has been received by Licensor and
    subsequently incorporated within the Work.

2.  Grant of Copyright License. Subject to the terms and conditions of
    this License, each Contributor hereby grants to You a perpetual,
    worldwide, non-exclusive, no-charge, royalty-free, irrevocable
    copyright license to reproduce, prepare Derivative Works of,
    publicly display, publicly perform, sublicense, and distribute the
    Work and such Derivative Works in Source or Object form.

3.  Grant of Patent License. Subject to the terms and conditions of
    this License, each Contributor hereby grants to You a perpetual,
    worldwide, non-exclusive, no-charge, royalty-free, irrevocable
    (except as stated in this section) patent license to make, have made,
    use, offer to sell, sell, import, and otherwise transfer the Work,
    where such license applies only to those patent claims licensable
    by such Contributor that are necessarily infringed by their
    Contribution(s) alone or by combination of their Contribution(s)
    with the Work to which such Contribution(s) was submitted. If You
    institute patent litigation against any entity (including a
    cross-claim or counterclaim in a lawsuit) alleging that the Work
    or a Contribution incorporated within the Work constitutes direct
    or contributory patent infringement, then any patent licenses
    granted to You under this License for that Work shall terminate
    as of the date such litigation is filed.

4.  Redistribution. You may reproduce and distribute copies of the
    Work or Derivative Works thereof in any medium, with or without
    modifications, and in Source or Object form, provided that You
    meet the following conditions:

    (a) You must give any other recipients of the Work or
    Derivative Works a copy of this License; and

    (b) You must cause any modified files to carry prominent notices
    stating that You changed the files; and

    (c) You must retain, in the Source form of any Derivative Works
    that You distribute, all copyright, patent, trademark, and
    attribution notices from the Source form of the Work,
    excluding those notices that do not pertain to any part of
    the Derivative Works; and

    (d) If the Work includes a "NOTICE" text file as part of its
    distribution, then any Derivative Works that You distribute must
    include a readable copy of the attribution notices contained
    within such NOTICE file, excluding those notices that do not
    pertain to any part of the Derivative Works, in at least one
    of the following places: within a NOTICE text file distributed
    as part of the Derivative Works; within the Source form or
    documentation, if provided along with the Derivative Works; or,
    within a display generated by the Derivative Works, if and
    wherever such third-party notices normally appear. The contents
    of the NOTICE file are for informational purposes only and
    do not modify the License. You may add Your own attribution
    notices within Derivative Works that You distribute, alongside
    or as an addendum to the NOTICE text from the Work, provided
    that such additional attribution notices cannot be construed
    as modifying the License.

    You may add Your own copyright statement to Your modifications and
    may provide additional or different license terms and conditions
    for use, reproduction, or distribution of Your modifications, or
    for any such Derivative Works as a whole, provided Your use,
    reproduction, and distribution of the Work otherwise complies with
    the conditions stated in this License.

5.  Submission of Contributions. Unless You explicitly state otherwise,
    any Contribution intentionally submitted for inclusion in the Work
    by You to the Licensor shall be under the terms and conditions of
    this License, without any additional terms or conditions.
    Notwithstanding the above, nothing herein shall supersede or modify
    the terms of any separate license agreement you may have executed
    with Licensor regarding such Contributions.

6.  Trademarks. This License does not grant permission to use the trade
    names, trademarks, service marks, or product names of the Licensor,
    except as required for reasonable and customary use in describing the
    origin of the Work and reproducing the content of the NOTICE file.

7.  Disclaimer of Warranty. Unless required by applicable law or
    agreed to in writing, Licensor provides the Work (and each
    Contributor provides its Contributions) on an "AS IS" BASIS,
    WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
    implied, including, without limitation, any warranties or conditions
    of TITLE, NON-INFRINGEMENT, MERCHANTABILITY, or FITNESS FOR A
    PARTICULAR PURPOSE. You are solely responsible for determining the
    appropriateness of using or redistributing the Work and assume any
    risks associated with Your exercise of permissions under this License.

8.  Limitation of Liability. In no event and under no legal theory,
    whether in tort (including negligence), contract, or otherwise,
    unless required by applicable law (such as deliberate and grossly
    negligent acts) or agreed to in writing, shall any Contributor be
    liable to You for damages, including any direct, indirect, special,
    incidental, or consequential damages of any character arising as a
    result of this License or out of the use or inability to use the
    Work (including but not limited to damages for loss of goodwill,
    work stoppage, computer failure or malfunction, or any and all
    other commercial damages or losses), even if such Contributor
    has been advised of the possibility of such damages.

9.  Accepting Warranty or Additional Liability. While redistributing
    the Work or Derivative Works thereof, You may choose to offer,
    and charge a fee for, acceptance of support, warranty, indemnity,
    or other liability obligations and/or rights consistent with this
    License. However, in accepting such obligations, You may act only
    on Your own behalf and on Your sole responsibility, not on behalf
    of any other Contributor, and only if You agree to indemnify,
    defend, and hold each Contributor harmless for any liability
    incurred by, or claims asserted against, such Contributor by reason
    of your accepting any such warranty or additional liability.

END OF TERMS AND CONDITIONS

APPENDIX: How to apply the Apache License to your work.

      To apply the Apache License to your work, attach the following
      boilerplate notice, with the fields enclosed by brackets "[]"
      replaced with your own identifying information. (Don't include
      the brackets!)  The text should be enclosed in the appropriate
      comment syntax for the file format. We also recommend that a
      file or class name and description of purpose be included on the
      same "printed page" as the copyright notice for easier
      identification within third-party archives.

Copyright 2025 OpenAI

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

       http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

#>
