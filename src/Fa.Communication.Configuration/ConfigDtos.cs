using System.Collections.Generic;
using Fa.Communication.Abstractions;

namespace Fa.Communication.Configuration
{
    /// <summary>
    /// 設定ファイル(JSON)のシリアライズ用 DTO。
    /// ドメインモデル（<see cref="DeviceConfig"/>）とシリアライズ形式を分離するために用いる。
    /// </summary>
    public sealed class DeviceConfigDto
    {
        public string Host { get; set; } = "127.0.0.1";
        public int Port { get; set; } = 502;
        public byte UnitId { get; set; } = 1;
        public int PollIntervalMs { get; set; } = 1000;
        public int TimeoutMs { get; set; } = 3000;
        public int RetryCount { get; set; } = 3;
        public List<TagDto> Tags { get; set; } = new List<TagDto>();
    }

    /// <summary>タグ定義の DTO。列挙は文字列で表現する。</summary>
    public sealed class TagDto
    {
        public string TagId { get; set; }
        public ModbusObjectType ObjectType { get; set; }
        public ushort Address { get; set; }
        public ModbusValueType ValueType { get; set; } = ModbusValueType.UInt16;
        public WordOrder WordOrder { get; set; } = WordOrder.BigEndian;
        public double Scale { get; set; } = 1.0;
        public double Offset { get; set; } = 0.0;
        public TagAccess Access { get; set; } = TagAccess.ReadOnly;
        public double Deadband { get; set; } = 0.0;
    }
}
