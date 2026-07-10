using System;
using System.Threading;
using System.Threading.Tasks;

namespace Fa.Communication.Abstractions
{
    /// <summary>
    /// One.sln が利用する FA デバイス通信アダプタのファサード。
    /// 呼び出し側は本 I/F のみを参照すればよく、Modbus/NModbus の詳細に依存しない。
    /// </summary>
    public interface IFieldDeviceAdapter : IDisposable
    {
        /// <summary>現在の接続状態。</summary>
        ConnectionState State { get; }

        /// <summary>接続状態が変化したときに発火。</summary>
        event EventHandler<ConnectionStateChangedEventArgs> ConnectionStateChanged;

        /// <summary>ポーリングによりタグ値が更新されたときに発火。</summary>
        event EventHandler<TagValueChangedEventArgs> TagValueChanged;

        /// <summary>接続とポーリングを開始する。</summary>
        Task StartAsync(CancellationToken cancellationToken);

        /// <summary>ポーリングを停止し切断する。</summary>
        Task StopAsync();

        /// <summary>指定タグを即時読取する。</summary>
        Task<TagValue> ReadTagAsync(string tagId, CancellationToken cancellationToken);

        /// <summary>指定タグへ書込む。</summary>
        Task WriteTagAsync(string tagId, object value, CancellationToken cancellationToken);
    }
}
