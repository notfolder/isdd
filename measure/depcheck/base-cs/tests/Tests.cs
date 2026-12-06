using Maruichi;
using Maruichi.Mock;
using StockApp;

/// <summary>単体テストと結合テスト。外部のパッケージを使わず、失敗した数を終了コードで返す。</summary>
public static class Tests
{
    private static int _failed;
    private static int _port = 19100 + (Environment.ProcessId % 500);

    private static void Check(bool condition, string name)
    {
        Console.WriteLine((condition ? "ok   " : "FAIL ") + name);
        if (!condition)
        {
            _failed++;
        }
    }

    private static string TempDir() => Directory.CreateTempSubdirectory("stockapp-test").FullName;

    public static int Main()
    {
        ClientFetchesTokenAndPage();
        SyncStoresAllPages();
        SyncRefreshesExpiredToken();
        SyncRecordsFailureAndKeepsOldItems();
        StoreReturnsItemsInCodeOrder();
        Console.WriteLine(_failed == 0 ? "all tests passed" : $"{_failed} test(s) failed");
        return _failed == 0 ? 0 : 1;
    }

    private static void ClientFetchesTokenAndPage()
    {
        using var mock = new MockServer(_port++, 45);
        var client = new MaruichiClient(mock.Url, "test-id", "test-secret");
        var page = client.FetchItemsPage(client.FetchToken(), 2, 20);
        Check(page.Items.Count == 20 && page.Items[0].Code == "MB-00021" && page.Total == 45, "連携ライブラリが 2 ページ目を取る");
        var bad = new MaruichiClient(mock.Url, "test-id", "wrong");
        try
        {
            bad.FetchToken();
            Check(false, "資格情報が違うと失敗する");
        }
        catch (MaruichiApiException e)
        {
            Check(e.Reason == "auth", "資格情報が違うと失敗する");
        }
    }

    private static void SyncStoresAllPages()
    {
        using var mock = new MockServer(_port++, 45);
        var store = new ItemStore(TempDir());
        var sync = new SyncService(new MaruichiClient(mock.Url, "test-id", "test-secret"), store, 0);
        sync.RunSync();
        Check(store.ListItems().Count == 45, "全ページの商品を保存する");
        Check(mock.ItemRequests == 3, "45 件を 20 件ずつ 3 回で取る");
        Check(store.ReadStatus(false).LastSuccessAt != null, "成功の時刻を残す");
    }

    private static void SyncRefreshesExpiredToken()
    {
        using var mock = new MockServer(_port++, 45) { ExpireTokenAfter = 2 };
        var store = new ItemStore(TempDir());
        var sync = new SyncService(new MaruichiClient(mock.Url, "test-id", "test-secret"), store, 0);
        sync.RunSync();
        Check(store.ListItems().Count == 45 && mock.TokenRequests == 2, "トークンが失効したら取り直して続ける");
    }

    private static void SyncRecordsFailureAndKeepsOldItems()
    {
        using var mock = new MockServer(_port++, 5);
        var store = new ItemStore(TempDir());
        var sync = new SyncService(new MaruichiClient(mock.Url, "test-id", "test-secret"), store, 0);
        sync.RunSync();
        mock.Unavailable = true;
        sync.RunSync();
        var status = store.ReadStatus(false);
        Check(store.ListItems().Count == 5 && status.LastFailureReason == "unavailable", "失敗したら理由を残し、前の商品を残す");
    }

    private static void StoreReturnsItemsInCodeOrder()
    {
        var store = new ItemStore(TempDir());
        store.ReplaceItems(new[] { new Item("MB-00002", "b", 1), new Item("MB-00001", "a", 0) }, DateTime.Now);
        Check(store.ListItems()[0].Code == "MB-00001", "商品コードの順に返す");
    }
}
