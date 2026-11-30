using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using OpenCode.DesktopReview;

internal static class WinFormsReviewKeysTest
{
    [STAThread]
    private static void Main(string[] args)
    {
        string directory = args[0];
        string marker = Path.Combine(directory, "recording.active");
        string log = Path.Combine(directory, "keys.ndjson");
        using (var target = new Form())
        using (var other = new Form())
        using (var field = new TextBox { Parent = target })
        using (var capture = new WinFormsReviewKeys(target, directory))
        {
            // Create the parent before the child so WinForms doesn't park the child's HWND.
            var targetHandle = target.Handle;
            var fieldHandle = field.Handle;
            Deliver(fieldHandle, Keys.Enter); // Before the take.
            using (var recorder = Process.Start(new ProcessStartInfo("ping.exe", "-t 127.0.0.1") {
                UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true
            }))
            using (var controller = Process.GetCurrentProcess())
            {
                try
                {
                    WriteLease(marker, recorder, controller, Stopwatch.GetTimestamp() - Stopwatch.Frequency, targetHandle);
                    Deliver(fieldHandle, Keys.Delete); // Expired lease, even with live processes.
                    long until = Stopwatch.GetTimestamp() + Stopwatch.Frequency * 2;
                    WriteLease(marker, recorder, controller, until, other.Handle);
                    Deliver(fieldHandle, Keys.Enter); // Configured form differs from the recorded HWND.
                    WriteLease(marker, recorder, controller, until, targetHandle);
                    Deliver(other.Handle, Keys.Escape); // Separate window, same UI thread.
                    Deliver(fieldHandle, Keys.A); // Printable characters must not be logged.
                    Deliver(fieldHandle, Keys.Tab);
                    DeliverWithControl(fieldHandle, Keys.V);
                    while (Stopwatch.GetTimestamp() < until) Thread.Sleep(10);
                    Deliver(fieldHandle, Keys.Delete);
                    WriteLease(marker, recorder, controller, Stopwatch.GetTimestamp() + Stopwatch.Frequency * 2, targetHandle);
                    Deliver(fieldHandle, Keys.Escape); // An expired session cannot reopen.
                }
                finally
                {
                    if (!recorder.HasExited) recorder.Kill();
                    recorder.WaitForExit();
                }
            }
            Deliver(fieldHandle, Keys.Up); // Expired session, even with the marker still present.
            File.Delete(marker);
            Deliver(field.Handle, Keys.Back); // After the take.
            capture.Dispose();
        }
        string[] lines = File.ReadAllLines(log);
        if (lines.Length != 2 || !lines[0].EndsWith(",\"key\":\"Tab\"}", StringComparison.Ordinal) ||
            !lines[1].EndsWith(",\"key\":\"Ctrl+V\"}", StringComparison.Ordinal))
            throw new InvalidOperationException("Expected only the in-scope Tab and Ctrl+V messages during the take.");
        Console.WriteLine("WinForms key evidence: active, scoped, allowlisted, and non-consuming.");
    }

    private static void WriteLease(string path, Process recorder, Process controller, long deadline, IntPtr hwnd)
    {
        File.WriteAllText(path, string.Format(CultureInfo.InvariantCulture, "{0},{1},{2},{3},{4},{5}",
            recorder.Id, recorder.StartTime.ToUniversalTime().ToFileTimeUtc(),
            controller.Id, controller.StartTime.ToUniversalTime().ToFileTimeUtc(), deadline, hwnd.ToInt64()));
    }

    [DllImport("user32.dll")]
    private static extern bool GetKeyboardState(byte[] state);

    [DllImport("user32.dll")]
    private static extern bool SetKeyboardState(byte[] state);

    private static void DeliverWithControl(IntPtr target, Keys key)
    {
        // Change only this test thread's keyboard state; do not generate desktop input.
        var saved = new byte[256];
        if (!GetKeyboardState(saved)) throw new InvalidOperationException("Could not read thread keyboard state.");
        var controlDown = new byte[256];
        controlDown[(int)Keys.ControlKey] = 128;
        if (!SetKeyboardState(controlDown)) throw new InvalidOperationException("Could not set thread keyboard state.");
        try { Deliver(target, key); }
        finally { SetKeyboardState(saved); }
    }

    private static void Deliver(IntPtr target, Keys key)
    {
        var message = Message.Create(target, 0x0100, new IntPtr((int)key), IntPtr.Zero);
        if (Application.FilterMessage(ref message))
            throw new InvalidOperationException("The review filter consumed an input message.");
    }
}
