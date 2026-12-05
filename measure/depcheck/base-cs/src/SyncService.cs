using Maruichi;

namespace StockApp
{
    /// <summary>まるいち物産からの取り込みの処理。API は連携ライブラリ（MaruichiClient）を通して呼ぶ。</summary>
    public class SyncService
    {
        public const int PageSize = 20;
        public const int MaxTokenRefreshes = 3;
        public const int MaxRateLimitWaits = 5;

        private readonly MaruichiClient _client;
        private readonly ItemStore _store;
        private readonly double _minRequestIntervalSeconds;
        private readonly object _lock = new();
        private bool _running;

        public SyncService(MaruichiClient client, ItemStore store, double minRequestIntervalSeconds = 0.6)
        {
            _client = client;
            _store = store;
            _minRequestIntervalSeconds = minRequestIntervalSeconds;
        }

        public bool Running
        {
            get { lock (_lock) { return _running; } }
        }

        /// <summary>取り込みを 1 回行う。もう動いていれば何もしないで false を返す。</summary>
        public bool RunSync()
        {
            lock (_lock)
            {
                if (_running)
                {
                    return false;
                }
                _running = true;
            }
            try
            {
                var items = FetchAllItems();
                _store.ReplaceItems(items, DateTime.Now);
            }
            catch (MaruichiApiException e)
            {
                _store.RecordFailure(e.Reason, DateTime.Now);
            }
            finally
            {
                lock (_lock) { _running = false; }
            }
            return true;
        }

        /// <summary>全ページを順に取る。回数の制限（1 秒あたり 3 回）を超えないよう、要求の間をあける。</summary>
        public List<Item> FetchAllItems()
        {
            var token = _client.FetchToken();
            var items = new List<Item>();
            var page = 1;
            var refreshes = 0;
            var waits = 0;
            while (true)
            {
                SupplierPage result;
                try
                {
                    result = _client.FetchItemsPage(token, page, PageSize);
                }
                catch (MaruichiApiException e) when (e.Reason == "token_expired" && refreshes < MaxTokenRefreshes)
                {
                    refreshes++;
                    token = _client.FetchToken();
                    continue;
                }
                catch (MaruichiApiException e) when (e.Reason == "rate_limited" && waits < MaxRateLimitWaits)
                {
                    waits++;
                    Pause(e.RetryAfterSeconds);
                    continue;
                }
                foreach (var item in result.Items)
                {
                    items.Add(new Item(item.Code, item.Name, item.Stock));
                }
                if (result.Items.Count == 0 || items.Count >= result.Total)
                {
                    return items;
                }
                page++;
                Pause(_minRequestIntervalSeconds);
            }
        }

        private static void Pause(double seconds)
        {
            if (seconds > 0)
            {
                Thread.Sleep(TimeSpan.FromSeconds(seconds));
            }
        }
    }
}
