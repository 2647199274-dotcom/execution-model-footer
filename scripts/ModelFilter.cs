using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.MemoryMappedFiles;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using Fields = System.Collections.Generic.Dictionary<string, object>;

internal static class ModelFilter
{
    private static readonly JavaScriptSerializer Json = new JavaScriptSerializer {
        MaxJsonLength = 8 * 1024 * 1024, RecursionLimit = 64
    };
    private static readonly Queue<MemoryMappedFile> Recent = new Queue<MemoryMappedFile>();
    private static readonly Regex ResponseId = new Regex(@"\A(?:resp_[A-Za-z0-9_-]{10,160}|[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12})\z");
    private static readonly Regex ModelId = new Regex(@"\A[A-Za-z0-9][A-Za-z0-9._:/+-]{0,199}\z");

    private static object Get(Fields fields, string key)
    {
        object result;
        return fields != null && fields.TryGetValue(key, out result) ? result : null;
    }

    // Only completed server responses can publish a model. Never forward raw diagnostics.
    private static void Observe(string line)
    {
        if (line.IndexOf("response.completed", StringComparison.Ordinal) < 0) return;
        var entry = Json.DeserializeObject(line) as Fields;
        if (Get(entry, "level") as string != "TRACE") return;
        string prefix;
        switch (Get(entry, "target") as string)
        {
            case "tungstenite::protocol": prefix = "Received message "; break;
            case "codex_api::sse::responses": prefix = "SSE event: "; break;
            default: return;
        }
        var message = Get(Get(entry, "fields") as Fields, "message") as string;
        if (message == null || !message.StartsWith(prefix, StringComparison.Ordinal)) return;
        var evt = Json.DeserializeObject(message.Substring(prefix.Length)) as Fields;
        if (Get(evt, "type") as string != "response.completed") return;
        var response = Get(evt, "response") as Fields;
        var id = Get(response, "id") as string;
        var model = Get(response, "model") as string;
        if (id == null || model == null || !ResponseId.IsMatch(id) || !ModelId.IsMatch(model)) return;
        if (Get(response, "status") as string != "completed") return;

        // Page-file backed and never serialized. Closing the final handle removes the entry.
        var security = new MemoryMappedFileSecurity();
        security.SetAccessRuleProtection(true, false);
        security.AddAccessRule(new AccessRule<MemoryMappedFileRights>(
            WindowsIdentity.GetCurrent().User, MemoryMappedFileRights.FullControl, AccessControlType.Allow));
        var mapping = MemoryMappedFile.CreateNew(@"Local\CodexFooter.v1." + id, 256,
            MemoryMappedFileAccess.ReadWrite, MemoryMappedFileOptions.None, security, HandleInheritability.None);
        Recent.Enqueue(mapping);
        using (var view = mapping.CreateViewAccessor())
        {
            var bytes = Encoding.ASCII.GetBytes(model);
            view.WriteArray(1, bytes, 0, bytes.Length);
            view.Write(0, (byte)bytes.Length);
        }
        while (Recent.Count > 256) Recent.Dequeue().Dispose();
    }

    private static int Main(string[] args)
    {
        string cli = Environment.GetEnvironmentVariable("FOOTER_REAL_CODEX");
        if (String.IsNullOrEmpty(cli) || !File.Exists(cli) ||
            !String.Equals(Path.GetFileName(cli), "codex.exe", StringComparison.OrdinalIgnoreCase))
            return 2;
        // Retain the original argument quoting, including TOML and JSON overrides.
        string command = Environment.CommandLine;
        int end = command.StartsWith("\"") ? command.IndexOf('"', 1) + 1 : command.IndexOf(' ');
        var info = new ProcessStartInfo(cli, end < 0 ? "" : command.Substring(end).TrimStart()) {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = true
        };
        var env = info.EnvironmentVariables;
        env.Remove("CODEX_CLI_PATH");
        env.Remove("FOOTER_REAL_CODEX");
        env["CODEX_APP_RUNTIME_CLI_PATH"] = cli;
        bool monitor = Array.IndexOf(args, "app-server") >= 0;
        if (monitor)
        {
            // Keep the diagnostic setting out of commands run by the user's shell tool.
            info.Arguments += " -c shell_environment_policy.set.RUST_LOG=warn";
            info.StandardErrorEncoding = Encoding.UTF8;
            env["RUST_LOG"] = "tungstenite::protocol=trace,tungstenite::protocol::frame=off,codex_api::sse::responses=trace";
            env["LOG_FORMAT"] = "json";
        }
        using (var child = Process.Start(info))
        {
            if (monitor)
            {
                string line;
                while ((line = child.StandardError.ReadLine()) != null)
                {
                    try { Observe(line); }
                    catch (Exception) { /* Drop malformed or duplicate events without echoing their contents. */ }
                }
            }
            else
            {
                child.StandardError.BaseStream.CopyTo(Console.OpenStandardError());
            }
            child.WaitForExit();
            return child.ExitCode;
        }
    }
}
