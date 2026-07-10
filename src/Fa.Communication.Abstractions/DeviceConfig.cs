using System;
using System.Collections.Generic;

namespace Fa.Communication.Abstractions
{
    /// <summary>Modbus TCP 接続先デバイス1台分の設定。</summary>
    public sealed class DeviceConfig
    {
        /// <summary>ホスト名または IP アドレス。</summary>
        public string Host { get; set; } = "127.0.0.1";

        /// <summary>TCP ポート（Modbus 標準は 502）。</summary>
        public int Port { get; set; } = 502;

        /// <summary>ユニット ID（スレーブアドレス）。</summary>
        public byte UnitId { get; set; } = 1;

        /// <summary>ポーリング周期。</summary>
        public TimeSpan PollInterval { get; set; } = TimeSpan.FromSeconds(1);

        /// <summary>要求タイムアウト。</summary>
        public TimeSpan Timeout { get; set; } = TimeSpan.FromSeconds(3);

        /// <summary>失敗時のリトライ回数。</summary>
        public int RetryCount { get; set; } = 3;

        /// <summary>このデバイスで扱うタグ定義。</summary>
        public IList<TagDefinition> Tags { get; } = new List<TagDefinition>();
    }
}
