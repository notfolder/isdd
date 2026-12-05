using System.Net;
using System.Text;
using System.Text.Json;
using Maruichi;

namespace StockApp
{
    /// <summary>HTTP の要求を振り分ける。</summary>
    public class ApiServer
    {
        private readonly HttpListener _listener = new();
        private readonly ItemStore _store;
        private readonly SyncService _sync;
        private readonly string _staticDir;

        public ApiServer(int port, ItemStore store, SyncService sync, string staticDir)
        {
            _store = store;
            _sync = sync;
            _staticDir = staticDir;
            _listener.Prefixes.Add($"http://127.0.0.1:{port}/");
        }

        public void Start()
        {
            _listener.Start();
            new Thread(Loop) { IsBackground = true }.Start();
        }

        public void Stop() => _listener.Stop();

        private void Loop()
        {
            while (_listener.IsListening)
            {
                HttpListenerContext context;
                try
                {
                    context = _listener.GetContext();
                }
                catch (Exception e) when (e is HttpListenerException || e is ObjectDisposedException)
                {
                    return;
                }
                ThreadPool.QueueUserWorkItem(_ => Handle(context));
            }
        }

        private void Handle(HttpListenerContext context)
        {
            var path = context.Request.Url?.AbsolutePath ?? "/";
            var method = context.Request.HttpMethod;
            try
            {
                if (method == "GET" && path == "/")
                {
                    Write(context, 200, "text/html; charset=utf-8", File.ReadAllText(Path.Combine(_staticDir, "index.html")));
                }
                else if (method == "GET" && path == "/api/items")
                {
                    var items = _store.ListItems().Select(i => new { code = i.Code, name = i.Name, stock = i.Stock });
                    Write(context, 200, "application/json", JsonSerializer.Serialize(new { items }));
                }
                else if (method == "GET" && path == "/api/status")
                {
                    var s = _store.ReadStatus(_sync.Running);
                    Write(context, 200, "application/json", JsonSerializer.Serialize(new
                    {
                        last_success_at = s.LastSuccessAt, last_failure_at = s.LastFailureAt,
                        last_failure_reason = s.LastFailureReason, running = s.Running,
                    }));
                }
                else if (method == "POST" && path == "/api/sync")
                {
                    new Thread(() => _sync.RunSync()) { IsBackground = true }.Start();
                    Write(context, 202, "application/json", "{\"started\": true}");
                }
                else
                {
                    Write(context, 404, "application/json", "{\"error\": \"not_found\"}");
                }
            }
            catch (Exception e)
            {
                Write(context, 500, "application/json", JsonSerializer.Serialize(new { error = e.Message }));
            }
        }

        private static void Write(HttpListenerContext context, int status, string contentType, string body)
        {
            var bytes = Encoding.UTF8.GetBytes(body);
            context.Response.StatusCode = status;
            context.Response.ContentType = contentType;
            context.Response.OutputStream.Write(bytes, 0, bytes.Length);
            context.Response.Close();
        }
    }

    public static class Program
    {
        public static void Main()
        {
            string Env(string name, string fallback) => Environment.GetEnvironmentVariable(name) ?? fallback;
            var port = int.Parse(Env("PORT", "8000"));
            var store = new ItemStore(Env("DATA_DIR", "data"));
            var client = new MaruichiClient(Env("SUPPLIER_API_URL", "http://127.0.0.1:9100"),
                                            Env("SUPPLIER_CLIENT_ID", ""), Env("SUPPLIER_CLIENT_SECRET", ""));
            var sync = new SyncService(client, store);
            var server = new ApiServer(port, store, sync, Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "src", "static"));
            server.Start();
            Console.WriteLine($"listening on http://127.0.0.1:{port}/");
            Thread.Sleep(Timeout.Infinite);
        }
    }
}
