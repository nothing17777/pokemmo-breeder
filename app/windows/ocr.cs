// The Windows twin of app/ocr.swift: same method, same output, with Windows' own text and video reading.
//   ocr image.png              -> JSON list of text boxes
//   ocr --video in.mp4 outdir  -> one JSON object per line: progress, then one per panel change
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.WindowsRuntime;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using SharpDX.MediaFoundation;
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;

class Box { public string Text; public double X, Y, W, H; public int Pink, Blue, Gold, Gem; public List<double[]> Words = new List<double[]>(); }

/// Raw pixels (BGRA, top row first).
class Picture
{
    public byte[] D; public int W, H;
    public void Rgb(int x, int y, out int r, out int g, out int b)
    {
        int i = (Math.Min(Math.Max(y, 0), H - 1) * W + Math.Min(Math.Max(x, 0), W - 1)) * 4;
        b = D[i]; g = D[i + 1]; r = D[i + 2];
    }
    public Picture Crop(RectangleF q)
    {
        int x0 = Math.Max(0, (int)Math.Floor(q.Left)), y0 = Math.Max(0, (int)Math.Floor(q.Top)), x1 = Math.Min(W, (int)Math.Ceiling(q.Right)), y1 = Math.Min(H, (int)Math.Ceiling(q.Bottom));
        if (x1 - x0 <= 4 || y1 - y0 <= 4) return null;
        var p = new Picture { W = x1 - x0, H = y1 - y0 }; p.D = new byte[p.W * p.H * 4];
        for (int y = 0; y < p.H; y++) Buffer.BlockCopy(D, ((y0 + y) * W + x0) * 4, p.D, y * p.W * 4, p.W * 4);
        return p;
    }
    public Bitmap ToBitmap()
    {
        var b = new Bitmap(W, H, PixelFormat.Format32bppRgb);
        var k = b.LockBits(new Rectangle(0, 0, W, H), ImageLockMode.WriteOnly, PixelFormat.Format32bppRgb);
        for (int y = 0; y < H; y++) Marshal.Copy(D, y * W * 4, k.Scan0 + y * k.Stride, W * 4);
        b.UnlockBits(k); return b;
    }
    public static Picture From(Bitmap b)
    {
        var p = new Picture { W = b.Width, H = b.Height }; p.D = new byte[p.W * p.H * 4];
        var k = b.LockBits(new Rectangle(0, 0, p.W, p.H), ImageLockMode.ReadOnly, PixelFormat.Format32bppRgb);
        for (int y = 0; y < p.H; y++) Marshal.Copy(k.Scan0 + y * k.Stride, p.D, y * p.W * 4, p.W * 4);
        b.UnlockBits(k); for (int i = 3; i < p.D.Length; i += 4) p.D[i] = 255; return p;
    }
    public Picture Scaled(double s)
    {
        int w = Math.Max(1, (int)(W * s)), h = Math.Max(1, (int)(H * s));
        using (var from = ToBitmap()) using (var to = new Bitmap(w, h, PixelFormat.Format32bppRgb)) using (var g = Graphics.FromImage(to))
        {
            g.InterpolationMode = InterpolationMode.HighQualityBicubic; g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            using (var edge = new ImageAttributes()) { edge.SetWrapMode(WrapMode.TileFlipXY); g.DrawImage(from, new Rectangle(0, 0, w, h), 0, 0, W, H, GraphicsUnit.Pixel, edge); }
            return From(to);
        }
    }
}

/// Where things are, measured from the "IVs:" label in units of one panel row.
class Layout
{
    public double X, Y, P;
    public RectangleF Rect(double x0, double y0, double x1, double y1) { return new RectangleF((float)(X + x0 * P), (float)(Y + y0 * P), (float)((x1 - x0) * P), (float)((y1 - y0) * P)); }
    public RectangleF Panel { get { return Rect(-1.25, -2.75, 7.9, 9.5); } }
    public RectangleF Whole { get { return Rect(-1.25, -9.9, 7.9, 9.5); } }
    public RectangleF Title { get { return Rect(8.3, -9.9, 31.5, -8.1); } }
    public void Cell(int r, int c, out double x, out double y) { x = X + (9.13 + 2.1 * c) * P; y = Y + (-3.33 + 1.767 * r) * P; }
}

