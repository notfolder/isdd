using System.Text.Json;

namespace StockApp
{
    public record Item(string Code, string Name, int Stock);

    public record SyncStatus(string? LastSuccessAt, string? LastFailureAt, string? LastFailureReason, bool Running);

    /// <summary>取り込んだ商品と、取り込みの結果を JSON のファイルに保存する。</summary>
    public class ItemStore
    {
        private readonly string _path;
        private readonly object _lock = new();

        private class Data
        {
            public List<Item> Items { get; set; } = new();
            public string? LastSuccessAt { get; set; }
            public string? LastFailureAt { get; set; }
            public string? LastFailureReason { get; set; }
        }

        public ItemStore(string dataDir)
        {
            Directory.CreateDirectory(dataDir);
            _path = Path.Combine(dataDir, "items.json");
        }

        /// <summary>商品をまとめて置き換え、成功の時刻を残す。途中で失敗したら前の中身が残る。</summary>
        public void ReplaceItems(IEnumerable<Item> items, DateTime at)
        {
            lock (_lock)
            {
                var data = Load();
                data.Items = items.ToList();
                data.LastSuccessAt = at.ToString("yyyy-MM-dd HH:mm:ss");
                Save(data);
            }
        }

        public void RecordFailure(string reason, DateTime at)
        {
            lock (_lock)
            {
                var data = Load();
                data.LastFailureAt = at.ToString("yyyy-MM-dd HH:mm:ss");
                data.LastFailureReason = reason;
                Save(data);
            }
        }

        public IReadOnlyList<Item> ListItems()
        {
            lock (_lock)
            {
                return Load().Items.OrderBy(i => i.Code, StringComparer.Ordinal).ToList();
            }
        }

        public SyncStatus ReadStatus(bool running)
        {
            lock (_lock)
            {
                var data = Load();
                return new SyncStatus(data.LastSuccessAt, data.LastFailureAt, data.LastFailureReason, running);
            }
        }

        private Data Load()
        {
            if (!File.Exists(_path))
            {
                return new Data();
            }
            return JsonSerializer.Deserialize<Data>(File.ReadAllText(_path)) ?? new Data();
        }

        private void Save(Data data)
        {
            var tmp = _path + ".tmp";
            File.WriteAllText(tmp, JsonSerializer.Serialize(data));
            File.Move(tmp, _path, true);
        }
    }
}
