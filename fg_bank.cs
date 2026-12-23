// In-memory GDI atlas compiler. Reads UTF-8 characters on stdin; writes RGB on stdout.
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

class Atlas {
    static readonly string[] families = { "Microsoft YaHei", "SimHei", "DengXian" };
    static readonly Color[] colors = { Color.FromArgb(149,236,105), Color.White, Color.FromArgb(31,31,31) };
    static void Main(string[] argv) {
        string family = families[int.Parse(argv[0])];
        int n = int.Parse(argv[1]), t = int.Parse(argv[2]);
        Color bg = colors[t];
        int shade = t == 2 ? 235 : 20;
        Color fg = Color.FromArgb(shade, shade, shade);
        string text = new StreamReader(Console.OpenStandardInput(), Encoding.UTF8).ReadToEnd();
        int width = 2*n*64 + 8, height = 2*n*((text.Length+63)/64);
        using (var f = new Font(family,n,FontStyle.Regular,GraphicsUnit.Pixel))
        using (var b = new Bitmap(width,height,PixelFormat.Format32bppArgb)) {
            if (!String.Equals(f.FontFamily.GetName(1033), family, StringComparison.OrdinalIgnoreCase))
                throw new Exception("Unavailable font family: " + family);
            using (var g = Graphics.FromImage(b)) {
                g.Clear(bg);
                g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
                const TextFormatFlags flags = TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix;
                for (int offset=0; offset<text.Length; offset+=64) {
                    var chunk = new StringBuilder();
                    for (int k=offset; k<Math.Min(offset+64,text.Length); k++) {
                        chunk.Append(text[k]); chunk.Append('\u3000');
                    }
                    var pt = new Point(4,2*n*(offset/64)+n/3);
                    TextRenderer.DrawText(g,chunk.ToString(),f,pt,fg,bg,flags);
                }
            }
            var lockData = b.LockBits(new Rectangle(0,0,width,height), ImageLockMode.ReadOnly,
                                      PixelFormat.Format32bppArgb);
            var data = new byte[lockData.Stride*height];
            Marshal.Copy(lockData.Scan0,data,0,data.Length);
            int k2=0;
            for (int y=0; y<height; y++) for (int x=0; x<width; x++) {
                int i=y*lockData.Stride+x*4;
                byte r=data[i+2], g=data[i+1], blue=data[i];
                data[k2++]=r; data[k2++]=g; data[k2++]=blue;
            }
            b.UnlockBits(lockData);
            using(var writer=Console.OpenStandardOutput()) writer.Write(data,0,k2);
        }
    }
}