class Shot { public Picture Panel, Whole, Title; public int Cell, Red, Gold, N; public string Occ; public double T0, T1; }

static class Program
{
    static readonly CultureInfo C = CultureInfo.InvariantCulture;
    static readonly object gate = new object();
    static readonly Stream stdout = Console.OpenStandardOutput();
    static Layout L;
    [ThreadStatic] static OcrEngine engine;

    static void Fail(string s) { Console.Error.WriteLine(s); Environment.Exit(1); }
    static void Emit(string json) { var b = Encoding.ASCII.GetBytes(json + "\n"); lock (gate) { stdout.Write(b, 0, b.Length); stdout.Flush(); } }
    static string N(double v) { return v.ToString("0.######", C); }
    static string Q(string s)
    {
        var o = new StringBuilder("\"");
        foreach (char c in s) if (c == '"' || c == '\\') o.Append('\\').Append(c); else if (c < 32 || c > 126) o.Append("\\u").Append(((int)c).ToString("x4")); else o.Append(c);
        return o.Append('"').ToString();
    }
    static string Json(List<Box> boxes)
    {
        return "[" + string.Join(", ", boxes.Select(b => "{\"text\": " + Q(b.Text) + ", \"x\": " + N(b.X) + ", \"y\": " + N(b.Y) + ", \"w\": " + N(b.W) + ", \"h\": " + N(b.H) +
            ", \"pink\": " + b.Pink + ", \"blue\": " + b.Blue + ", \"gold\": " + b.Gold + ", \"gem\": " + b.Gem + "}")) + "]";
    }

    static OcrEngine Engine()
    {
        if (engine == null)
        {
            var en = new Windows.Globalization.Language("en-US");
            engine = OcrEngine.IsLanguageSupported(en) ? OcrEngine.TryCreateFromLanguage(en) : OcrEngine.TryCreateFromUserProfileLanguages();
            if (engine == null) Fail("Windows can't read text yet. Open Settings, Time & language, Language & region, and add English (United States) with its basic typing or text recognition feature.");
        }
        return engine;
    }

