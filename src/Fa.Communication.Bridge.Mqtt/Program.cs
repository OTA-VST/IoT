using System;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Fa.Communication;
using Fa.Communication.Abstractions;
using Fa.Communication.Mqtt;

namespace Fa.Communication.Bridge.Mqtt
{
    /// <summary>
    /// Modbus → MQTT ブリッジの常駐ホスト。
    /// 既存の <see cref="ModbusAdapters"/> で生成した Master が収集したタグ値を、
    /// <see cref="MqttTagPublisher"/> 経由で MQTT ブローカへ送出し、NiFi(ConsumeMQTT) へ流す。
    ///
    /// 使い方:
    ///   実機:  Fa.Communication.Bridge.Mqtt            （device-config.json の機器を読む）
    ///   検証:  Fa.Communication.Bridge.Mqtt --demo     （PC内に疑似 Slave を立てて値を流す）
    ///
    /// MQTT 接続は環境変数で上書き可（MQTT_HOST 等。既定 localhost:1883）。
    /// </summary>
    internal static class Program
    {
        private static async Task<int> Main(string[] args)
        {
            Console.OutputEncoding = System.Text.Encoding.UTF8;
            bool demo = Array.Exists(args, a => string.Equals(a, "--demo", StringComparison.OrdinalIgnoreCase));

            var logger = new ConsoleAdapterLogger();
            string configPath = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "device-config.json");
            DeviceConfig config = ModbusAdapters.LoadConfig(configPath);
            MqttPublisherOptions mqttOptions = MqttPublisherOptions.FromEnvironment();

            Console.WriteLine("=== Fa.Communication → MQTT ブリッジ ===");
            Console.WriteLine($"Modbus : {config.Host}:{config.Port} UnitId={config.UnitId} " +
                              $"PollInterval={config.PollInterval.TotalMilliseconds:0}ms タグ数={config.Tags.Count}");
            Console.WriteLine($"MQTT   : {mqttOptions.Host}:{mqttOptions.Port} " +
                              $"topic={mqttOptions.TopicPrefix}/{mqttOptions.DeviceId}/<tagId> qos={mqttOptions.Qos}");
            Console.WriteLine($"モード : {(demo ? "demo（疑似Slave同居）" : "実機Master")}");
            Console.WriteLine();

            using (var cts = new CancellationTokenSource())
            {
                Console.CancelKeyPress += (s, e) =>
                {
                    e.Cancel = true;   // 即時killせず後始末する
                    cts.Cancel();
                };

                IFieldDeviceServer slave = null;
                using (var publisher = new MqttTagPublisher(mqttOptions, logger))
                using (IFieldDeviceAdapter master = ModbusAdapters.CreateMaster(config, logger))
                {
                    try
                    {
                        await publisher.StartAsync(cts.Token);

                        // demo モード: 実機が無くても検証できるよう、同一プロセスに疑似 Slave を立てる。
                        if (demo)
                        {
                            slave = ModbusAdapters.CreateSlave(config, logger);
                            await slave.StartAsync(cts.Token);
                            SeedSlave(slave, config);
                        }

                        // 収集した値を MQTT へ自動送出（購読）。ログにも出す。
                        master.TagValueChanged += (s, e) =>
                            Console.WriteLine($"→ publish {mqttOptions.TopicPrefix}/{mqttOptions.DeviceId}/{e.Value.TagId} " +
                                              $"= {e.Value.Value} ({e.Value.Quality})");
                        publisher.Attach(master);

                        await master.StartAsync(cts.Token);
                        Console.WriteLine("稼働中。Ctrl+C で停止します。");
                        Console.WriteLine();

                        // demo モードでは疑似機器の値を周期的に動かして telemetry を発生させる。
                        Task demoTask = demo ? RunDemoSignalAsync(slave, cts.Token) : Task.CompletedTask;

                        await WaitForCancellationAsync(cts.Token);
                        await demoTask;
                    }
                    catch (OperationCanceledException)
                    {
                        // 正常停止
                    }
                    catch (Exception ex)
                    {
                        logger.Log(AdapterLogLevel.Error, "ブリッジ異常終了", ex);
                        return 1;
                    }
                    finally
                    {
                        Console.WriteLine();
                        Console.WriteLine("停止処理中...");
                        try { await master.StopAsync(); } catch { /* best-effort */ }
                        try { await publisher.StopAsync(); } catch { /* best-effort */ }
                        if (slave != null)
                        {
                            try { await slave.StopAsync(); } catch { /* best-effort */ }
                            slave.Dispose();
                        }
                        Console.WriteLine("停止しました。");
                    }
                }
            }

            return 0;
        }

        /// <summary>疑似 Slave の初期値を、設定タグの型に応じて置く。</summary>
        private static void SeedSlave(IFieldDeviceServer slave, DeviceConfig config)
        {
            foreach (TagDefinition tag in config.Tags)
            {
                object initial = tag.ValueType == ModbusValueType.Bool ? (object)false : 20.0;
                slave.SetTagValue(tag.TagId, initial);
            }
        }

        /// <summary>
        /// demo 用の疑似信号生成。数値タグは滑らかに増減、Bool タグは一定周期でトグルし、
        /// Master のポーリング＋不感帯を通して自然な telemetry を発生させる。
        /// </summary>
        private static async Task RunDemoSignalAsync(IFieldDeviceServer slave, CancellationToken token)
        {
            var rnd = new Random();
            double t = 0;
            bool coil = false;
            try
            {
                while (!token.IsCancellationRequested)
                {
                    await Task.Delay(1000, token);
                    t += 1;
                    double temperature = 25.0 + 5.0 * Math.Sin(t / 5.0) + rnd.NextDouble();
                    coil = !coil;

                    // device-config.json 既定の Temperature / Running を想定（無いタグは無視される）。
                    TrySet(slave, "Temperature", Math.Round(temperature, 2));
                    TrySet(slave, "Running", coil);
                }
            }
            catch (OperationCanceledException)
            {
                // 正常停止
            }
        }

        private static void TrySet(IFieldDeviceServer slave, string tagId, object value)
        {
            try { slave.SetTagValue(tagId, value); }
            catch { /* 設定に無いタグは無視 */ }
        }

        private static async Task WaitForCancellationAsync(CancellationToken token)
        {
            var tcs = new TaskCompletionSource<bool>();
            using (token.Register(() => tcs.TrySetResult(true)))
            {
                await tcs.Task;
            }
        }
    }
}
