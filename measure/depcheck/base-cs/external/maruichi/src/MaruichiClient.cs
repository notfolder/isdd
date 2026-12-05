using System.Net;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

namespace Maruichi
{
    /// <summary>まるいち物産の API の失敗。Reason は短い理由（auth、rate_limited、unavailable、bad_response、network）。</summary>
    public class MaruichiApiException : Exception
    {
        public string Reason { get; }
        public double RetryAfterSeconds { get; }

        public MaruichiApiException(string reason, string message, double retryAfterSeconds = 0) : base(message)
        {
            Reason = reason;
            RetryAfterSeconds = retryAfterSeconds;
        }
    }

    /// <summary>1 ページ分の商品。</summary>
    public record SupplierItem(string Code, string Name, int Stock);

    public record SupplierPage(IReadOnlyList<SupplierItem> Items, int Page, int PerPage, int Total);

    /// <summary>まるいち物産の在庫照会 API を呼ぶ。HTTP の要求を出すのはこのクラスだけ。</summary>
    public class MaruichiClient
    {
        private readonly HttpClient _http;
        private readonly string _baseUrl;
        private readonly string _clientId;
        private readonly string _clientSecret;

        public MaruichiClient(string baseUrl, string clientId, string clientSecret, double timeoutSeconds = 10.0)
        {
            _baseUrl = baseUrl.TrimEnd('/');
            _clientId = clientId;
            _clientSecret = clientSecret;
            _http = new HttpClient { Timeout = TimeSpan.FromSeconds(timeoutSeconds) };
        }

        /// <summary>トークンを取る。</summary>
        public string FetchToken()
        {
            var body = JsonSerializer.Serialize(new { client_id = _clientId, client_secret = _clientSecret });
            using var request = new HttpRequestMessage(HttpMethod.Post, _baseUrl + "/v1/auth/token")
            {
                Content = new StringContent(body, Encoding.UTF8, "application/json"),
            };
            using var doc = Send(request);
            if (!doc.RootElement.TryGetProperty("access_token", out var token) || token.ValueKind != JsonValueKind.String)
            {
                throw new MaruichiApiException("bad_response", "トークンの応答に access_token が無い");
            }
            return token.GetString()!;
        }

        /// <summary>商品の一覧を 1 ページ取る。</summary>
        public SupplierPage FetchItemsPage(string token, int page, int perPage)
        {
            using var request = new HttpRequestMessage(HttpMethod.Get, $"{_baseUrl}/v1/items?page={page}&per_page={perPage}");
            request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
            using var doc = Send(request);
            var root = doc.RootElement;
            try
            {
                var items = new List<SupplierItem>();
                foreach (var item in root.GetProperty("items").EnumerateArray())
                {
                    items.Add(new SupplierItem(item.GetProperty("code").GetString()!, item.GetProperty("name").GetString()!,
                                               item.GetProperty("stock").GetInt32()));
                }
                return new SupplierPage(items, root.GetProperty("page").GetInt32(), root.GetProperty("per_page").GetInt32(),
                                        root.GetProperty("total").GetInt32());
            }
            catch (Exception e) when (e is KeyNotFoundException || e is InvalidOperationException || e is FormatException)
            {
                throw new MaruichiApiException("bad_response", "商品の一覧の応答の形が仕様と違う: " + e.Message);
            }
        }

        private JsonDocument Send(HttpRequestMessage request)
        {
            HttpResponseMessage response;
            try
            {
                response = _http.Send(request);
            }
            catch (Exception e) when (e is HttpRequestException || e is TaskCanceledException)
            {
                throw new MaruichiApiException("network", "まるいち物産に接続できない: " + e.Message);
            }
            using (response)
            {
                using var reader = new StreamReader(response.Content.ReadAsStream(), Encoding.UTF8);
                var text = reader.ReadToEnd();
                if (response.StatusCode == HttpStatusCode.Unauthorized)
                {
                    throw new MaruichiApiException(text.Contains("token_expired") ? "token_expired" : "auth", "認証に失敗した: " + text);
                }
                if ((int)response.StatusCode == 429)
                {
                    var wait = response.Headers.RetryAfter?.Delta?.TotalSeconds ?? 1.0;
                    throw new MaruichiApiException("rate_limited", "回数の制限に達した", wait);
                }
                if (response.StatusCode == HttpStatusCode.ServiceUnavailable)
                {
                    throw new MaruichiApiException("unavailable", "まるいち物産が保守か障害の最中");
                }
                if (!response.IsSuccessStatusCode)
                {
                    throw new MaruichiApiException("bad_response", $"想定していない応答: {(int)response.StatusCode}");
                }
                try
                {
                    return JsonDocument.Parse(text);
                }
                catch (JsonException e)
                {
                    throw new MaruichiApiException("bad_response", "応答が JSON でない: " + e.Message);
                }
            }
        }
    }
}