    /// Enlarge (game text is tiny) and read. Colours beside the text are counted like on the Mac.
    static List<Box> Read(Picture image, double scale)
    {
        scale = Math.Min(scale, (OcrEngine.MaxImageDimension - 1.0) / Math.Max(image.W, image.H));
        var p = image.Scaled(scale);
        OcrResult result;
        // Dark letters on white read better than the game's light ones on dark.
        var ink = new byte[p.D.Length];
        for (int i = 0; i < ink.Length; i += 4) { byte v = (byte)(255 - Math.Max(p.D[i], Math.Max(p.D[i + 1], p.D[i + 2]))); ink[i] = ink[i + 1] = ink[i + 2] = v; ink[i + 3] = 255; }
        using (var s = SoftwareBitmap.CreateCopyFromBuffer(ink.AsBuffer(), BitmapPixelFormat.Bgra8, p.W, p.H, BitmapAlphaMode.Premultiplied))
            result = Engine().RecognizeAsync(s).AsTask().GetAwaiter().GetResult();
        var boxes = new List<Box>();
        foreach (var line in result.Lines)
        {
            // Windows joins a label and its value into one line. A wide gap separates them.
            var words = line.Words.OrderBy(w => w.BoundingRect.X).ToList();
            double tall = words.Max(w => w.BoundingRect.Height);
            var group = new List<OcrWord>();
            for (int i = 0; i <= words.Count; i++)
            {
                if (group.Count > 0 && (i == words.Count || words[i].BoundingRect.Left - group[group.Count - 1].BoundingRect.Right > 0.7 * tall)) { boxes.Add(Make(group, p)); group.Clear(); }
                if (i < words.Count) group.Add(words[i]);
            }
        }
        return boxes;
    }
    static Box Make(List<OcrWord> g, Picture p)
    {
        double x0 = g.Min(w => w.BoundingRect.Left), x1 = g.Max(w => w.BoundingRect.Right), y0 = g.Min(w => w.BoundingRect.Top), y1 = g.Max(w => w.BoundingRect.Bottom), tall = y1 - y0;
        var b = new Box { Text = string.Join(" ", g.Select(w => w.Text)), X = x0 / p.W, Y = y0 / p.H, W = (x1 - x0) / p.W, H = tall / p.H };
        foreach (var w in g) b.Words.Add(new[] { w.BoundingRect.Left / p.W, w.BoundingRect.Right / p.W });
        int all = 0, gold = 0, gem = 0;
        for (int y = Math.Max(0, (int)y0); y < Math.Min(p.H, (int)Math.Ceiling(y1)); y++)
            for (int x = Math.Max(0, (int)x0); x < Math.Min(p.W, (int)(x1 + 3 * tall)); x++)
            {
                int R, G, B; p.Rgb(x, y, out R, out G, out B);
                if (x < x1 && Math.Max(R, Math.Max(G, B)) > 150) { all++; if (R > 150 && R - B > 60 && G > B + 25) gold++; }
                if (B > 160 && G > 120 && B - R > 60 && G - R > 40) gem++;
            }
        // The gender sign after the name isn't read as text, and it's a little taller than the letters.
        // Only the first coloured shape counts: other coloured things sit further right.
        if (b.Text.StartsWith("L"))
        {
            int stop = Math.Min(p.W, (int)(x1 + 3 * tall)); bool seen = false;
            for (int x = Math.Max(0, (int)(x0 + 0.6 * (x1 - x0))); x < stop; x++)
            {
                int pink = 0, blue = 0;
                for (int y = Math.Max(0, (int)(y0 - 0.3 * tall)); y < Math.Min(p.H, (int)(y1 + 0.3 * tall)); y++)
                { int R, G, B; p.Rgb(x, y, out R, out G, out B); if (R > 170 && R - G > 70 && B > G) pink++; if (B > 170 && B - R > 70) blue++; }
                b.Pink += pink; b.Blue += blue;
                if (!seen && pink + blue > 0.15 * tall) { seen = true; b.Pink = pink; b.Blue = blue; stop = Math.Min(stop, (int)(x + 1.2 * tall)); }      // the edges of letters are a little coloured too
            }
        }
        b.Gold = all > 0 ? gold * 100 / all : 0; b.Gem = (int)(gem * 100 / Math.Max(1, tall * tall));
        return b;
    }

