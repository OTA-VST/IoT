using System;
using System.Threading;
using System.Threading.Tasks;

namespace Fa.Communication.Abstractions
{
    /// <summary>
    /// 自身が Modbus スレーブ（サーバ）として振る舞う場合のファサード。
    /// 上位アプリはタグ単位で値を公開（<see cref="SetTagValue"/>）／取得（<see cref="GetTagValue"/>）し、
    /// マスタからの書込は <see cref="TagValueChanged"/> で受け取る。
    /// </summary>
    public interface IFieldDeviceServer : IDisposable
    {
        /// <summary>待受け中かどうか。</summary>
        bool IsRunning { get; }

        /// <summary>マスタからの書込によりタグ値が変化したときに発火。</summary>
        event EventHandler<TagValueChangedEventArgs> TagValueChanged;

        /// <summary>待受けを開始する。</summary>
        Task StartAsync(CancellationToken cancellationToken);

        /// <summary>待受けを停止する。</summary>
        Task StopAsync();

        /// <summary>タグ値を設定し、マスタへ公開する（データストアへ反映）。</summary>
        void SetTagValue(string tagId, object value);

        /// <summary>現在のタグ値を取得する（マスタが書込んだ値を含む）。</summary>
        TagValue GetTagValue(string tagId);
    }
}
