using System;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Fa.Communication.Abstractions;
using Fa.Communication.Configuration;
using Fa.Communication.Modbus;

namespace Fa.Communication.Host.Sample
{
    /// <summary>
    /// 動作確認用ホスト（Phase 4）。
    /// 設定ファイルから <see cref="DeviceConfig"/> を読み込み、in-process スレーブと
    /// マスタをループバック接続して、不感帯付きの変化通知を実演する。
    /// </summary>
    internal static class Program
    {
        private static async Task Main()
        {
            Console.OutputEncoding = System.Text.Encoding.UTF8;

            // 1) 設定ファイルから読み込み
            string configPath = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "device-config.json");
            DeviceConfig config = DeviceConfigLoader.Load(configPath);

            Console.WriteLine("=== Fa.Communication デモ (Phase 4: 設定/通知) ===");
            Console.WriteLine($"設定: {config.Host}:{config.Port} UnitId={config.UnitId} PollInterval={config.PollInterval.TotalMilliseconds:0}ms タグ数={config.Tags.Count}");
            foreach (var t in config.Tags)
                Console.WriteLine($"  - {t.TagId}: {t.ObjectType}[{t.Address}] {t.ValueType} x{t.Scale} deadband={t.Deadband} ({t.Access})");
            Console.WriteLine();

            // 2) スレーブ（疑似機器）を起動し初期値を公開
            using (var slave = new ModbusSlaveAdapter(config))
            using (var master = new ModbusMasterAdapter(config, new NModbusTcpMasterChannel(config.Host, config.Port, config.Timeout)))
            {
                await slave.StartAsync(CancellationToken.None);
                slave.SetTagValue("Temperature", 20.0);
                slave.SetTagValue("Running", false);

                // 3) マスタ側で変化通知を購読
                master.TagValueChanged += (s, e) =>
                    Console.WriteLine($"[通知] {e.Value.TagId} = {e.Value.Value}  ({e.Value.TimestampUtc:HH:mm:ss.fff})");

                await master.StartAsync(CancellationToken.None);
                await Task.Delay(300); // 初期値の通知

                Console.WriteLine("-- 微小変化 (20.0→20.1, 不感帯0.2以下 → 通知されない) --");
                slave.SetTagValue("Temperature", 20.1);
                await Task.Delay(400);

                Console.WriteLine("-- 有意変化 (20.1→25.0 → 通知される) --");
                slave.SetTagValue("Temperature", 25.0);
                await Task.Delay(400);

                Console.WriteLine("-- コイル変化 (false→true → 通知される) --");
                slave.SetTagValue("Running", true);
                await Task.Delay(400);

                await master.StopAsync();
                await slave.StopAsync();
            }

            Console.WriteLine();
            Console.WriteLine("完了");
        }
    }
}