    /// Windows sometimes skips a label, a whole line or a few letters of one. Every row has a fixed place, so put
    /// skipped labels back, and read a row again by itself when the words found don't cover all that's written there.
    static readonly string[] Labels = { "Stats:", "IVs:", "EVs:", "Nature:", "Ability:" };
    static int again;
    static void Fill(Picture panel, List<Box> boxes)
    {
        for (int i = 0; i < Labels.Length; i++)
        {
            double mid = 0.143 + 0.0816 * i; var name = Labels[i].Substring(0, 3);
            boxes.RemoveAll(b => b.X < 0.2 && b.X + b.W < 0.27 && Math.Abs(b.Y + b.H / 2 - mid) < 0.03 && !b.Text.StartsWith(name));
            if (!boxes.Any(b => b.X < 0.2 && Math.Abs(b.Y + b.H / 2 - mid) < 0.03)) boxes.Add(new Box { Text = Labels[i], X = i < 3 ? 0.09 : 0.05, Y = mid - 0.0175, W = i < 3 ? 0.1 : 0.16, H = 0.035 });
            Row(panel, boxes, 0.262, mid, i < 3 ? "" : " ", false);
        }
        for (int i = 0; i < 4; i++) Row(panel, boxes, 0.205, 0.712 + 0.0768 * i, " ", true);
    }
    static void Row(Picture panel, List<Box> boxes, double x, double mid, string gap, bool move)
    {
        int left = (int)(x * panel.W);
        var strip = panel.Crop(new RectangleF(left, (float)((mid - 0.036) * panel.H), (float)(0.62 * panel.W), (float)(0.072 * panel.H)));
        if (strip == null) return;
        // Which columns have writing in them. The Hidden Ability gem and anything after it isn't writing.
        var ink = new bool[strip.W]; int bright = 0, end = strip.W, last = -1;
        for (int c = 0; c < end; c++)
            for (int y = 0; y < strip.H; y++)
            {
                int R, G, B; strip.Rgb(c, y, out R, out G, out B);
                if (!move && B > 160 && G > 120 && B - R > 60 && G - R > 40) { end = c - 1; break; }      // Water and Ice moves have a blue badge
                if (c > 0.015 * panel.W && Math.Max(R, Math.Max(G, B)) > 150) { ink[c] = true; bright++; }
            }
        for (int c = 0; c < strip.W; c++)
        {
            if (c >= end || last >= 0 && c - last > 0.08 * panel.W) ink[c] = false;
            if (ink[c]) last = c;
        }
        if (last < 0 || bright < 0.004 * strip.W * strip.H) return;        // nothing written there, like a missing fourth move
        double pad = 0.006 * panel.W; int total = ink.Count(v => v);
        Func<IEnumerable<double[]>, double> covered = words => { var w = words.ToList(); int n = 0; for (int c = 0; c < ink.Length; c++) if (ink[c] && w.Any(q => c >= q[0] - pad && c <= q[1] + pad)) n++; return (double)n / total; };
        var old = boxes.Where(b => b.X > x - 0.02 && b.X < x + 0.62 && Math.Abs(b.Y + b.H / 2 - mid) < 0.03).OrderBy(b => b.X).ToList();
        double best = covered(old.SelectMany(b => b.Words).Select(q => new[] { q[0] * panel.W - left, q[1] * panel.W - left }));
        if (best >= 0.96) return;
        Interlocked.Increment(ref again);
        // Text reading works better with empty space around the line.
        int edge = strip.H; var room = new Picture { W = strip.W + 2 * edge, H = strip.H + 2 * edge }; room.D = new byte[room.W * room.H * 4];
        for (int i = 0; i < room.D.Length; i += 4) { room.D[i] = 28; room.D[i + 1] = 26; room.D[i + 2] = 24; }
        for (int y = 0; y < strip.H; y++) Buffer.BlockCopy(strip.D, y * strip.W * 4, room.D, ((y + edge) * room.W + edge) * 4, strip.W * 4);
        Box pick = null;
        foreach (var tall in new[] { 100.0, 70.0, 140.0, 50.0, 85.0, 120.0 })
        {
            var got = Read(room, tall / (0.0775 * panel.H)).Where(b => b.H * room.H > 0.2 * strip.H && b.X * room.W - edge <= last).OrderBy(b => b.X).ToList();
            if (got.Count == 0) continue;
            double now = covered(got.SelectMany(b => b.Words).Select(q => new[] { q[0] * room.W - edge, q[1] * room.W - edge }));
            if (now <= best) continue;
            best = now;
            pick = new Box { Text = string.Join(gap, got.Select(b => b.Text)), X = x + 0.02, Y = mid - 0.0175, W = 0.3, H = 0.035, Gold = got.Max(b => b.Gold), Gem = got.Max(b => b.Gem) };
            if (best >= 0.96) break;
        }
        if (pick != null)
        {
            foreach (var b in old) { pick.Gem = Math.Max(pick.Gem, b.Gem); boxes.Remove(b); }
            boxes.Add(pick);
        }
        // Something is still unread there, so never pass over it in silence.
        if (best < 0.9 && (move || pick == null && old.Count == 0)) boxes.Add(new Box { Text = "unreadable", X = x + 0.1, Y = mid - 0.0175, W = 0.2, H = 0.035 });
    }

    static Layout FindLayout(Picture f)
    {
        var mid = new Dictionary<string, PointF>();
        foreach (var b in Read(f, f.W < 1600 ? 3 : 2))
        {
            var t = b.Text.ToLowerInvariant().Replace("lvs", "ivs").Replace("1vs", "ivs");
            foreach (var k in new[] { "ivs", "nature", "ability" }) if (t.StartsWith(k) && t.Length < 10) mid[k] = new PointF((float)((b.X + b.W / 2) * f.W), (float)((b.Y + b.H / 2) * f.H));
        }
        if (Environment.GetEnvironmentVariable("BREEDER_DEBUG") != null) Console.Error.WriteLine("labels " + string.Join(" ", mid.Select(m => m.Key + m.Value)));
        if (!mid.ContainsKey("ivs") || !(mid.ContainsKey("nature") || mid.ContainsKey("ability"))) return null;
        double p = mid.ContainsKey("nature") ? (mid["nature"].Y - mid["ivs"].Y) / 2 : (mid["ability"].Y - mid["ivs"].Y) / 3;
        return p > 8 ? new Layout { X = mid["ivs"].X, Y = mid["ivs"].Y, P = p } : null;
    }

