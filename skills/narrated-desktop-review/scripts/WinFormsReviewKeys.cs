using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

namespace OpenCode.DesktopReview
{
    // Install on the review window's UI thread and dispose on that same thread.
    public sealed class WinFormsReviewKeys : IMessageFilter, IDisposable
    {
        private const int WmKeyDown = 0x0100;
        private readonly Form window;
        private readonly string activeFile;
        private readonly StreamWriter log;
        private Process recorder;
        private Process controller;
        private long deadline;
        private IntPtr recordedWindow;
        private bool ended;
        private bool disposed;

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool IsChild(IntPtr parent, IntPtr window);

        public WinFormsReviewKeys(Form window, string evidenceDirectory)
        {
            if (window == null) throw new ArgumentNullException("window");
            this.window = window;
            activeFile = Path.Combine(evidenceDirectory, "recording.active");
            log = new StreamWriter(new FileStream(Path.Combine(evidenceDirectory, "keys.ndjson"),
                FileMode.CreateNew, FileAccess.Write, FileShare.Read), new UTF8Encoding(false));
            log.AutoFlush = true;
            Application.AddMessageFilter(this);
        }

        bool IMessageFilter.PreFilterMessage(ref Message message)
        {
            if (disposed || message.Msg != WmKeyDown || message.HWnd == IntPtr.Zero || !window.IsHandleCreated)
                return false;
            if (message.HWnd != window.Handle && !IsChild(window.Handle, message.HWnd))
                return false;

            long virtualKey = message.WParam.ToInt64();
            if (virtualKey < 1 || virtualKey > 255) return false;
            string key = KeyLabel((Keys)virtualKey | Control.ModifierKeys);
            if (key == null) return false;

            try
            {
                if (IsRecording())
                {
                    DateTime now = DateTime.UtcNow;
                    long utcMs = (now.Ticks - new DateTime(1970, 1, 1).Ticks) / TimeSpan.TicksPerMillisecond;
                    log.WriteLine("{{\"utcMs\":{0},\"key\":\"{1}\"}}", utcMs.ToString(CultureInfo.InvariantCulture), key);
                }
            }
            catch (IOException)
            {
                // A failed evidence write must not interrupt the application's input.
                Dispose();
            }
            catch (UnauthorizedAccessException)
            {
                Dispose();
            }
            return false;
        }

        private bool IsRecording()
        {
            if (ended) return false;
            if (!File.Exists(activeFile))
            {
                ended = deadline != 0;
                return false;
            }
            if (deadline == 0)
            {
                try
                {
                    string[] parts = File.ReadAllText(activeFile).Split(',');
                    long until, hwnd;
                    long now = Stopwatch.GetTimestamp();
                    if (parts.Length != 6 || !long.TryParse(parts[4], out until) || until <= now ||
                        until - now > Stopwatch.Frequency * 3600 || !long.TryParse(parts[5], out hwnd) ||
                        hwnd != window.Handle.ToInt64()) return false;
                    if (recorder != null) recorder.Dispose();
                    if (controller != null) controller.Dispose();
                    recorder = null;
                    controller = null;
                    recorder = LiveProcess(parts[0], parts[1]);
                    controller = LiveProcess(parts[2], parts[3]);
                    if (recorder == null || controller == null) return false;
                    recordedWindow = window.Handle;
                    deadline = until;
                }
                catch (ArgumentException) { return false; }
                catch (InvalidOperationException) { return false; }
                catch (Win32Exception) { return false; }
            }
            try
            {
                ended = Stopwatch.GetTimestamp() >= deadline || window.Handle != recordedWindow ||
                    recorder.HasExited || controller.HasExited;
                return !ended;
            }
            catch (InvalidOperationException) { return false; }
            catch (Win32Exception) { return false; }
        }

        private static Process LiveProcess(string id, string created)
        {
            int pid;
            long start;
            if (!int.TryParse(id, out pid) || pid <= 0 || !long.TryParse(created, out start)) return null;
            var process = Process.GetProcessById(pid);
            try
            {
                // Open and retain the handle so a recycled PID cannot keep this take active.
                if (process.Handle != IntPtr.Zero && !process.HasExited &&
                    process.StartTime.ToUniversalTime().ToFileTimeUtc() == start)
                    return process;
            }
            catch
            {
                process.Dispose();
                throw;
            }
            process.Dispose();
            return null;
        }

        private static string KeyLabel(Keys key)
        {
            switch (key)
            {
                case Keys.Tab: return "Tab";
                case Keys.Shift | Keys.Tab: return "Shift+Tab";
                case Keys.Enter: return "Enter";
                case Keys.Escape: return "Escape";
                case Keys.Up: return "Up";
                case Keys.Down: return "Down";
                case Keys.Left: return "Left";
                case Keys.Right: return "Right";
                case Keys.Home: return "Home";
                case Keys.End: return "End";
                case Keys.PageUp: return "PageUp";
                case Keys.PageDown: return "PageDown";
                case Keys.Back: return "Backspace";
                case Keys.Delete: return "Delete";
                case Keys.Control | Keys.C: return "Ctrl+C";
                case Keys.Control | Keys.V: return "Ctrl+V";
                case Keys.Control | Keys.X: return "Ctrl+X";
                default: return null;
            }
        }

        public void Dispose()
        {
            if (disposed) return;
            disposed = true;
            if (recorder != null) recorder.Dispose();
            if (controller != null) controller.Dispose();
            try { log.Dispose(); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            // A disabled filter will pass every message through even if a write failed during dispatch.
            Application.RemoveMessageFilter(this);
        }
    }
}
