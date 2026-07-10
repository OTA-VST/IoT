using Fa.Communication.Abstractions;
using Fa.Communication.Configuration;
using Fa.Communication.Modbus;

namespace Fa.Communication
{
    /// <summary>
    /// One.sln 向けの統合ファサード。設定から Master/Slave アダプタを生成する単一の入口。
    /// 呼び出し側は本クラスと <c>Fa.Communication.Abstractions</c> の I/F のみを知ればよい。
    /// </summary>
    /// <example>
    /// <code>
    /// var config = ModbusAdapters.LoadConfig("device-config.json");
    /// using IFieldDeviceAdapter master = ModbusAdapters.CreateMaster(config);
    /// master.TagValueChanged += (s, e) => Console.WriteLine(e.Value);
    /// await master.StartAsync(CancellationToken.None);
    /// </code>
    /// </example>
    public static class ModbusAdapters
    {
        /// <summary>設定ファイル(JSON)を読み込む。</summary>
        public static DeviceConfig LoadConfig(string path) => DeviceConfigLoader.Load(path);

        /// <summary>設定から Modbus TCP マスタ・アダプタを生成する。</summary>
        public static IFieldDeviceAdapter CreateMaster(DeviceConfig config, IAdapterLogger logger = null)
        {
            var channel = new NModbusTcpMasterChannel(config.Host, config.Port, config.Timeout);
            return new ModbusMasterAdapter(config, channel, logger);
        }

        /// <summary>設定から Modbus TCP スレーブ・サーバを生成する。</summary>
        public static IFieldDeviceServer CreateSlave(DeviceConfig config, IAdapterLogger logger = null)
            => new ModbusSlaveAdapter(config, logger);

        /// <summary>設定ファイルパスから直接マスタ・アダプタを生成する。</summary>
        public static IFieldDeviceAdapter CreateMasterFromFile(string path, IAdapterLogger logger = null)
            => CreateMaster(LoadConfig(path), logger);

        /// <summary>設定ファイルパスから直接スレーブ・サーバを生成する。</summary>
        public static IFieldDeviceServer CreateSlaveFromFile(string path, IAdapterLogger logger = null)
            => CreateSlave(LoadConfig(path), logger);
    }
}