    static double Frames(string path, double every, Func<Picture, double, bool> body)
    {
        var attr = new MediaAttributes(1);
        attr.Set(new Guid("fb394f3d-ccf1-42ee-bbb3-f9b845d5681d"), 1);        // let Windows convert the colours
        using (var reader = new SourceReader(path, attr))
        {
            reader.SetStreamSelection(SourceReaderIndex.AllStreams, false);
            reader.SetStreamSelection(SourceReaderIndex.FirstVideoStream, true);
            using (var t = new MediaType()) { t.Set(MediaTypeAttributeKeys.MajorType, MediaTypeGuids.Video); t.Set(MediaTypeAttributeKeys.Subtype, VideoFormatGuids.Rgb32); reader.SetCurrentMediaType(SourceReaderIndex.FirstVideoStream, t); }
            int w = 0, h = 0, stride = 0; double length = 0;
            Action shape = () =>
            {
                using (var now = reader.GetCurrentMediaType(SourceReaderIndex.FirstVideoStream))
                {
                    long size = now.Get(MediaTypeAttributeKeys.FrameSize); w = (int)(size >> 32); h = (int)(size & 0xffffffff);
                    try { stride = now.Get(MediaTypeAttributeKeys.DefaultStride); } catch (SharpDX.SharpDXException) { stride = w * 4; }
                }
            };
            shape();
            try { object v = reader.GetPresentationAttribute(SourceReaderIndex.MediaSource, PresentationDescriptionAttributeKeys.Duration.Guid); if (v is SharpDX.Win32.Variant) v = ((SharpDX.Win32.Variant)v).Value; length = Convert.ToInt64(v) / 1e7; } catch (Exception e) { Console.Error.WriteLine("no length: " + e.Message); }
            if (body == null) return length;
            double next = 0; Picture f = null;
            while (true)
            {
                int index; SourceReaderFlags flags; long time;
                using (var sample = reader.ReadSample(SourceReaderIndex.FirstVideoStream, SourceReaderControlFlags.None, out index, out flags, out time))
                {
                    if ((flags & SourceReaderFlags.Currentmediatypechanged) != 0) shape();
                    if ((flags & SourceReaderFlags.Endofstream) != 0) return length;
                    if (sample == null || time / 1e7 < next) continue;
                    if (every > 0) next = time / 1e7 + every;
                    if (f == null || f.W != w || f.H != h) f = new Picture { W = w, H = h, D = new byte[w * h * 4] };      // reused: everything kept is a copy
                    using (var buffer = sample.ConvertToContiguousBuffer())
                    {
                        int max, len; var at = buffer.Lock(out max, out len);
                        int step = Math.Abs(stride);
                        for (int y = 0; y < h && (y + 1) * step <= len; y++) Marshal.Copy(at + (stride < 0 ? h - 1 - y : y) * step, f.D, y * w * 4, w * 4);
                        buffer.Unlock();
                    }
                    if (!body(f, time / 1e7)) return length;
                }
            }
        }
    }

