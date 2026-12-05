using System.Net;
using System.Text;
using System.Text.Json;

namespace Maruichi.Mock
{
    /// <summary>テスト用のまるいち物産のモック。同じプロセスの中で立てる。</summary>
    public class MockServer : IDisposable
    {
        private readonly HttpListener _listener = new();
        private readonly List<(string Code, string Name, int Stock)> _items = new();
        private int _tokenSerial;
        private string _validToken = "";

        public int Port { get; }
        public int ItemRequests { get; private set; }
        public int TokenRequests { get; private set; }
        /// <summary>この回数の照会のあとにトークンを 1 回失効させる（0 は失効させない）。</summary>
        public int ExpireTokenAfter { get; set; }
        /// <summary>true のあいだは 503 を返す。</summary>
        public bool Unavailable { get; set; }

        public MockServer(int port, int itemCount)
        {
            Port = port;
            for (var i = 1; i <= itemCount; i++)
            {
                _items.Add(($"MB-{i:D5}", $"商品 {i}", i % 7 == 0 ? 0 : i * 3));
            }
            _listener.Prefixes.Add($"http://127.0.0.1:{port}/");
            _listener.Start();
            new Thread(Loop) { IsBackground = true }.Start();
        }

        public string Url => $"http://127.0.0.1:{Port}";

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
                Handle(context);
            }
        }

        private void Handle(HttpListenerContext context)
        {
            var path = context.Request.Url!.AbsolutePath;
            if (Unavailable)
            {
                Write(context, 503, "{\"error\": \"service_unavailable\"}");
            }
            else if (context.Request.HttpMethod == "POST" && path == "/v1/auth/token")
            {
                TokenRequests++;
                using var reader = new StreamReader(context.Request.InputStream, Encoding.UTF8);
                var body = JsonDocument.Parse(reader.ReadToEnd()).RootElement;
                if (body.GetProperty("client_id").GetString() != "test-id" || body.GetProperty("client_secret").GetString() != "test-secret")
                {
                    Write(context, 401, "{\"error\": \"invalid_client\"}");
                    return;
                }
                _validToken = "token-" + (++_tokenSerial);
                Write(context, 200, JsonSerializer.Serialize(new { access_token = _validToken, token_type = "Bearer", expires_in = 30 }));
            }
            else if (context.Request.HttpMethod == "GET" && path == "/v1/items")
            {
                ItemRequests++;
                if (context.Request.Headers["Authorization"] != "Bearer " + _validToken)
                {
                    Write(context, 401, "{\"error\": \"token_expired\"}");
                    return;
                }
                if (ExpireTokenAfter > 0 && ItemRequests == ExpireTokenAfter)
                {
                    _validToken = "";
                    Write(context, 401, "{\"error\": \"token_expired\"}");
                    return;
                }
                var page = int.Parse(context.Request.QueryString["page"] ?? "1");
                var perPage = int.Parse(context.Request.QueryString["per_page"] ?? "20");
                var slice = _items.Skip((page - 1) * perPage).Take(perPage).Select(i => new { code = i.Code, name = i.Name, stock = i.Stock });
                Write(context, 200, JsonSerializer.Serialize(new { items = slice, page, per_page = perPage, total = _items.Count }));
            }
            else
            {
                Write(context, 404, "{\"error\": \"not_found\"}");
            }
        }

        private static void Write(HttpListenerContext context, int status, string body)
        {
            var bytes = Encoding.UTF8.GetBytes(body);
            context.Response.StatusCode = status;
            context.Response.ContentType = "application/json";
            context.Response.OutputStream.Write(bytes, 0, bytes.Length);
            context.Response.Close();
        }

        public void Dispose() => _listener.Stop();
    }
}