    /// Brightness of a region, thinned out, to notice when it changes.
    static byte[] Look(Picture f, RectangleF q)
    {
        var v = new List<byte>(); int step = Math.Max(1, (int)(L.P / 26)), r, g, b;
        for (int y = (int)q.Top; y < (int)q.Bottom; y += step) for (int x = (int)q.Left; x < (int)q.Right; x += step) { f.Rgb(x, y, out r, out g, out b); v.Add((byte)((r + 2 * g + b) / 4)); }
        return v.ToArray();
    }
    static bool Changed(byte[] a, byte[] b)
    {
        if (a.Length != b.Length) return true;
        int n = 0;
        for (int i = 0; i < a.Length; i++) if (Math.Abs(a[i] - b[i]) > 45 && ++n > 6) return true;
        return false;
    }
    /// The slot with the blue outline. Tries the last one first, since it rarely moves between frames.
    static int Selected(Picture f, int last)
    {
        int best = 6, at = -1;
        for (int j = last >= 0 ? -1 : 0; j < 60; j++)
        {
            int i = j < 0 ? last : j, n = 0; double mx, my; L.Cell(i / 10, i % 10, out mx, out my);
            for (int s = 0; s <= 16; s++) for (int side = 0; side < 4; side++)
            {
                double k = -0.8 + 0.1 * s, ex = side < 2 ? k : side == 2 ? -1.03 : 1.03, ey = side == 0 ? -0.88 : side == 1 ? 0.88 : k; bool hit = false;
                for (int e = 0; e <= 16 && !hit; e++)
                {
                    double d = -0.16 + 0.02 * e; int R, G, B;
                    f.Rgb((int)(mx + (ex + (side > 1 ? d : 0)) * L.P), (int)(my + (ey + (side > 1 ? 0 : d)) * L.P), out R, out G, out B);
                    hit = B > 110 && B - R > 65 && G > R + 25;
                }
                if (hit) n++;
            }
            if (n > best) { best = n; at = i; }
            if (n > 60) break;
        }
        return best > 30 ? at : -1;
    }
    /// "1" for each slot that holds something: the level number is white, bottom right.
    static string Occupied(Picture f)
    {
        var s = new StringBuilder();
        for (int i = 0; i < 60; i++)
        {
            double mx, my; int n = 0, R, G, B; L.Cell(i / 10, i % 10, out mx, out my);
            for (int y = 0; y <= 16; y++) for (int x = 0; x <= 25; x++) { f.Rgb((int)(mx + (0.2 + 0.03 * x) * L.P), (int)(my + (0.35 + 0.03 * y) * L.P), out R, out G, out B); if (Math.Min(R, Math.Min(G, B)) > 190) n++; }
            s.Append(n > 5 ? '1' : '0');
        }
        return s.ToString();
    }
    /// The Alpha or shiny sign in the panel's top-left corner. See ocr.swift for why it looks no further.
    static void Corner(Picture f, out int red, out int gold)
    {
        int nr = 0, ng = 0, unit = (int)(L.P * L.P);
        Action<double, double> count = (x0, x1) =>
        {
            var q = L.Rect(x0, -9.9, x1, -8.8); int R, G, B;
            for (int y = (int)q.Top; y < (int)q.Bottom; y += 2) for (int x = (int)q.Left; x < (int)q.Right; x += 2)
            { f.Rgb(x, y, out R, out G, out B); if (R > 140 && G < 90 && B < 90 && x1 < 0.5) nr++; if (R > 190 && G > 150 && B < 110) ng++; }
        };
        count(-1.2, 0.1);
        if (nr * 1000 / unit >= 24) count(0.1, 0.9);
        red = nr * 1000 / unit; gold = ng * 1000 / unit;
    }

    static readonly Regex six = new Regex(@"^\d+(/\d+){5}$");
    static int Sixes(List<Box> b) { return b.Count(x => six.IsMatch(x.Text.Replace(" ", ""))); }
    static readonly SemaphoreSlim room = new SemaphoreSlim(24), lanes = new SemaphoreSlim(Math.Max(2, Math.Min(6, Environment.ProcessorCount - 1)));
    static readonly List<Task> work = new List<Task>();
    static int index;

    static void Finish(Shot s, string dir)
    {
        int i = index++; room.Wait();
        work.Add(Task.Run(() =>
        {
            lanes.Wait();
            try
            {
                double fit = Math.Max(1, 100 / L.P);
                var boxes = s.Panel == null ? new List<Box>() : Read(s.Panel, fit);
                // Stats, IVs and EVs should each give six numbers. If one doesn't, another size usually reads right.
                if (boxes.Count > 5) foreach (var k in new[] { 1.35, 0.8, 1.7, 0.65 }) { if (Sixes(boxes) >= 3) break; var again = Read(s.Panel, fit * k); if (Sixes(again) > Sixes(boxes)) boxes = again; }
                if (boxes.Count > 5) Fill(s.Panel, boxes);
                var title = s.Title == null ? "" : string.Join(" ", Read(s.Title, Math.Max(1, 60 / L.P)).Select(b => b.Text));
                if (boxes.Count > 5 && s.Whole != null) using (var b = s.Whole.ToBitmap()) b.Save(Path.Combine(dir, i.ToString("00000", C) + ".png"), ImageFormat.Png);
                Emit("{\"type\": \"shot\", \"i\": " + i + ", \"t0\": " + N(s.T0) + ", \"t1\": " + N(s.T1) + ", \"n\": " + s.N + ", \"cell\": " + s.Cell + ", \"occ\": " + Q(s.Occ) +
                    ", \"red\": " + s.Red + ", \"gold\": " + s.Gold + ", \"title\": " + Q(title) + ", \"boxes\": " + Json(boxes) + "}");
            }
            finally { lanes.Release(); room.Release(); }
        }));
    }

    static void Video(string path, string dir)
    {
        MediaManager.Startup(); var clock = System.Diagnostics.Stopwatch.StartNew();
        double length = 0;
        try { length = Frames(path, 0, null); Frames(path, 0.7, (f, t) => { L = FindLayout(f); return L == null; }); }
        catch (SharpDX.SharpDXException e) { Fail("Windows can't open that video. Record it as an MP4, or try another recording. (" + e.ResultCode + ")"); }
        if (L == null) { Emit("{\"type\": \"end\", \"found\": false}"); return; }
        if (Environment.GetEnvironmentVariable("BREEDER_DEBUG") != null) Console.Error.WriteLine("layout " + N(L.X) + " " + N(L.Y) + " " + N(L.P) + " length " + N(length));
        Shot cur = null; byte[] lastText = null, lastTitle = null; int tick = 0;
        Frames(path, 0, (f, t) =>
        {
            byte[] text = Look(f, L.Rect(1.1, -1.5, 7.9, 9.4)), title = Look(f, L.Title); int cell = Selected(f, cur == null ? -1 : cur.Cell);
            if (cur != null && cur.Cell == cell && !Changed(lastText, text) && !Changed(lastTitle, title))
            {
                cur.T1 = t; cur.N++;
                // Compression sharpens a still picture over the first frames, so keep a slightly later one.
                if (cur.N == 2 || cur.N == 4 || cur.N == 8) { cur.Panel = f.Crop(L.Panel); cur.Whole = f.Crop(L.Whole); Corner(f, out cur.Red, out cur.Gold); }
            }
            else
            {
                if (cur != null) Finish(cur, dir);
                cur = new Shot { Panel = f.Crop(L.Panel), Whole = f.Crop(L.Whole), Title = f.Crop(L.Title), Cell = cell, Occ = Occupied(f), T0 = t, T1 = t, N = 1 };
                Corner(f, out cur.Red, out cur.Gold); lastText = text; lastTitle = title;
            }
            if (++tick % 60 == 0) Emit("{\"type\": \"progress\", \"at\": " + N(t) + ", \"of\": " + N(length) + "}");
            return true;
        });
        if (cur != null) Finish(cur, dir);
        if (Environment.GetEnvironmentVariable("BREEDER_DEBUG") != null) Console.Error.WriteLine("frames " + tick + " watched in " + clock.ElapsedMilliseconds / 1000 + " s");
        Task.WaitAll(work.ToArray());
        if (Environment.GetEnvironmentVariable("BREEDER_DEBUG") != null) Console.Error.WriteLine("rows read again " + again);
        Emit("{\"type\": \"end\", \"found\": true}");
    }

    static void Main(string[] args)
    {
        if (args.Length == 1)
        {
            Picture p = null;
            try { using (var b = new Bitmap(args[0])) p = Picture.From(b); } catch (Exception) { Fail("not a readable image"); }
            Emit(Json(Read(p, p.W < 1600 ? 3 : 2)));
        }
        else if (args.Length == 3 && args[0] == "--video") Video(args[1], args[2]);
        else Fail("usage");
    }
}
